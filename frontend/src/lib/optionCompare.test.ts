import { describe, expect, it } from 'vitest'

import { better, compareRows } from './optionCompare'
import type { OptionFacts } from './workshop'

const option = (over: Partial<OptionFacts>): OptionFacts => ({
  name: 'Option',
  conflicts: 0,
  shifted: 0,
  delayWeeks: 0,
  gainWeeks: 0,
  unplannable: 0,
  boostDays: 0,
  boostCost: null,
  stopped: [],
  suspended: [],
  worst: null,
  changed: [],
  ...over,
})

describe('atelier : comparaison ligne à ligne', () => {
  it('la meilleure valeur est la plus basse, sauf pour le gain', () => {
    expect(better(1, 3, 'lower')).toBe('a')
    expect(better(1, 3, 'higher')).toBe('b')
    expect(better(2, 2, 'lower')).toBeNull()
  })

  it('aligne A et B sur les mêmes critères et repère la meilleure ligne par ligne', () => {
    const rows = compareRows(option({ conflicts: 2, shifted: 1, delayWeeks: 4 }), option({ conflicts: 0, shifted: 3, gainWeeks: 2 }))
    const by = Object.fromEntries(rows.map((r) => [r.key, r.best]))
    expect(by).toMatchObject({ conflicts: 'b', shifted: 'a', delay: 'b', gain: 'b', unplannable: null })
    expect(rows.find((r) => r.key === 'conflicts')?.bad).toBe(true)
  })

  it('ne montre le renfort et son coût que si une option en porte', () => {
    expect(compareRows(option({}), option({})).map((r) => r.key)).not.toContain('boost')
    const keys = compareRows(option({ boostDays: 10, boostCost: 8000 }), option({})).map((r) => r.key)
    expect(keys).toContain('boost')
    expect(keys).toContain('cost')
  })
})
