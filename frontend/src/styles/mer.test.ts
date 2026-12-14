import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { describe, expect, it } from 'vitest'

// État de la mer lisible sans la couleur (0.8.5, RGAA 3.1) : les carrés du tableau de bord et leur
// légende se distinguent par leur remplissage, pas seulement par leur teinte.
const css = readFileSync(resolve(__dirname, 'ecrans.css'), 'utf8')

/** Déclarations du bloc dont la liste de sélecteurs contient `selector`. */
function rule(selector: string): string {
  const start = css.search(new RegExp(`${selector.replace(/[[\]'.-]/g, '\\$&')}[^{]*\\{`))
  if (start < 0) throw new Error(`Règle introuvable : ${selector}`)
  const open = css.indexOf('{', start)
  return css.slice(open + 1, css.indexOf('}', open))
}

describe('la mer sans la couleur', () => {
  it('calme en contour : un bord plein autour d’un fond pâle', () => {
    const calm = rule('.sl-sea-cell,')
    expect(calm).toMatch(/border:\s*2px solid var\(--sl-calm\)/)
    expect(calm).toMatch(/background:\s*var\(--sl-calm-soft\)/)
  })

  it('houle hachurée', () => {
    expect(rule(".sl-sea-cell[data-weather='swell']")).toMatch(/repeating-linear-gradient/)
  })

  it('grosse mer pleine, de la couleur de son bord', () => {
    const rough = rule(".sl-sea-cell[data-weather='rough']")
    expect(rough).toMatch(/border-color:\s*var\(--sl-rough\)/)
    expect(rough).toMatch(/background:\s*var\(--sl-rough\)/)
  })

  it('la légende reprend les mêmes signes', () => {
    for (const w of ['swell', 'rough']) expect(css).toContain(`.sl-sea-sign[data-weather='${w}']`)
    const board = readFileSync(resolve(__dirname, '../domains/portfolio/DayBoard.tsx'), 'utf8')
    expect(board).toMatch(/className="sl-sea-sign" data-weather=\{w\}/)
  })

  it('les carrés du Panorama aussi : contour, hachures, plein', () => {
    expect(rule(".sl-map-square[data-weather='calm']")).toMatch(/border:\s*2px solid var\(--sl-calm\)/)
    expect(rule(".sl-map-square[data-weather='swell']")).toMatch(/repeating-linear-gradient/)
    expect(rule(".sl-map-square[data-weather='rough']")).toMatch(/background:\s*var\(--sl-rough\)/)
    const map = readFileSync(resolve(__dirname, '../domains/portfolio/MapPage.tsx'), 'utf8')
    expect(map).toMatch(/data-weather=\{p\.masked \? undefined/)
  })
})

describe('la mer, mêmes signes au tableau de bord et au Panorama (0.8.6)', () => {
  it('un même fond pour un même signe', () => {
    expect(rule(".sl-map-square[data-weather='calm']")).toMatch(/background:\s*var\(--sl-calm-soft\)/)
    expect(rule(".sl-map-square[data-weather='swell']")).toContain('var(--sl-swell-soft)')
    expect(css).not.toMatch(/--sl-(calm|swell|rough)-fill/)
  })

  it('petits carrés : hachure plus épaisse ; losange sur une pastille du fond des cartes', () => {
    expect(rule(".sl-map-square[data-weather='swell'][data-small]")).toMatch(/var\(--sl-swell\) 0 3px/)
    const protectedMark = rule('.sl-map-protected')
    expect(protectedMark).toMatch(/background:\s*var\(--sl-surface\)/)
    expect(protectedMark).toMatch(/color:\s*var\(--sl-ink\)/)
    const map = readFileSync(resolve(__dirname, '../domains/portfolio/MapPage.tsx'), 'utf8')
    expect(map).toContain('data-small={side < 24 || undefined}')
    expect(map).toContain('<b className="sl-map-protected">◆</b>')
  })
})
