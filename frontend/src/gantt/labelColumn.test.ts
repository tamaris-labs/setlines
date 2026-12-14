import { describe, expect, it } from 'vitest'

import { clampLabelWidth, defaultLabelWidth, LABEL_MIN, readLabelWidth, storeLabelWidth } from './labelColumn'

const memory = () => {
  const m = new Map<string, string>()
  return { getItem: (k: string) => m.get(k) ?? null, setItem: (k: string, v: string) => void m.set(k, v), removeItem: (k: string) => void m.delete(k) }
}

describe('colonne des tâches du Gantt', () => {
  it('s’ajuste au nom le plus long, sans dépasser 420 px ni 45 % de l’écran', () => {
    expect(defaultLabelWidth(['Recette'], 1200)).toBe(260)
    const long = 'Rédaction du cahier des charges et consultation des entreprises'
    expect(defaultLabelWidth([long], 1200)).toBe(420)
    expect(defaultLabelWidth([long], 700)).toBe(315)
    expect(defaultLabelWidth(['Analyse des besoins métier'], 1200)).toBe(Math.round(150 + 26 * 7.6))
  })

  it('ne descend jamais sous le minimum', () => {
    expect(defaultLabelWidth(['x'], 200)).toBe(LABEL_MIN)
    expect(clampLabelWidth(40, 1200)).toBe(LABEL_MIN)
  })

  it('une largeur tirée à la main laisse voir les barres', () => {
    expect(clampLabelWidth(500, 1200)).toBe(500)
    expect(clampLabelWidth(1100, 1200)).toBe(840)
  })

  it('garde la largeur choisie, et l’oublie sur demande', () => {
    const s = memory()
    expect(readLabelWidth(s)).toBeNull()
    storeLabelWidth(377.6, s)
    expect(readLabelWidth(s)).toBe(378)
    storeLabelWidth(null, s)
    expect(readLabelWidth(s)).toBeNull()
  })

  it('ignore une valeur invalide ou un stockage qui refuse', () => {
    const s = memory()
    s.setItem('setline.gantt.labelWidth', 'abc')
    expect(readLabelWidth(s)).toBeNull()
    const broken = { getItem: () => { throw new Error('bloqué') }, setItem: () => { throw new Error('bloqué') }, removeItem: () => undefined }
    expect(readLabelWidth(broken)).toBeNull()
    expect(() => storeLabelWidth(300, broken)).not.toThrow()
  })
})
