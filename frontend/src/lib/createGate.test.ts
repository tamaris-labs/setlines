import { describe, expect, it } from 'vitest'
import { createGate } from './createGate'

describe('Nouveau projet sans choix (#290)', () => {
  it("dit à l'administratrice de créer d'abord un portefeuille, pas qu'elle manque de droits", () => {
    expect(createGate({ portfolios: [], parents: [] }, true)).toBe('no-portfolio')
  })
  it('garde le refus pour qui n’a pas de rôle de responsable', () => {
    expect(createGate({ portfolios: [], parents: [] }, false)).toBe('no-rights')
  })
  it('ouvre la création dès qu’un portefeuille ou un parent est proposé', () => {
    expect(createGate({ portfolios: [{}], parents: [] }, false)).toBe('open')
    expect(createGate({ portfolios: [], parents: [{}] }, true)).toBe('open')
  })
})
