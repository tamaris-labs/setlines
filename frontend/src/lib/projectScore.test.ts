import { describe, expect, it } from 'vitest'

import { PANORAMA_MIN, ranked, scoreRows, trendText } from './projectScore'

describe('notation des projets en cours', () => {
  it('dit l’évolution depuis la notation précédente', () => {
    expect(trendText(62, 70, '2026-10-03')).toMatch(/^en baisse de 8 depuis le 3 oct/)
    expect(trendText(70, 62, '2026-10-03')).toMatch(/^en hausse de 8/)
    expect(trendText(62, 62, '2026-10-03')).toMatch(/^stable/)
    expect(trendText(62, null, null)).toBe('')
  })

  it('garde le nom et le poids de chaque notation, et un critère retiré depuis', () => {
    const rows = scoreRows([
      { scored_on: '2026-12-02', author: 'A', score: 62, items: [{ criterion_id: 'v', name: 'Valeur', weight: 3, value: 4 }] },
      { scored_on: '2026-10-03', author: 'A', score: 70, items: [{ criterion_id: 'v', name: 'Valeur', weight: 2, value: 4 }, { criterion_id: null, name: 'Ancien', weight: 1, value: 2 }] },
    ])
    expect(rows).toEqual([
      { key: 'v', name: 'Valeur', weight: 3, values: [4, 4] },
      { key: 'nom:Ancien', name: 'Ancien', weight: 1, values: [null, 2] },
    ])
  })

  it('classe les projets en cours notés, sans les lignes masquées ni les projets clos', () => {
    const out = ranked([
      { id: '1', name: 'B', status: 'active', score: 41 },
      { id: '2', name: 'A', status: 'active', score: 81, score_previous: 70 },
      { id: '3', name: 'C', status: 'done', score: 90 },
      { id: '4', name: 'D', status: 'active', masked: true, score: 95 },
      { id: '5', name: 'E', status: 'active', score: null },
    ])
    expect(out.map((r) => r.id)).toEqual(['2', '1'])
    expect(PANORAMA_MIN).toBe(3)
  })
})
