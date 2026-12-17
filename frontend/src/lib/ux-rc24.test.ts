import { describe, expect, it } from 'vitest'

import type { Project } from '../api'
import { decisionsDueLabel } from './decisionsDue'
import { EN } from './locales/en'
import { fold, matchProjects } from './projectSearch'
import { setDictForTests, setLangForTests } from './i18n'
import { readFileSync } from 'node:fs'

// Lu sur disque : Vitest ne charge pas le contenu des fichiers CSS importés
const tokens = readFileSync(new URL('../styles/tokens.css', import.meta.url), 'utf8')

/** Audit rc.24, lot B-21 (S-30 : UX-01, 03, 04, 19 ; S-31 : UX-14, 15). */
const sources = import.meta.glob('../**/*.tsx', { query: '?raw', import: 'default', eager: true }) as Record<string, string>
const source = (suffix: string) => Object.entries(sources).find(([path]) => path.endsWith('/' + suffix))?.[1] ?? ''

// --- Contraste WCAG ---

type Rgb = [number, number, number]
const rgb = (hex: string): Rgb => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16)) as Rgb
const blend = (fg: Rgb, bg: Rgb, alpha: number): Rgb => fg.map((c, i) => c * alpha + bg[i]! * (1 - alpha)) as Rgb
const lin = (c: number) => ((c /= 255) <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4)
const luminance = ([r, g, b]: Rgb) => 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b)
const ratio = (a: Rgb, b: Rgb) => {
  const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x)
  return (hi! + 0.05) / (lo! + 0.05)
}

/** Jetons du thème clair par défaut : le premier bloc `:root` de tokens.css. */
function lightTokens(): Record<string, string> {
  const block = /:root,\s*\[data-theme='light'\]\s*\{([^}]*)\}/.exec(tokens)?.[1] ?? ''
  return Object.fromEntries([...block.matchAll(/--sl-([\w-]+):\s*(#[0-9a-fA-F]{6})/g)].map((m) => [m[1]!, m[2]!]))
}

describe('UX-01 : texte en encre sur les teintes à 14-25 %', () => {
  const t = lightTokens()
  it('lit les jetons du thème clair', () => {
    expect(t.ink).toMatch(/^#/)
    expect(t.calm && t.swell && t.rough && t.surface && t.sunken).toBeTruthy()
  })
  it('l’encre passe 4,5:1 sur chaque teinte, sur fond de surface comme sur fond creux', () => {
    for (const tone of ['calm', 'swell', 'rough'] as const) {
      for (const alpha of [0.14, 0.15, 0.16, 0.2, 0.22, 0.25, 0.3]) {
        for (const base of ['surface', 'sunken']) {
          const fill = blend(rgb(t[tone]!), rgb(t[base]!), alpha)
          expect(ratio(rgb(t.ink!), fill), `${tone} ${alpha} sur ${base}`).toBeGreaterThanOrEqual(4.5)
        }
      }
    }
  })
  it('confirme le défaut mesuré : le texte coloré sur ces teintes échoue', () => {
    expect(ratio(rgb(t.rough!), blend(rgb(t.rough!), rgb(t.surface!), 0.25))).toBeLessThan(4.5)
    // Houle assombrie en 1.2.0 (pastille à 12 % : 4,5:1 partout) : elle échoue encore à 25 %
    expect(ratio(rgb(t.swell!), blend(rgb(t.swell!), rgb(t.surface!), 0.25))).toBeLessThan(4.5)
  })
  it('aucune ligne n’écrit un texte de couleur sur une teinte d’au moins 14 %', () => {
    const found = Object.entries(sources)
      .flatMap(([path, text]) => text.split('\n').map((line, i) => ({ at: `${path}:${i + 1}`, line })))
      .filter(({ line }) => /\bbg-(calm|swell|rough)\/(1[4-9]|[2-9]\d)\b/.test(line) && /(?<![:\w-])text-(calm|swell|rough)\b/.test(line))
      .map(({ at }) => at)
    expect(found).toEqual([])
    expect(source('RisksPanel.tsx')).not.toMatch(/critical: 'text-rough/)
  })
  it('la case critique, la charge des équipes et la carte portent l’encre', () => {
    expect(source('RisksPanel.tsx')).toMatch(/critical: 'text-ink font-semibold'/)
    expect(source('DashboardPage.tsx')).toMatch(/bg-rough\/16 font-semibold text-ink/)
    expect(source('PeakPage.tsx')).toMatch(/bg-rough\/25 font-semibold text-ink/)
    expect(source('MapPage.tsx')).toMatch(/justify-between gap-1 text-\[length:var\(--sl-text-min\)\] text-ink/)
  })
})

describe('UX-19 : agenda passé', () => {
  it('ne baisse plus l’opacité : il se distingue par le fond, un trait et une étiquette', () => {
    const agenda = source('AgendaPage.tsx')
    expect(agenda).not.toMatch(/e\.done && 'opacity-60'/)
    expect(agenda).toMatch(/e\.done && 'bg-sunken'/)
    expect(agenda).toMatch(/e\.done && 'line-through/)
    expect(agenda).toMatch(/tr\('Terminé'\)/)
  })
})

// --- UX-03 et UX-04 : défilement ---

describe('UX-03 : Planning global au téléphone', () => {
  const page = source('PlanningPage.tsx')
  it('porte le titre commun « Planning », sans doubler l’en-tête du projet (0.4.0, plan § 4)', () => {
    expect(page).toMatch(/<ScreenHeader title=\{tr\('Planning'\)\} \/>/)
    expect(page).toMatch(/<ProjectPlanPage key=\{choice\} id=\{choice\} embedded \/>/)
    expect(page).toMatch(/bare=\{embedded\}/)
  })
  it('met le planning dans un conteneur défilant nommé, sans déborder de la page', () => {
    expect(page).toMatch(/<div role="region" tabIndex=\{0\} aria-label=\{tr\('Planning du projet choisi, défilant'\)\} className="min-w-0 max-lg:overflow-x-auto">/)
    // La largeur vient du cadre (0.7.2) ; le contenu ne déborde pas (min-w-0)
    expect(page).toMatch(/flex min-w-0 flex-col gap-4/)
  })
})

describe('UX-04 : régions défilantes atteignables au clavier', () => {
  // Chaque zone `overflow-x-auto` de ces écrans est une région à tabindex et nom accessible
  const files = ['DashboardPage.tsx', 'PeakPage.tsx', 'PortfolioPage.tsx', 'DecisionsPage.tsx', 'BudgetPanel.tsx', 'PeakScenarios.tsx', 'PlanPage.tsx']
  it.each(files)('%s', (file) => {
    const text = source(file)
    const scrolling = text.match(/<div [^>]*className="overflow-x-auto[^"]*"/g) ?? []
    // Un tableau passé sur DataTable (0.7.3) n'a plus de zone faite main : la brique porte la région
    expect(scrolling.length > 0 || /<DataTable\b/.test(text)).toBe(true)
    for (const tag of scrolling) {
      expect(tag).toMatch(/role="region" tabIndex=\{0\} aria-label=\{tr\('[^']+'\)\}/)
    }
  })
  it('le relevé de chiffres (.sl-metrics) est une région focalisable nommée', () => {
    expect(source('ui/Metrics.tsx')).toMatch(/<section role="region" tabIndex=\{0\} aria-label=\{label\}/)
    expect(source('ProjectPage.tsx')).toMatch(/<section role="region" tabIndex=\{0\} aria-label=\{tr\('Synthèse'\)\} className="sl-metrics"[^>]*>/)
  })
})

// --- UX-14 : la recherche indexe les projets ---

const project = (id: string, name: string, children: Project[] = [], masked = false) => ({ id, name, children, masked, manager: null }) as unknown as Project

describe('UX-14 : Ctrl+K retrouve un projet par son nom', () => {
  const list = [
    project('a', 'Migration Microsoft 365'),
    project('p', 'Programme numérique', [project('w', 'Wi-Fi des bâtiments communaux'), project('s', 'Site confidentiel', [], true)]),
  ]
  it('retrouve « Wi-Fi », « wifi » et « Wi » dans un sous-projet', () => {
    for (const q of ['Wi-Fi', 'wifi', 'WI-FI', 'Wi-', 'bâtiments']) {
      expect(matchProjects(list, q).map((p) => p.id), q).toEqual(['w'])
    }
  })
  it('ignore les accents et la casse', () => {
    expect(fold('Éléphant Wi-Fi')).toBe('elephantwifi')
    expect(matchProjects(list, 'numerique').map((p) => p.id)).toEqual(['p'])
  })
  it('n’expose jamais une ligne masquée, et ne cherche pas avant deux caractères', () => {
    expect(matchProjects(list, 'confidentiel')).toEqual([])
    expect(matchProjects(list, 'm')).toEqual([])
  })
  it('passe par la liste des projets de l’API (droits), pas par un accès propre', () => {
    const palette = source('CommandPalette.tsx')
    expect(palette).toMatch(/queryFn: api\.projects/)
    expect(palette).toMatch(/matchProjects\(all\.data \?\? \[\], text\)/)
  })
})

// --- UX-15 : décisions à rendre en tête d'Arbitrage ---

describe('UX-15 : « N décisions à rendre » en tête de l’écran Arbitrage', () => {
  it('annonce le nombre, au singulier comme au pluriel', () => {
    setLangForTests('fr')
    expect(decisionsDueLabel(1)).toBe('1 décision à rendre')
    expect(decisionsDueLabel(3)).toBe('3 décisions à rendre')
  })
  it('se traduit en anglais', () => {
    setLangForTests('en')
    setDictForTests(EN)
    expect(decisionsDueLabel(2)).toBe('2 decisions to make')
    setLangForTests('fr')
  })
  it('s’affiche en tête de la page, avec les décisions de la personne, sans renommer le menu', () => {
    expect(source('PeakPage.tsx')).toMatch(/<DecisionsToRender \/>\n\s*(\{\/\*[\s\S]*?\*\/\}\n\s*)?<ScreenHeader/)
    expect(source('DecisionsToRender.tsx')).toMatch(/api\.arbitrations\.mine/)
    expect(source('DecisionsToRender.tsx')).toMatch(/AnswerDialog/)
  })
})
