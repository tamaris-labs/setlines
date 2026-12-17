import { describe, expect, it } from 'vitest'
import { decisionsText, planGapLabel, reasonLabel, splitHidden, weeksLabel } from './committeeLines'

describe('dossier de comité', () => {
  it('regroupe les projets non visibles en un compte', () => {
    const lines = [{ id: 'a', hidden: false }, { id: 'b', hidden: true }, { id: 'c', hidden: true }]
    expect(splitHidden(lines)).toEqual({ shown: [{ id: 'a', hidden: false }], hidden: 2 })
    expect(splitHidden([]).hidden).toBe(0)
  })
  it('écrit un retard avec +, une avance avec un vrai signe moins', () => {
    expect(weeksLabel(3)).toBe('+3')
    expect(weeksLabel(-2)).toBe('−2')
  })
  it('liste les décisions attendues des seuls projets lus', () => {
    const lines = [
      { name: 'Toiture', hidden: false, masked: false, pending: [{ question: 'Valider le devis', due_date: '2026-11-20', recipient: 'Sophie' }] },
      { name: 'Projet non visible', hidden: true, masked: true, pending: [{ question: 'secret', due_date: '2026-11-20', recipient: 'X' }] },
    ]
    expect(decisionsText(lines, (d) => d)).toBe('- Toiture : Valider le devis (le 2026-11-20, décision de Sophie)')
  })
  it('met le code du projet devant son nom (1.2.1)', () => {
    const lines = [{ code: 'P-12', name: 'Toiture', hidden: false, masked: false, pending: [{ question: 'Valider le devis', due_date: '2026-11-20', recipient: '' }] }]
    expect(decisionsText(lines, (d) => d)).toBe('- P-12 Toiture : Valider le devis (le 2026-11-20)')
  })
  it('nomme chaque raison d’inscription', () => {
    expect(reasonLabel('rough')).toBe('Grosse mer')
    expect(reasonLabel('chosen')).toBe('Choisi par le pilote')
  })
})

describe('écart au plan validé (audit 0.1.18, DSI A5)', () => {
  it('dit avant ou après le plan, jamais « d’avance »', () => {
    expect(planGapLabel(-9)).toBe('fin 9 sem. avant le plan validé')
    expect(planGapLabel(3)).toBe('fin 3 sem. après le plan validé')
  })
})
