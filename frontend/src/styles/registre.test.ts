import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { describe, expect, it } from 'vitest'

// Contraste du style Registre (RGAA 3.2 et 3.3) : 4,5:1 pour le texte, 3:1 pour le bord d'un champ.
const css = readFileSync(resolve(__dirname, 'tokens.css'), 'utf8')

function block(selector: string): Record<string, string> {
  const start = css.indexOf(`${selector} {`)
  if (start < 0) throw new Error(`Bloc introuvable : ${selector}`)
  const body = css.slice(start, css.indexOf('}', start))
  return Object.fromEntries([...body.matchAll(/--sl-([\w-]+):\s*(#[0-9a-f]{6})/g)].map((m) => [m[1], m[2]]))
}

function luminance(hex: string): number {
  const [r, g, b] = [1, 3, 5]
    .map((i) => parseInt(hex.slice(i, i + 2), 16) / 255)
    .map((c) => (c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4))
  return 0.2126 * r + 0.7152 * g + 0.0722 * b
}

function contrast(a: string, b: string): number {
  const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x)
  return (hi + 0.05) / (lo + 0.05)
}

/** color-mix(in srgb, a p, b), comme --sl-swell-soft */
function mix(a: string, b: string, p: number): string {
  const channel = (hex: string, i: number) => parseInt(hex.slice(i, i + 2), 16)
  return '#' + [1, 3, 5].map((i) => Math.round(channel(a, i) * p + channel(b, i) * (1 - p)).toString(16).padStart(2, '0')).join('')
}

// Direction A (0.8.6) : le bloc propre au Registre (fond gris, cartes blanches) passe sur la base
const light = { ...block("[data-theme='light']"), ...block("[data-style='registre']") }
const dark = { ...light, ...block("[data-style='registre'][data-theme='dark']") }

describe('contraste du style Registre', () => {
  for (const [name, t] of [
    ['clair', light],
    ['sombre', dark],
  ] as const) {
    it(`thème ${name} : texte et états sur le fond`, () => {
      for (const key of ['ink', 'muted', 'accent', 'calm', 'swell', 'rough', 'danger']) {
        expect(contrast(t[key], t.bg), key).toBeGreaterThanOrEqual(4.5)
      }
      expect(contrast(t.muted, t.sunken), 'muted sur sunken').toBeGreaterThanOrEqual(4.5)
      expect(contrast(t['accent-ink'], t.accent), 'bouton principal').toBeGreaterThanOrEqual(4.5)
      expect(contrast(t['line-strong'], t.surface), 'bord des champs').toBeGreaterThanOrEqual(3)
      // Action de section, un mot en couleur sans cadre (rc.18, lot RK) : sur la carte, et survolée
      expect(contrast(t.accent, t.surface), 'mot d’action sur la carte').toBeGreaterThanOrEqual(4.5)
      expect(contrast(t.accent, t.sunken), 'mot d’action survolé').toBeGreaterThanOrEqual(4.5)
      // Seconde passe de la 0.3.0 (étude design-0.3.0, § 3.7) : paires qui passaient sous le seuil
      for (const back of ['bg', 'sunken', 'accent-soft']) {
        expect(contrast(t.hint, t[back]), `texte d’aide sur ${back}`).toBeGreaterThanOrEqual(4.5)
      }
      expect(contrast(t['line-strong'], t.sunken), 'filet fort sur fond creusé').toBeGreaterThanOrEqual(3)
      expect(contrast(t.swell, mix(t.swell, t.surface, 0.14)), 'houle sur sa teinte douce').toBeGreaterThanOrEqual(4.5)
    })

    it(`thème ${name} : toutes les pastilles de gravité à 4,5:1, où qu'elles soient posées`, () => {
      // Badge (ui/Badge.tsx) : calme, houle, grosse mer en couleur sur leur teinte à 12 %, posées sur
      // une carte, le fond de page ou une ligne survolée (tri du suivi du 16/12)
      for (const tone of ['calm', 'swell', 'rough']) {
        for (const back of ['surface', 'bg', 'sunken']) {
          expect(contrast(t[tone], mix(t[tone], t[back], 0.12)), `${tone} sur ${back}`).toBeGreaterThanOrEqual(4.5)
        }
      }
      expect(contrast(t.accent, t['accent-soft']), 'pastille d’accent').toBeGreaterThanOrEqual(4.5)
      expect(contrast(t.ink, t.sunken), 'pastille neutre').toBeGreaterThanOrEqual(4.5)
      expect(contrast(t['accent-ink'], t.rough), 'compteur d’alerte').toBeGreaterThanOrEqual(4.5)
    })

    it(`thème ${name} : menu bleu nuit et barre du bas`, () => {
      const bg = t['nav-bg']
      expect(contrast(t['nav-ink'], bg)).toBeGreaterThanOrEqual(4.5)
      expect(contrast(t['nav-muted'], bg)).toBeGreaterThanOrEqual(4.5)
      expect(contrast(t['nav-ink'], t['nav-active']), 'entrée survolée').toBeGreaterThanOrEqual(4.5)
      expect(contrast(t['nav-strong'], t['nav-active']), 'entrée active').toBeGreaterThanOrEqual(4.5)
      expect(contrast(t['nav-strong'], t['nav-pill']), 'onglet actif').toBeGreaterThanOrEqual(4.5)
      expect(contrast(bg, t['nav-badge']), 'pastille').toBeGreaterThanOrEqual(4.5)
    })
  }
})

describe('filtres du style Registre', () => {
  // index.css importe ses parties (0.3.1) : le filtre se vérifie sur toutes
  const styles = ['index.css', 'mobile.css', 'animations.css', 'navigation.css', 'registre.css', 'richtext.css', 'ecrans.css']
    .map((f) => readFileSync(resolve(__dirname, f), 'utf8'))
    .join('\n')
  it('le soulignement ne vise que les vues segmentées, jamais tout groupe de boutons', () => {
    // Retour du 2 novembre : il retirait la marge des filtres (Mon travail, Agenda, Risques)
    expect(styles).not.toMatch(/\[data-style='registre'\][^{]*\[role='group'\]/)
    expect(readFileSync(resolve(__dirname, '../components/ui/Tabs.tsx'), 'utf8')).toContain('sl-segmented')
    // Les vues du budget passent par la brique (0.7.2) : elles en ont la classe
    expect(readFileSync(resolve(__dirname, '../domains/projects/BudgetPanel.tsx'), 'utf8')).toContain('<Segmented')
  })
})

// Les autres styles (relecture de la 1.2.0) : les mêmes pastilles à 4,5:1, en clair et en sombre
describe('pastilles de gravité dans chaque style', () => {
  const lt = block("[data-theme='light']")
  const dk = { ...lt, ...block("[data-theme='dark']") }
  const styles = {
    'éditorial clair': { ...lt, ...block("[data-style='editorial']") },
    'éditorial sombre': { ...dk, ...block("[data-style='editorial']"), ...block("[data-style='editorial'][data-theme='dark']") },
    'pilotage clair': { ...lt, ...block("[data-style='pilotage']") },
    'pilotage sombre': { ...dk, ...block("[data-style='pilotage']"), ...block("[data-style='pilotage'][data-theme='dark']") },
    'tech sombre': { ...dk, ...block("[data-style='tech']") },
    'tech clair': { ...lt, ...block("[data-style='tech']"), ...block("[data-style='tech'][data-theme='light']") },
  }
  for (const [name, t] of Object.entries(styles)) {
    it(name, () => {
      for (const tone of ['calm', 'swell', 'rough']) {
        for (const back of ['surface', 'bg', 'sunken']) {
          expect(contrast(t[tone], mix(t[tone], t[back], 0.12)), `${tone} sur ${back}`).toBeGreaterThanOrEqual(4.5)
        }
      }
    })
  }
})
