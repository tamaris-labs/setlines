import { describe, expect, it } from 'vitest'

import { dayGap, movedFromReference, signedDays } from './reference'

const reference = { start_date: '2027-01-04', end_date: '2027-03-01', budget_planned: 120000, milestones: {} }
const current = { start_date: '2027-01-04', end_date: '2027-03-01', budget_planned: 120000 }

describe('référence d’un projet lancé', () => {
  it('ne demande rien à un projet en préparation', () => {
    expect(movedFromReference(null, current, { end_date: '2027-04-01' })).toEqual([])
  })
  it('repère les champs de la référence qui changent vraiment', () => {
    expect(movedFromReference(reference, current, { end_date: '2027-04-01', name: 'x' } as never)).toEqual(['end_date'])
    expect(movedFromReference(reference, current, { budget_planned: 120000 })).toEqual([])
    expect(movedFromReference(reference, current, { budget_planned: 130000, start_date: '2027-01-11' })).toEqual(['start_date', 'budget_planned'])
  })
  it('mesure l’écart en jours', () => {
    expect(dayGap('2027-03-01', '2027-03-13')).toBe(12)
    expect(dayGap('2027-03-01', '2027-02-26')).toBe(-3)
    expect(dayGap('2027-03-01', '2027-03-01')).toBeNull()
    expect(dayGap(null, '2027-03-01')).toBeNull()
    expect(signedDays(12)).toBe('+12 j')
    expect(signedDays(-3)).toBe('−3 j')
  })
})
