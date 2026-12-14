import { describe, expect, it } from 'vitest'

import { euros } from './format'
import { INVESTMENT_OPTIONS, asInvestment, cleanDraft, draftProblem, impactLine, pendingTitle } from './arbitrations'

const draft = {
  recipient_id: 'u1',
  question: 'Décaler la généralisation ?',
  options: [{ label: 'Décaler', delay: '+2 mois' }, { label: 'Maintenir' }],
  recommended: 0,
  rationale: '  ',
  due_date: '2026-11-02',
}

describe('arbitrages', () => {
  it('résume les impacts renseignés', () => {
    expect(impactLine({ label: 'A', delay: '+2 mois', cost: null, load: '-20 jours' })).toBe('Délai +2 mois · Charge -20 jours')
    expect(impactLine({ label: 'A' })).toBe('')
  })

  it('dit ce qui manque', () => {
    expect(draftProblem(draft, '2026-10-26')).toBeNull()
    expect(draftProblem({ ...draft, recipient_id: '' }, '2026-10-26')).toMatch(/destinataire/)
    expect(draftProblem({ ...draft, options: [{ label: 'Seule' }] }, '2026-10-26')).toMatch(/deux options/)
    expect(draftProblem({ ...draft, options: [{ label: 'A' }, { label: ' ' }] }, '2026-10-26')).toMatch(/libellé/)
    expect(draftProblem(draft, '2026-11-10')).toMatch(/passée/)
  })

  it('demande d’investissement (0.8.2) : options fixes, montant obligatoire', () => {
    const inv = asInvestment(draft)
    expect(inv.kind).toBe('investment')
    expect(inv.options.map((o) => o.label)).toEqual([...INVESTMENT_OPTIONS])
    expect(inv.recommended).toBeNull()
    expect(draftProblem(inv, '2026-10-26')).toMatch(/montant/)
    expect(draftProblem({ ...inv, amount: 450000 }, '2026-10-26')).toBeNull()
    // Revenir à une décision : les options d'avant à refaire, plus de montant envoyé
    const back = cleanDraft({ ...inv, amount: 450000, kind: 'decision' })
    expect(back.amount).toBeNull()
  })

  it('nettoie le brouillon', () => {
    const clean = cleanDraft(draft)
    expect(clean.rationale).toBeNull()
    expect(clean.options[1]).toEqual({ label: 'Maintenir', delay: null, cost: null, load: null })
  })

  it('le comité lit le montant d’une demande d’investissement, sinon la seule question', () => {
    expect(pendingTitle({ question: 'Ligne 3 ?' })).toBe('Ligne 3 ?')
    expect(pendingTitle({ question: 'Ligne 3 ?', investment: true, amount: 450000 })).toBe(`Investissement de ${euros(450000)} : Ligne 3 ?`)
    expect(pendingTitle({ question: 'Ligne 3 ?', investment: true, amount: null })).toBe('Investissement : Ligne 3 ?')
  })
})

describe('impacts sans valeur', () => {
  it('« aucun » se dit « Aucun délai », pas « Délai aucun »', () => {
    expect(impactLine({ label: 'A', delay: 'aucun', cost: 'Aucun', load: '-20 jours' })).toBe('Aucun délai · Aucun coût · Charge -20 jours')
  })
})
