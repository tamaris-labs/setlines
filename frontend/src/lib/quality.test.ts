import { describe, expect, it } from 'vitest'

import { qualityCounts } from './quality'

describe('résumé de la qualité des données (rejeu du 18/11)', () => {
  it('range chaque projet une fois : les trois nombres font le total', () => {
    const projects = [
      { findings: [{ level: 'error' }, { level: 'warning' }] }, // à corriger et à vérifier : compté une fois
      { findings: [{ level: 'error' }] },
      { findings: [{ level: 'warning' }, { level: 'warning' }] },
      { findings: [] },
      { findings: [] },
    ]
    const c = qualityCounts(projects)
    expect(c).toEqual({ total: 5, toFix: 2, toCheck: 1, clean: 2 })
    expect(c.toFix + c.toCheck + c.clean).toBe(c.total)
  })
})
