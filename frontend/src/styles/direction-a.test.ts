import { readdirSync, readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { describe, expect, it } from 'vitest'

// Direction A, « Identité resserrée » (0.8.6, docs/plan-0.8.6.md lot 1) : le style Registre agrandi
// et mieux séparé. Texte de 15 px à l'ordinateur, blocs blancs sur fond gris, phrase d'état plus
// présente ; le téléphone et les autres styles ne bougent pas.
const css = readFileSync(resolve(__dirname, 'tokens.css'), 'utf8')

/** Toutes les déclarations du premier bloc dont le sélecteur est exactement `selector`. */
function block(selector: string): Record<string, string> {
  const start = css.indexOf(`${selector} {`)
  if (start < 0) throw new Error(`Bloc introuvable : ${selector}`)
  const body = css.slice(start, css.indexOf('}', start))
  return Object.fromEntries([...body.matchAll(/--sl-([\w-]+):\s*([^;]+);/g)].map((m) => [m[1]!, m[2]!.trim()]))
}

const px = (value: string | undefined) => {
  const match = /^([\d.]+)px$/.exec(value ?? '')
  if (!match) throw new Error(`Valeur en pixels attendue : ${value}`)
  return Number(match[1])
}

const base = block(":root,\n[data-theme='light']")
const registre = block("[data-style='registre']")
const dark = block("[data-style='registre'][data-theme='dark']")
const compact = block("[data-style='registre'][data-density='compact']")
const phone = block('  :root:not(#sl-touch)')
const wide = block("  :root[data-style='registre']:not(#sl-wide)")

describe('direction A : texte', () => {
  it('texte courant à 15 px, petit texte à 14 px, plancher à 13 px, à l’ordinateur', () => {
    expect(px(registre.text)).toBe(15)
    expect(px(registre['text-small'])).toBe(14)
    expect(px(registre['text-min'])).toBe(13)
  })

  it('deux niveaux : titres de carte et de panneau au-dessus du texte, écran au-dessus de tout', () => {
    expect(px(registre['card-title'])).toBeGreaterThan(px(registre.text))
    expect(px(registre['panel-title'])).toBeGreaterThan(px(registre.text))
    expect(px(registre['page-title'])).toBeGreaterThan(px(registre.lead))
    expect(px(registre['metric-label'])).toBeGreaterThanOrEqual(px(registre['text-min']))
  })

  it('phrase d’état plus présente qu’avant (22 px)', () => {
    expect(px(registre.lead)).toBeGreaterThan(px(base.lead))
  })

  it('densité compacte, celle par défaut : même texte, espacements resserrés', () => {
    // Le lot CI la met par défaut (preferences.tsx) : le texte à 15 px doit s'y voir
    expect(px(compact.text)).toBe(px(registre.text))
    expect(px(compact['text-small'])).toBe(px(registre['text-small']))
    expect(px(compact['row-h'])).toBeLessThan(px(registre['row-h'] ?? base['row-h']))
    expect(readFileSync(resolve(__dirname, '../lib/preferences.tsx'), 'utf8')).toContain("['comfortable', 'compact'], 'compact')")
  })

  it('écran très large : un cran au-dessus de l’ordinateur', () => {
    expect(px(wide.text)).toBeGreaterThan(px(registre.text))
    expect(px(wide['text-small'])).toBeGreaterThan(px(registre['text-small']))
    expect(px(wide['card-title'])).toBeGreaterThan(px(registre['card-title']))
  })

  it('téléphone inchangé : 16 px, posé par un sélecteur plus fort que celui du Registre', () => {
    expect(px(phone.text)).toBe(16)
    expect(phone['gap']).toBeDefined()
    expect(phone['page-pad']).toBeDefined()
    // :root:not(#sl-touch) compte un identifiant : il l'emporte sur [data-style='registre']
    expect(css).toContain('@media (width < 64rem) {\n  :root:not(#sl-touch) {')
  })
})

describe('direction A : blocs sur fond gris', () => {
  it('thème clair : fond gris, cartes blanches, fond creusé distinct du fond', () => {
    expect(registre.surface).toBe('#ffffff')
    expect(registre.bg).not.toBe(registre.surface)
    expect(registre.sunken).not.toBe(registre.bg)
    expect(registre['card-bg']).toBe('var(--sl-surface)')
    expect(registre['card-line']).toMatch(/var\(--sl-line\)/)
  })

  it('thème sombre : même principe, les cartes plus claires que le fond', () => {
    expect(dark.bg).not.toBe(dark.surface)
    expect(dark.sunken).not.toBe(dark.surface)
  })

  it('marges des blocs : ordinateur, puis compact un cran dessous', () => {
    expect(px(registre['card-pad-x'])).toBeGreaterThan(px(compact['card-pad-x']))
    expect(px(registre['card-pad-block'])).toBeGreaterThan(px(compact['card-pad-block']))
  })

  it('téléphone et tablette en portrait : le Registre d’avant, page blanche et sections à plat', () => {
    // Relecture du 06/12 : les blocs coupaient les filtres à 390 px et se mêlaient aux modules à plat à 820 px
    const phoneRegistre = block("  :root[data-style='registre']:not(#sl-touch)")
    expect(phoneRegistre.bg).toBe('var(--sl-surface)')
    expect(phoneRegistre['card-bg']).toBe('transparent')
    expect(phoneRegistre['card-pad-x']).toBe('0')
    expect(phoneRegistre['card-pad-block']).toBe('0')
    expect(phoneRegistre['card-line']).toMatch(/^0 /)
    // Petit texte et titres d'avant : sans eux, ceux de l'ordinateur passaient au téléphone
    for (const token of ['text-small', 'page-title', 'card-title', 'panel-title', 'lead']) {
      expect(phoneRegistre[token], token).toBe(base[token])
    }
    expect(phone['card-pad-x']).toBeUndefined()
  })

  it('la carte du Registre lit les jetons de bloc, et reste aplatie imbriquée, en fenêtre et en « plain »', () => {
    const registreCss = readFileSync(resolve(__dirname, 'registre.css'), 'utf8')
    const rule = (selector: string) => {
      const start = registreCss.indexOf(`${selector} {`)
      if (start < 0) throw new Error(`Règle introuvable : ${selector}`)
      return registreCss.slice(start, registreCss.indexOf('}', start))
    }
    const card = rule("[data-style='registre'] .sl-card")
    for (const token of ['card-line', 'card-radius', 'card-bg']) {
      expect(card, token).toContain(`var(--sl-${token})`)
    }
    expect(card).not.toMatch(/background:\s*transparent/)
    const flat = rule("[data-style='registre'] :is(.sl-card[data-variant='plain'], .sl-card .sl-card, [role='dialog'] .sl-card, .sl-block .sl-card)")
    expect(flat).toMatch(/background:\s*transparent/)
    // Marges du bloc à l'ordinateur seulement, l'aplatissement après elles
    const marks = "/* Marges du bloc à l'ordinateur seulement."
    const desk = registreCss.slice(registreCss.indexOf(marks), registreCss.indexOf('/* Modules du tableau de bord'))
    const wide = desk.slice(desk.indexOf('@media (width >= 64rem)'), desk.indexOf('@media (width < 64rem)'))
    for (const token of ['card-pad-x', 'card-pad-block']) expect(wide, token).toContain(`var(--sl-${token})`)
    expect(wide.indexOf('padding: 0;')).toBeGreaterThan(wide.indexOf('var(--sl-card-pad-block)'))
    // Téléphone : la carte garde les marges du haut et du bas de ses classes (relecture du 07/12)
    const narrow = desk.slice(desk.indexOf('@media (width < 64rem)'))
    expect(narrow).toMatch(/\.sl-card:is\(\.sl-card-pad, \.p-3, \.p-4, \.p-5, \.p-6\) \{\s*padding-inline: 0;\s*\}/)
    expect(narrow).not.toContain('padding-block')
    expect(registreCss.indexOf(marks)).toBeGreaterThan(registreCss.indexOf(":is(.sl-card[data-variant='plain']"))
  })

  it('les autres styles ne lisent pas le bloc du Registre', () => {
    for (const style of ['pilotage', 'editorial', 'tech']) {
      expect(css).not.toMatch(new RegExp(`\\[data-style='registre'\\],\\s*\\[data-style='${style}'\\]`))
    }
    // Pilotage garde son fond et son texte de la base
    expect(block("[data-style='pilotage']").text).toBeUndefined()
    expect(px(base.text)).toBe(14)
  })
})

describe('direction A : champs blancs sur le fond gris', () => {
  // Avant la 0.8.6, fond et cartes étaient blancs dans le Registre : un champ peint du fond de page
  // ne se voyait pas. Sur le fond gris, il deviendrait gris dans une carte blanche (lot 2)
  const sources = (dir: string): string[] =>
    readdirSync(dir, { withFileTypes: true }).flatMap((e) => {
      const path = resolve(dir, e.name)
      if (e.isDirectory()) return sources(path)
      return e.name.endsWith('.tsx') && !e.name.includes('.test.') ? [path] : []
    })
  it('un champ de saisie prend le fond des cartes, comme la brique Field', () => {
    expect(readFileSync(resolve(__dirname, '../components/ui/Field.tsx'), 'utf8')).toContain('bg-surface')
    const fields = sources(resolve(__dirname, '..'))
      .flatMap((f) => readFileSync(f, 'utf8').split('\n').map((line) => `${f}: ${line.trim()}`))
      .filter((line) => line.includes('focus:border-accent') && /\bbg-bg\b/.test(line))
    expect(fields).toEqual([])
  })
})

describe('direction A : modules du tableau de bord et de la synthèse en blocs', () => {
  const registreCss = readFileSync(resolve(__dirname, 'registre.css'), 'utf8')
  it('la classe sl-block prend les jetons de bloc dans le Registre seulement', () => {
    const start = registreCss.indexOf("[data-style='registre'] .sl-block {")
    expect(start).toBeGreaterThan(-1)
    const rule = registreCss.slice(start, registreCss.indexOf('}', start))
    for (const token of ['card-line', 'card-radius', 'card-bg', 'card-pad-x', 'card-pad-block']) {
      expect(rule, token).toContain(`var(--sl-${token})`)
    }
    expect(registreCss).toContain("[data-style='registre'] :is(.sl-card .sl-block, .sl-block .sl-block, [role='dialog'] .sl-block)")
    // Aucune règle hors du Registre : les autres styles gardent ces sections à plat
    expect(registreCss.match(/^[^\n]*\.sl-block[^\n]*\{/gm)?.every((line) => line.includes("[data-style='registre']"))).toBe(true)
  })
  it('les sections du tableau de bord et de la synthèse portent la classe', () => {
    for (const file of ['../domains/portfolio/DayBoard.tsx', '../domains/projects/ProjectOverview.tsx']) {
      expect(readFileSync(resolve(__dirname, file), 'utf8'), file).toMatch(/<section aria-label=\{title\} className=[^>]*sl-block/)
    }
  })
})

describe('direction A : place gagnée à 15 px (revue sur captures du 07/12)', () => {
  const read = (file: string) => readFileSync(resolve(__dirname, file), 'utf8')
  it('fiche projet : le fil d’Ariane cède avant le nom du projet', () => {
    expect(read('../components/ProjectTabs.tsx')).toMatch(/key=\{b\.id\} className="[^"]*min-w-\[4ch\] shrink-\[50\]/)
    expect(read('../components/ProjectTabs.tsx')).toContain('<h1 className="m-0 min-w-0 truncate lg:min-w-[min(50%,16rem)]')
  })
  it('accueil : colonnes du type et de l’échéance resserrées au profit du titre', () => {
    const day = read('../domains/portfolio/DayBoard.tsx')
    expect(day).toContain("cn('w-20 shrink-0 text-[length:var(--sl-text-small)] font-semibold")
    expect(day).toContain("cn('w-28 shrink-0 text-right")
  })
  it('équipe et droits : nombre de projets en seconde ligne, sans point médian', () => {
    const crew = read('../domains/organisation/CrewPage.tsx')
    expect(crew).not.toContain("tr('· {projects} projet{v}'")
    expect(crew).toContain('className="whitespace-nowrap">{seatLabel[p.seat]}')
  })
  it('équipe et droits au téléphone : une ligne à plat par personne, plus de tableau qui coupe le rôle (0.9.2, C10)', () => {
    const crew = read('../domains/organisation/CrewPage.tsx')
    expect(crew).toContain('{mobile ? (')
    expect(crew).toContain("className={cn('sl-table-line'")
    expect(crew).toContain("{roleSelect(p, 'w-full')}")
  })
  it('en-tête de projet : la météo hors du fil d’Ariane, la méthode dans le sous-titre (0.9.2, C8)', () => {
    const head = read('../components/ProjectTabs.tsx')
    const nav = head.slice(head.indexOf('<nav aria-label'), head.indexOf('</nav>'))
    expect(nav).not.toContain('WeatherBadge')
    expect(nav).not.toContain('METHOD[')
    expect(head).toContain('<span className="max-lg:hidden">')
  })
})
