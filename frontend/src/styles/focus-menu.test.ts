import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { describe, expect, it } from 'vitest'

// Anneau de focus du menu bleu nuit (0.8.5, RGAA 10.7) : mesuré sur les jetons réels, il doit rester
// à 3:1 au moins sur chaque fond du menu (fond, ligne active, pastille de la barre du bas). L'étude
// de design le craignait trop pâle ; le style Registre le redéfinit en blanc, ce test le garde.
const tokens = readFileSync(resolve(__dirname, 'tokens.css'), 'utf8')
const registre = readFileSync(resolve(__dirname, 'registre.css'), 'utf8')

function block(selector: string): Record<string, string> {
  const start = tokens.indexOf(`${selector} {`)
  if (start < 0) throw new Error(`Bloc introuvable : ${selector}`)
  const body = tokens.slice(start, tokens.indexOf('}', start))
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

const light = block("[data-theme='light']")
const dark = { ...light, ...block("[data-style='registre'][data-theme='dark']") }

describe('anneau de focus du menu sombre', () => {
  it('le menu prend le blanc du menu pour son anneau', () => {
    const menu = registre.slice(0, registre.indexOf('}'))
    expect(menu).toContain('#navigation-principale')
    expect(menu).toMatch(/--sl-focus:\s*var\(--sl-nav-strong\)/)
  })

  for (const [name, t] of [
    ['clair', light],
    ['sombre', dark],
  ] as const) {
    it(`thème ${name} : 3:1 au moins sur le fond, la ligne active et la pastille`, () => {
      for (const bg of ['nav-bg', 'nav-active', 'nav-pill']) {
        expect(contrast(t['nav-strong'], t[bg]), bg).toBeGreaterThanOrEqual(3)
      }
    })
  }
})
