import { describe, expect, it } from 'vitest'

import { coverageRows, partialText } from './coverage'

const base = { projects: 18, with_load: 16, share: 89, with_budget: 14, budget_share: 78, with_dates: 18, dates_share: 100, hidden: 2, threshold: 80, partial: true }

describe('sur quoi reposent les chiffres (0.5.2)', () => {
  it('dit ce qui manque sous le seuil', () => {
    expect(partialText(base)).toBe('Le budget de 4 projets sur 18 n’est pas saisi (78 %, sous le seuil de 80 %) : le besoin par exercice est sous-estimé.')
    expect(partialText({ ...base, partial: false })).toBe('')
  })

  it('compte les projets non visibles et marque la part sous le seuil', () => {
    const rows = coverageRows(base)
    expect(rows[0].value).toBe('18, dont 2 non visibles')
    expect(rows.find((r) => r.label === 'avec un budget')).toEqual({ label: 'avec un budget', value: '14 · 78 %', low: true })
  })

  it('lit une couverture d’avant la 0.5.2, sans budget ni dates', () => {
    expect(coverageRows({ projects: 5, with_load: 5, share: 100 })).toHaveLength(2)
    expect(partialText({ projects: 5, with_load: 5, share: 100 })).toBe('')
  })
})
