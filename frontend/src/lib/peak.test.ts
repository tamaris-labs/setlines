import { describe, expect, it } from 'vitest'

import { changes, emptyScenario, friezeLabelled, loadTone, maskedRuns, move, needMoved, position, unplannableLabel, weeks } from './peak'

describe('peak', () => {
  it('ne pose pas deux libellés l’un sur l’autre quand la frise commence en cours de mois (8 décembre)', () => {
    const months = ['2026-12-08', '2027-01-01', '2027-02-01', '2027-03-01', '2027-04-01', '2028-01-01']
    expect(friezeLabelled(months)).toEqual([1, 5])
    expect(friezeLabelled(months.slice(1))).toEqual([0, 4])
    expect(friezeLabelled(['2026-09-01', '2026-10-01', '2026-11-01', '2026-12-01', '2027-01-01'])).toEqual([0, 4])
    expect(friezeLabelled([])).toEqual([])
  })

  it('déplace un élément sans toucher à la liste d’origine', () => {
    const list = ['a', 'b', 'c', 'd']
    expect(move(list, 3, 0)).toEqual(['d', 'a', 'b', 'c'])
    expect(move(list, 0, 2)).toEqual(['b', 'c', 'a', 'd'])
    expect(move(list, 0, 9)).toBe(list)
    expect(list).toEqual(['a', 'b', 'c', 'd'])
  })

  it('compte les changements du scénario', () => {
    const s = emptyScenario()
    expect(changes(s, ['a', 'b'])).toBe(0)
    expect(changes({ ...s, order: ['b', 'a'] }, ['a', 'b'])).toBe(1)
    expect(changes({ ...s, order: ['d', 'a', 'b', 'c'] }, ['a', 'b', 'c', 'd'])).toBe(1) // un seul geste
    expect(changes({ ...s, actions: { a: { action: 'stop' } } }, ['a', 'b'])).toBe(1)
  })

  it('place une date sur la frise', () => {
    expect(position('2027-01-01', '2027-01-01', 12)).toBe(0)
    expect(position('2027-07-01', '2027-01-01', 12)).toBe(50)
    expect(position('2027-12-31', '2027-01-01', 12, true)).toBe(100)
    expect(position('2026-01-01', '2027-01-01', 12)).toBe(0)
  })

  it('colore la charge et dit l’écart', () => {
    expect(loadTone(0, 40)).toBe('empty')
    expect(loadTone(20, 40)).toBe('calm')
    expect(loadTone(38, 40)).toBe('swell')
    expect(loadTone(45, 40)).toBe('rough')
    expect(weeks(3)).toBe('+3 sem.')
    expect(weeks(-2)).toBe('−2 sem.')
    expect(weeks(0)).toBe("à l'heure")
  })
})

describe('projet non planifiable (arbitrage A2)', () => {
  it('dit jusqu’où il est placé et ce qui déborde', () => {
    expect(unplannableLabel({ placed_until: '2029-12-01', beyond_days: 40 })).toBe('Placé jusqu’en déc. 2029, reste 40 jours hors des 36 mois')
    expect(unplannableLabel({ placed_until: null, beyond_days: null })).toBe('Ne tient pas dans les 36 mois')
  })
})

describe('needMoved (0.2.1, C4)', () => {
  it('signale un besoin revu depuis la validation', () => {
    const budget = [{ year: 2026, baseline: 168_808 }, { year: 2028, baseline: 0 }]
    expect(needMoved(budget, [{ year: 2026, scenario: 265_176 }, { year: 2028, scenario: 225_258 }])).toBe(true)
    expect(needMoved(budget, [{ year: 2026, scenario: 168_900 }, { year: 2028, scenario: 0 }])).toBe(false)
    expect(needMoved(null, [])).toBe(false)
  })
})

describe('maskedRuns', () => {
  it('regroupe les projets non visibles qui se suivent', () => {
    const rows = [
      { rank: 1 },
      { rank: 2, masked: true },
      { rank: 3, masked: true },
      { rank: 4, masked: true },
      { rank: 5 },
      { rank: 6, masked: true },
    ]
    const runs = maskedRuns(rows)
    expect(runs.map((r) => r.hidden)).toEqual([false, false, true, true, false, false])
    expect(runs[1]).toMatchObject({ count: 3, lastRank: 4 })
    expect(runs[5]).toMatchObject({ count: 1, lastRank: 6 })
  })

  it('garde la place d’une demande insérée entre deux projets non visibles', () => {
    const rows = [{ rank: 1, masked: true }, { rank: 2, masked: true }]
    expect(maskedRuns(rows, (i) => i === 1).map((r) => r.hidden)).toEqual([false, false])
  })
})
