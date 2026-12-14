// Parcours du guide de démarrage, dans un vrai navigateur : paramétrer, inviter, créer un
// projet, importer un planning MS Project, le retrouver, ouvrir la carte des sites.
// Les noms créés portent un repère d'exécution (STAMP) : le parcours rejoue aussi sur une
// organisation déjà remplie (démonstration), sans heurter des noms existants.
//   BASE=http://localhost:8080 LINK=<lien de connexion> node e2e/demarrage.mjs
import { createHmac } from 'node:crypto'
import { chromium } from 'playwright'

/** Code TOTP (RFC 6238, six chiffres, 30 secondes) d'une clé en base 32. */
const totp = (base32, at = Date.now()) => {
  const alphabet = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ234567'
  let bits = ''
  for (const ch of base32.toUpperCase()) bits += alphabet.indexOf(ch).toString(2).padStart(5, '0')
  const key = Buffer.from((bits.match(/.{8}/g) ?? []).map((b) => parseInt(b, 2)))
  const counter = Buffer.alloc(8)
  counter.writeBigUInt64BE(BigInt(Math.floor(at / 30000)))
  const mac = createHmac('sha1', key).update(counter).digest()
  const offset = mac[mac.length - 1] & 0x0f
  return String((mac.readUInt32BE(offset) & 0x7fffffff) % 1e6).padStart(6, '0')
}

const BASE = process.env.BASE ?? 'http://localhost:8080'
const LINK = process.env.LINK
const FIXTURE = process.env.FIXTURE ?? new URL('../backend/tests/fixtures/planning-msproject.xml', import.meta.url).pathname
if (!LINK) throw new Error('LINK manquant')
const STAMP = process.env.STAMP ?? new Date().toISOString().slice(5, 16).replace(/[-T:]/g, '')
const named = (base) => `${base} ${STAMP}`

// Playwright masque d'office les barres de défilement : elles ne prendraient aucune place et
// l'étape « gabarit » ne verrait pas ce qu'elles décalent (retour de la rc.5, #93).
// Kit en HTTPS (0.2.3) : RESOLVE=nom:adresse fait ouvrir le nom servi par Caddy sans DNS, et
// CERT_INTERNE=1 accepte le certificat interne du kit (son autorité n'est pas dans Chromium ; la
// CI la vérifie à part avec curl).
const args = process.env.RESOLVE ? [`--host-resolver-rules=MAP ${process.env.RESOLVE.replace(':', ' ')}`] : []
const browser = await chromium.launch({ args, ignoreDefaultArgs: ['--hide-scrollbars'] })
const page = await browser.newPage({
  viewport: { width: 1280, height: 900 },
  locale: 'fr-FR',
  ignoreHTTPSErrors: process.env.CERT_INTERNE === '1',
})
const problems = []
page.on('pageerror', (e) => problems.push(`erreur JS : ${e}`))
// Toute violation de la CSP (image, script, style) est une erreur, pas seulement dans la console
await page.addInitScript(() => {
  document.addEventListener('securitypolicyviolation', (e) => console.error(`Refused (CSP ${e.violatedDirective}) : ${e.blockedURI}`))
})
page.on('console', (m) => m.type() === 'error' && /Content Security|Refused/.test(m.text()) && problems.push(`CSP : ${m.text()}`))
page.on('response', (r) => r.status() >= 500 && problems.push(`${r.status()} ${r.url()}`))
const step = async (name, fn) => {
  try {
    await fn()
    console.log(`ok  ${name}`)
  } catch (e) {
    await page.screenshot({ path: 'e2e-echec.png', fullPage: true }).catch(() => {})
    const seen = problems.length ? ` | relevé : ${problems.slice(-5).join(' ; ')}` : ''
    // Ce que l'écran montre au moment de l'échec : seul indice lisible depuis l'annotation de la CI
    const shown = await page.locator('main').innerText({ timeout: 2000 }).catch(() => '')
    const screen = ` | écran ${page.url().replace(BASE, '')} : ${shown.replace(/\s+/g, ' ').slice(0, 300)}`
    throw new Error(`${name} : ${e.message.split('\n')[0]}${seen}${screen}`)
  }
}
// La visite guidée se propose à la première connexion : on la passe une fois, refus enregistré
const skipTour = async () => {
  const skip = page.getByRole('button', { name: 'Passer la visite' })
  try {
    await skip.waitFor({ timeout: 4000 })
  } catch {
    return
  }
  await Promise.all([page.waitForResponse((r) => r.url().endsWith('/api/onboarding')), skip.click()])
}
const add = async (label, value) => {
  const input = page.getByLabel(label, { exact: true })
  // Réglages (0.1.18) : le formulaire d'ajout est replié derrière « + Ajouter » quand la liste
  // n'est pas vide ; au premier démarrage (liste vide), il est ouvert d'emblée
  const opener = page.getByRole('button', { name: label.replace('Nouveau : ', 'Ajouter : '), exact: true })
  await input.or(opener).first().waitFor()
  if (!(await input.isVisible())) await opener.click()
  await input.fill(value)
  await input.press('Enter')
  // Le nom visible (une <option> masquée d'une liste déroulante ne compte pas)
  await page.locator(`text="${value}" >> visible=true`).first().waitFor()
}

await step('connexion par le lien', async () => {
  // Démonstration sur invitation : INVITE=<lien d'invitation>, ouvert avant le lien de connexion
  if (process.env.INVITE) await page.goto(process.env.INVITE)
  await page.goto(LINK.replace(/^https?:\/\/[^/]+/, BASE))
  // Le lien ouvre une page « Se connecter » : le jeton part au clic, en POST (audit RSSI)
  await page.getByRole('button', { name: 'Se connecter', exact: true }).click()
  // Accueil unique (0.1.18) : le tableau de bord, pour l'administration comme pour les autres
  await page.getByRole('heading', { name: /Tableau de bord/ }).waitFor()
  await skipTour()
})
// Double facteur (lot EK, rc.12) : obligatoire pour administrer hors démonstration ; on l'active
// comme le ferait l'administrateur, le code étant calculé ici à partir de la clé affichée
await step('double facteur de l’administrateur', async () => {
  await page.goto(`${BASE}/#/parametrage`)
  // Première visite d'un administrateur : la visite guidée passe d'abord
  await skipTour()
  const activate = page.getByRole('button', { name: 'Activer le double facteur' })
  try {
    await activate.waitFor({ timeout: 5000 })
  } catch {
    return // démonstration, ou déjà actif
  }
  await activate.click()
  const key = (await page.getByText('Clé à saisir').locator('xpath=following-sibling::code').innerText()).replace(/\s+/g, '')
  await page.getByLabel('Code affiché par l’application').fill(totp(key))
  await page.getByRole('button', { name: 'Vérifier et activer' }).click()
  await page.getByRole('button', { name: 'C’est noté' }).click()
})
// #290 (PEM-01) : sans portefeuille, l'administrateur lit « Créez d'abord un portefeuille », jamais
// « vos droits ne permettent pas ». Sur la démonstration, des portefeuilles existent déjà : on
// vérifie seulement que le refus trompeur n'apparaît pas.
await step('nouveau projet avant le paramétrage : le bon conseil', async () => {
  await page.goto(`${BASE}/#/nouveau`)
  await page.getByRole('heading', { name: 'Nouveau projet' }).waitFor({ state: 'attached' })
  // Le choix des modèles ou le conseil : les options de création sont arrivées
  await page.getByText(/Créez d’abord un portefeuille|Par phases/).first().waitFor()
  if (await page.getByText('Vos droits ne permettent pas encore de créer un projet').count())
    throw new Error('refus trompeur pour l’administrateur')
})
await step('paramétrage : direction, portefeuille, équipe', async () => {
  await page.goto(`${BASE}/#/parametrage`)
  await skipTour()
  await add('Nouveau : Direction', named("Systèmes d'information"))
  await add('Nouveau : Portefeuille', named('Numérique 2027'))
  await add('Nouveau : Équipe', named('Infrastructure'))
})
await step('inviter un membre', async () => {
  await page.goto(`${BASE}/#/equipage`)
  // #160 : attendre la liste avant d'ajouter (son chargement pouvait effacer le nouveau membre)
  await page.getByText(/^\d+ personnes$/).first().waitFor()
  await page.getByLabel('Nom du nouveau membre').fill(named('Paul Essai'))
  await page.getByLabel('Courriel du nouveau membre').fill(`paul.essai.${STAMP}@commune-essai.fr`)
  await page.getByLabel('Courriel du nouveau membre').press('Enter')
  await page.locator(`text="${named('Paul Essai')}" >> visible=true`).first().waitFor()
})
await step('créer un projet depuis un modèle', async () => {
  await page.goto(`${BASE}/#/nouveau`)
  // Le modèle est replié derrière « Modèle : … · changer » (0.3.1, lot 3)
  await page.getByRole('button', { name: 'changer' }).click()
  await page.getByRole('radiogroup', { name: 'Modèle' }).getByRole('radio').first().click()
  await page.getByLabel('Nom du projet').fill(named('Renouvellement des serveurs'))
  await page.getByRole('button', { name: 'Créer le projet' }).click()
  await page.waitForURL(/#\/projets\//)
  await page.getByText(named('Renouvellement des serveurs')).first().waitFor()
})
await step('importer un planning MS Project', async () => {
  await page.goto(`${BASE}/#/import`)
  await page.setInputFiles('input[type=file]', FIXTURE)
  await page.getByText('Déploiement du Wi-Fi').first().waitFor()
  const name = page.getByLabel(/Nom du projet/)
  if (await name.count()) await name.first().fill(named('Déploiement du Wi-Fi'))
  // Rapport à blanc d'abord (0.6.3), puis l'import
  await page.getByRole('button', { name: /^Contrôler avant d.importer/ }).click()
  await page.getByText(/Rapport à blanc/).waitFor()
  await page.getByRole('button', { name: /^Importer \d+ lignes/ }).click()
  await page.getByText(/est importé/).waitFor()
  await page.getByRole('link', { name: 'Ouvrir le planning' }).click()
  await page.getByText('Pose des bornes').first().waitFor()
})
await step('portefeuille : les deux projets', async () => {
  await page.goto(`${BASE}/#/`)
  await page.getByText(named('Renouvellement des serveurs')).first().waitFor()
  await page.getByText(named('Déploiement du Wi-Fi')).first().waitFor()
})
await step('gabarit : titre au même endroit et même largeur sur chaque écran', async () => {
  // Retour du 30 octobre (revue UI/UX 2.7) : titres et largeurs ne bougent plus d'un écran à
  // l'autre. On mesure le centre du titre (en-tête de 48 px) et la largeur du contenu.
  // Sans barre de défilement qui prend de la place, la mesure serait aveugle à ce qu'elle décale
  const bar = await page.evaluate(() => {
    const box = document.body.appendChild(document.createElement('div'))
    box.style.overflow = 'scroll'
    const width = box.offsetWidth - box.clientWidth
    box.remove()
    return width
  })
  if (bar === 0) throw new Error('la barre de défilement du navigateur ne prend aucune place')
  const project = await page.evaluate(() => fetch('/api/projects').then((r) => r.json()))
  const first = project.find((p) => !p.masked && p.children.length === 0)
  const screens = ['#/', '#/carte', '#/parametrage', '#/aide', '#/notifications', `#/projets/${first.id}`, `#/projets/${first.id}/planning`]
  for (const size of [{ width: 1280, height: 900 }, { width: 1920, height: 1000 }]) {
  // Deux largeurs : au-delà de la largeur de page, l'en-tête se centre (retour de la rc.4)
  await page.setViewportSize(size)
  const seen = []
  for (const hash of screens) {
    await page.goto(`${BASE}/${hash}`)
    const h1 = page.locator('h1').first()
    await h1.waitFor()
    // L'écran est mesuré une fois chargé : ni texte « Chargement… » ni squelette (0.7.2, squelette
    // à toutes les tailles, nommé mais muet)
    await page.waitForFunction(() => {
      const main = document.querySelector('main')
      return Boolean(main) && !main.querySelector('[data-skeleton]') && !/Chargement/.test(main.textContent ?? '')
    }, null, { timeout: 15000 })
    // Mesure stable (1.0.0) : le Panorama (#/carte) se rend en deux temps (morceau de la carte
    // chargé à part), h1 nul ou largeur de 720 px lus trop tôt. On relit toutes les 150 ms et on
    // garde la mesure quand trois lectures de suite sont identiques.
    const m = await page.evaluate(async () => {
      const read = () => {
        const h = document.querySelector('main h1') ?? document.querySelector('h1')
        const b = h?.getBoundingClientRect()
        const width = document.querySelector('.sl-page > div')?.getBoundingClientRect().width ?? 0
        const left = document.querySelector('main .sticky')?.getBoundingClientRect().x ?? -1
        return b && b.height > 0 ? { center: Math.round(b.y + b.height / 2), width: Math.round(width), left: Math.round(left) } : null
      }
      let last = null
      let same = 0
      for (let i = 0; i < 80; i++) {
        await new Promise((r) => setTimeout(r, 150))
        const now = read()
        const key = JSON.stringify(now)
        same = now && key === last ? same + 1 : 0
        last = key
        if (same >= 2) return now
      }
      return { unstable: last }
    })
    if (!m || m.unstable !== undefined) throw new Error(`${hash} : rendu instable à ${size.width} px (${m?.unstable})`)
    seen.push({ hash, ...m })
  }
  const ref = seen[0]
  const off = seen.filter((x) => Math.abs(x.center - ref.center) > 3 || Math.abs(x.width - ref.width) > 2 || Math.abs(x.left - ref.left) > 2)
  if (ref.center > 40) throw new Error(`titre trop bas (${ref.center} px) : l'en-tête doit faire 48 px`)
  if (off.length) throw new Error(`écrans décalés à ${size.width} px : ${off.map((x) => `${x.hash} (titre ${x.center}, largeur ${x.width}, en-tête à ${x.left} au lieu de ${ref.center}, ${ref.width}, ${ref.left})`).join(' ; ')}`)
  }
  await page.setViewportSize({ width: 1280, height: 900 })
})
await step('agenda au téléphone : le mois lisible, les choix entiers', async () => {
  // Retour de la rc.10 : le mois passait sous « Semaine · Mois » et le dernier choix était coupé
  await page.setViewportSize({ width: 390, height: 800 })
  await page.goto(`${BASE}/#/agenda`)
  await page.locator('main h2[aria-live="polite"]').waitFor()
  const seen = await page.evaluate(() => {
    const range = document.createRange()
    range.selectNodeContents(document.querySelector('main h2[aria-live="polite"]'))
    const t = range.getBoundingClientRect()
    const s = document.querySelector('[aria-label="Affichage"]').getBoundingClientRect()
    const c = document.querySelector('[aria-label="Contenu"]')
    return { over: t.left < s.right && t.right > s.left && t.top < s.bottom && t.bottom > s.top, cut: c.scrollWidth - c.clientWidth }
  })
  if (seen.over) throw new Error('le mois passe sous « Semaine · Mois »')
  if (seen.cut > 0) throw new Error(`choix du contenu coupés de ${seen.cut} px`)
  await page.setViewportSize({ width: 1280, height: 900 })
})
await step('carte des sites : fond de carte autorisé par la CSP', async () => {
  // Retour du 30 octobre (rc.3) : tuiles bloquées par la CSP, fond gris. La carte demande
  // ses tuiles même sans site ; toute violation remonte dans « problems ».
  await page.goto(`${BASE}/#/carte?v=sites`)
  await page.getByRole('region', { name: 'Carte des sites' }).waitFor()
  await page.waitForTimeout(3000)
  if (problems.some((p) => p.startsWith('CSP'))) throw new Error('tuiles refusées par la CSP')
})
await browser.close()
if (problems.length) {
  console.error(problems.join('\n'))
  process.exit(1)
}
console.log('Parcours de démarrage : tout est passé')
