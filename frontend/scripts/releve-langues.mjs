// Relevé des écrans par langue (lot PF, rc.20) : français, anglais et pseudo-langue (+40 %), au
// téléphone (390 px) et à l'ordinateur (1280 px). Par écran : capture du premier écran,
// débordement horizontal, et textes coupés (texte plus large que sa boîte, masqué) sans `title`
// ni nom accessible pour le lire en entier. Ne modifie rien.
//   BASE=http://localhost:4173 OUT=/tmp/releve-langues node scripts/releve-langues.mjs (depuis frontend/, playwright installé à part)
//   LANGS=en SIZES=390 node scripts/releve-langues.mjs   # une langue, un format
import fs from 'node:fs'

let chromium
try {
  ;({ chromium } = await import('playwright'))
} catch {
  ;({ chromium } = await import('playwright-core'))
}
const BASE = process.env.BASE ?? 'http://localhost:4173'
const out = process.env.OUT ?? 'releve-langues'
const LANGS = (process.env.LANGS ?? 'fr,en,pseudo').split(',')
const SIZES = (process.env.SIZES ?? '390,1280').split(',')
fs.mkdirSync(out, { recursive: true })

/** Qui se connecte, et sur quel projet, selon la langue (l'anglais a sa propre organisation). */
const WHO = {
  fr: { org: 'Commune de démonstration', name: 'Sophie Garnier', project: 'Messagerie et agendas' },
  pseudo: { org: 'Commune de démonstration', name: 'Sophie Garnier', project: 'Messagerie et agendas' },
  en: { org: 'Orvane Engineering (demo)', name: 'Olivier Marchand', project: 'Group ERP roll-out' },
  entreprise: { org: 'Orvane Ingénierie (démonstration)', name: 'Olivier Marchand', project: "Déploiement de l'ERP groupe" },
}
const screens = (P) => [
  ['accueil', '#/tableau-de-bord'],
  ['projets', '#/'],
  ['fiche-projet', `#/projets/${P}`],
  ['planning-projet', `#/projets/${P}/planning`],
  ['budget-projet', `#/projets/${P}?onglet=budget`],
  ['gouvernance-projet', `#/projets/${P}?onglet=gouvernance`],
  ['vue-ensemble', '#/carte'],
  ['demandes', '#/demandes'],
  ['planning', '#/planning'],
  ['agenda', '#/agenda'],
  ['arbitrage', '#/peak'],
  ['qualite', '#/qualite'],
  ['equipe', '#/equipage'],
  ['reglages', '#/parametrage'],
  ['entites', '#/parametrage?onglet=structure'],
  ['aide', '#/aide'],
]

function measure() {
  const shown = (e) => {
    const r = e.getBoundingClientRect()
    return r.width > 0 && r.height > 0 && getComputedStyle(e).visibility !== 'hidden'
  }
  const named = (e) => {
    for (let a = e; a && a !== document.body; a = a.parentElement) {
      if (a.getAttribute('title') || a.getAttribute('aria-label') || a.getAttribute('aria-labelledby')) return true
    }
    return false
  }
  const cut = []
  for (const e of document.querySelectorAll('body *')) {
    if (!shown(e) || e.children.length > 2) continue
    const text = (e.textContent || '').trim()
    if (!text || text.length < 3) continue
    const s = getComputedStyle(e)
    // Texte réservé aux lecteurs d'écran (lien d'évitement…) : masqué exprès
    if (e.getBoundingClientRect().width <= 2 || s.clip.startsWith('rect') || s.clipPath !== 'none') continue
    const clamp = s.webkitLineClamp !== 'none' && s.webkitLineClamp !== ''
    const wide = (s.overflowX === 'hidden' || s.textOverflow === 'ellipsis') && e.scrollWidth > e.clientWidth + 1
    const tall = clamp && e.scrollHeight > e.clientHeight + 2
    const clipped = wide || tall
    const over = true
    if (clipped && over && !named(e)) cut.push(text.replace(/\s+/g, ' ').slice(0, 60))
  }
  return {
    debordement: document.documentElement.scrollWidth - window.innerWidth,
    coupes: [...new Set(cut)].slice(0, 12),
    francais: document.documentElement.lang,
  }
}

const b = await chromium.launch({ executablePath: process.env.CHROME ?? undefined })
const results = []
const failed = []
for (const lang of LANGS) {
  const who = WHO[lang]
  for (const size of SIZES) {
    const w = Number(size)
    const mobile = w < 600
    const c = await b.newContext({ viewport: { width: w, height: mobile ? 844 : 800 }, isMobile: mobile, hasTouch: mobile, locale: 'fr-FR' })
    const p = await c.newPage()
    await p.goto(`${BASE}/?lang=${lang}`)
    // Écran de choix du profil (lot SC, rc.21.1) : fonctions et rôles dans la langue de la démo
    await p.waitForTimeout(1200)
    await p.screenshot({ path: `${out}/${lang}-${size}-choix-du-profil.png` })
    {
      const m = await p.evaluate(measure)
      results.push({ langue: lang, taille: size, ecran: 'choix-du-profil', ...m })
      console.log(`${lang.padEnd(7)}${size.padEnd(5)}${'choix-du-profil'.padEnd(20)}${m.debordement > 0 ? `déborde de ${m.debordement}` : 'ok'}`)
    }
    await p.evaluate(async ({ org, name }) => {
      const personas = await fetch('/api/auth/personas').then((r) => r.json())
      const u = personas.find((x) => x.user.name === name && x.organisation === org).user.id
      await fetch('/api/auth/demo', { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify({ user_id: u }) })
      await fetch('/api/onboarding', { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify({ tour_seen: true }) })
    }, who)
    await p.reload()
    await p.waitForTimeout(800)
    const projects = await p.evaluate(() => fetch('/api/projects').then((r) => r.json()).then((l) => { const f = (x) => x.flatMap((y) => [y, ...f(y.children ?? [])]); return f(l) }))
    const P = projects.find((x) => x.name === who.project)?.id
    if (!P) throw new Error(`Projet introuvable : ${who.project}`)
    for (const [name, hash] of screens(P)) {
      try {
        await p.goto(`${BASE}/${hash}`)
        await p.waitForTimeout(1500)
        await p.evaluate(() => window.scrollTo(0, 0))
        await p.screenshot({ path: `${out}/${lang}-${size}-${name}.png` })
        const m = await p.evaluate(measure)
        results.push({ langue: lang, taille: size, ecran: name, ...m })
        const flags = [m.debordement > 0 ? `déborde de ${m.debordement}` : '', m.coupes.length ? `${m.coupes.length} coupés : ${m.coupes.slice(0, 3).join(' | ')}` : ''].filter(Boolean)
        console.log(`${lang.padEnd(7)}${size.padEnd(5)}${name.padEnd(20)}${flags.join('  ') || 'ok'}`)
      } catch (e) {
        failed.push(`${lang} ${size} ${name} : ${e.message}`)
      }
    }
    await c.close()
  }
}
await b.close()
fs.writeFileSync(`${out}/releve.json`, JSON.stringify(results, null, 2))
if (failed.length) {
  console.error(`Écrans non ouverts :\n${failed.join('\n')}`)
  process.exit(1)
}
