import { describe, expect, it } from 'vitest'

import { clientFigures } from './client'

describe('projet client (lot PB, rc.20)', () => {
  it('calcule le taux de marge prévu et réalisé', () => {
    const f = clientFigures({ revenue_planned: 200_000, margin_planned: 40_000, revenue_actual: 100_000, margin_actual: 20_000 })
    expect(f).toMatchObject({ plannedRate: 20, actualRate: 20, rate: 20, warning: null })
  })
  it('alerte sur une marge négative ou en retrait', () => {
    expect(clientFigures({ revenue_actual: 50_000, margin_actual: -2_000 }).warning).toMatch(/négative/)
    expect(clientFigures({ revenue_planned: 100, margin_planned: 25, revenue_actual: 100, margin_actual: 10 }).warning).toMatch(/10 % réalisés contre 25 %/)
  })
  it('ne dit rien sans montants', () => {
    expect(clientFigures({})).toMatchObject({ rate: null, warning: null })
  })
})
