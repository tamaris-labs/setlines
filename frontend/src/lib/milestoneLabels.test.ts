import { describe, expect, it } from 'vitest'

import { labelWidth, placeLabels } from './milestoneLabels'

describe('étiquettes des jalons de la frise', () => {
  it('estime la largeur au nombre de caractères', () => {
    expect(labelWidth('Mi-mandat')).toBe(14 + 9 * 7)
    expect(labelWidth('Élections', { charPx: 10, markPx: 0 })).toBe(90)
  })

  it('garde un seul rang quand les étiquettes ont la place', () => {
    const layout = placeLabels(
      [
        { key: 'a', at: 0.1, text: 'Début' },
        { key: 'b', at: 0.5, text: 'Mi-mandat' },
      ],
      700,
    )
    expect(layout.rows).toBe(1)
    expect(layout.labels.map((l) => l.row)).toEqual([0, 0])
  })

  it('descend d’un rang l’étiquette qui chevaucherait sa voisine (démo : mi-mandat et élections)', () => {
    // Plan 2026-2031 : mi-mandat fin juin 2029, élections le 15 mars 2031 ; frise de 700 px
    const layout = placeLabels(
      [
        { key: 'elections', at: 0.87, text: 'Élections municipales' },
        { key: 'mi', at: 0.58, text: 'Mi-mandat' },
      ],
      700,
    )
    const row = Object.fromEntries(layout.labels.map((l) => [l.key, l.row]))
    // En fin de frise, l'étiquette s'aligne à gauche du jalon : elle chevaucherait le mi-mandat
    expect(row.mi).toBe(0)
    expect(row.elections).toBe(1)
    expect(layout.labels.find((l) => l.key === 'elections')?.anchor).toBe('end')
    expect(layout.rows).toBe(2)
  })

  it('réutilise le premier rang libre', () => {
    const layout = placeLabels(
      [
        { key: 'a', at: 0.1, text: 'Un long jalon' },
        { key: 'b', at: 0.12, text: 'Un autre' },
        { key: 'c', at: 0.6, text: 'Loin' },
      ],
      1000,
    )
    expect(layout.labels.map((l) => [l.key, l.row])).toEqual([
      ['a', 0],
      ['b', 1],
      ['c', 0],
    ])
  })

  it('aucune étiquette ne chevauche une autre du même rang', () => {
    const items = Array.from({ length: 12 }, (_, i) => ({ key: String(i), at: (i * 7) % 100 / 100, text: 'Jalon '.repeat(1 + (i % 3)) }))
    const track = 800
    const layout = placeLabels(items, track)
    const span = (k: string) => {
      const l = layout.labels.find((x) => x.key === k)!
      const w = labelWidth(items.find((x) => x.key === k)!.text)
      const x = l.at * track
      return { row: l.row, from: l.anchor === 'start' ? x - 4 : x - w, to: l.anchor === 'start' ? x - 4 + w : x }
    }
    const spans = items.map((i) => span(i.key))
    for (const a of spans) for (const b of spans) if (a !== b && a.row === b.row) expect(a.to <= b.from || b.to <= a.from).toBe(true)
  })

  it('rien à placer : un rang', () => {
    expect(placeLabels([], 500)).toEqual({ labels: [], rows: 1 })
  })
})
