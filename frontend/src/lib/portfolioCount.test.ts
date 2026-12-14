import { describe, expect, it } from 'vitest'
import { asideOf, asideText, groupCount, inProgress } from './portfolioCount'

describe('cartes des directions (N7)', () => {
  it('comptent les projets en cours comme l’en-tête, et disent le reste à côté', () => {
    const leaves = [{ status: 'active' }, { status: 'suspended' }, { status: 'draft' }, { status: 'done' }]
    const { current, aside } = groupCount(leaves)
    expect(current).toHaveLength(2)
    expect(asideText(aside)).toBe('et 1 en préparation, 1 terminé')
  })
})

describe('règle unique de comptage (#302)', () => {
  it('compte les projets lancés ou suspendus', () => {
    expect(['active', 'suspended', 'draft', 'done', 'stopped'].map((status) => inProgress({ status }))).toEqual([true, true, false, false, false])
  })

  it('dit ce qui est laissé de côté', () => {
    const leaves = [
      { status: 'active', masked: true },
      { status: 'active' },
      { status: 'draft' },
      { status: 'done' },
      { status: 'stopped' },
    ]
    expect(asideOf(leaves)).toEqual({ masked: 1, preparing: 1, closed: 2 })
    expect(asideText(asideOf(leaves))).toBe('dont 1 confidentiel · et 1 en préparation, 2 terminés')
    expect(asideText({})).toBe('')
    // La DGS lit toute l'organisation sans le confidentiel : elle l'apprend, comme au comité (P5)
    expect(asideText({ hidden: 1, preparing: 1 })).toBe('total partiel : 1 projet que vous ne lisez pas · et 1 en préparation')
  })
})
