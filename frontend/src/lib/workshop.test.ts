import { describe, expect, it } from 'vitest'

import type { PeakProject, PeakView } from '../api'
import { asArbitrationOption, clause, facts, synthesis, workshopLead } from './workshop'

const project = (id: string, end: string | null, state = 'planned'): PeakProject =>
  ({ id, name: id, rank: 1, masked: false, kind: 'project', children: 0, status: 'active', end, state } as unknown as PeakProject)

const view = (projects: PeakProject[], summary: Partial<PeakView['summary']> = {}): PeakView =>
  ({
    projects,
    summary: { shifted: 0, delay_weeks: 0, gain_weeks: 0, conflicts: 0, unplannable: 0, ...summary },
  } as unknown as PeakView)

describe('atelier de décision', () => {
  const base = view([project('Wi-Fi', '2027-03-31'), project('M365', '2026-11-28'), project('Plan mercredi', '2027-02-28')], { conflicts: 4 })

  it('compare une option au plan validé', () => {
    const a = facts('Décaler le Wi-Fi', base, view([project('Wi-Fi', '2027-05-26'), project('M365', '2026-11-28'), project('Plan mercredi', '2027-02-28')], { conflicts: 1, shifted: 1, delay_weeks: 8 }))
    expect(a.worst).toEqual({ id: 'Wi-Fi', name: 'Wi-Fi', weeks: 8 })
    expect(a.changed.map((c) => c.id)).toEqual(['Wi-Fi'])
    expect(clause(a)).toBe('«\u00a0Décaler le Wi-Fi\u00a0» laisse 1 mois d’équipe en surcharge sur dates protégées, repousse «\u00a0Wi-Fi\u00a0» de 8 semaines')
  })

  it('dit ce qui est arrêté et départage les options', () => {
    const a = facts('A', base, view([project('Wi-Fi', '2027-05-26'), project('M365', '2026-11-28'), project('Plan mercredi', '2027-02-28')], { conflicts: 2, delay_weeks: 8 }))
    const b = facts('B', base, view([project('Wi-Fi', '2027-03-31'), project('M365', '2026-11-28'), project('Plan mercredi', null, 'stopped')], { conflicts: 0 }))
    expect(b.stopped).toEqual(['Plan mercredi'])
    expect(synthesis(4, [a, b])).toBe(
      '«\u00a0A\u00a0» laisse 2 mois d’équipe en surcharge sur dates protégées, repousse «\u00a0Wi-Fi\u00a0» de 8 semaines ; «\u00a0B\u00a0» ne laisse aucun mois d’équipe en surcharge sur dates protégées, ne décale aucun projet, arrête «\u00a0Plan mercredi\u00a0». «\u00a0B\u00a0» tient mieux les dates protégées (plan validé : 4 mois d’équipe en surcharge).',
    )
  })

  it('en tête, le verdict seul ; le détail dessous (revue des parcours 0.9.2)', () => {
    const a = facts('A', base, view([project('Wi-Fi', '2027-05-26'), project('M365', '2026-11-28'), project('Plan mercredi', '2027-02-28')], { conflicts: 2, delay_weeks: 8 }))
    const b = facts('B', base, view(base.projects, { conflicts: 0 }))
    const head = workshopLead(4, [a, b])
    expect(head.lead).toBe('« B » tient mieux les dates protégées (plan validé : 4 mois d’équipe en surcharge).')
    expect(head.detail.startsWith('« A » laisse 2 mois')).toBe(true)
    expect(head.detail).not.toContain('tient mieux')
    // Une seule option : son détail sert de tête
    expect(workshopLead(4, [a])).toEqual({ lead: synthesis(4, [a]), detail: '' })
    expect(workshopLead(4, [])).toEqual({ lead: '', detail: '' })
  })

  it('à conflits égaux, compare le retard ; sinon le dit', () => {
    const a = facts('A', base, view(base.projects, { conflicts: 1, delay_weeks: 3 }))
    const b = facts('B', base, view(base.projects, { conflicts: 1, delay_weeks: 1 }))
    expect(synthesis(4, [a, b])).toContain('À conflits égaux, «\u00a0B\u00a0» retarde moins le portefeuille.')
    expect(synthesis(4, [a, a])).toContain('Les deux options se valent sur les dates')
    const c = facts('C', base, view(base.projects, { conflicts: 1, delay_weeks: 3, gain_weeks: 9 }))
    expect(synthesis(4, [a, c])).toContain('«\u00a0C\u00a0» fait gagner le plus de temps')
    expect(synthesis(4, [])).toBe('')
  })

  it('dit quand les chiffres d’une option sont partiels (0.5.2)', () => {
    const partial = { ...view(base.projects, { conflicts: 1 }), coverage: { projects: 18, with_load: 16, share: 89, with_budget: 14, budget_share: 78, threshold: 80, partial: true } } as PeakView
    const a = facts('A', base, partial)
    const b = facts('B', base, view(base.projects, { conflicts: 2 }))
    expect(a.coverage?.partial).toBe(true)
    expect(synthesis(4, [a, b])).toContain('Chiffres partiels pour « A » : moins de 80 % des projets ont une charge ou un budget saisis.')
    expect(synthesis(4, [b, b])).not.toContain('Chiffres partiels')
  })

  it('dit le renfort et son coût', () => {
    const r = facts('Renfort', base, view(base.projects, { conflicts: 0, boost_days: 60, boost_cost: 36000 }))
    expect(clause(r)).toBe('«\u00a0Renfort\u00a0» ne laisse aucun mois d’équipe en surcharge sur dates protégées, ne décale aucun projet, avec un renfort de 60 jours (36\u202f000\u00a0€)')
    expect(asArbitrationOption(r).cost).toBe('Renfort de 60 jours : 36\u202f000\u00a0€')
  })

  it('retire les montants d’un texte destiné à quelqu’un d’autre', () => {
    const r = facts('Renfort', base, view(base.projects, { conflicts: 0, boost_days: 60, boost_cost: 36000 }))
    expect(synthesis(4, [r, r], { amounts: false })).not.toContain('€')
    expect(clause(r, { amounts: false })).toContain('avec un renfort de 60 jours')
  })

  it('réécrit une option pour une demande d’arbitrage', () => {
    const b = facts('B', base, view([project('Wi-Fi', '2027-03-31'), project('M365', '2026-11-28'), project('Plan mercredi', null, 'stopped')], { conflicts: 0 }))
    expect(asArbitrationOption(b)).toEqual({ label: 'B', delay: 'Aucun projet décalé', load: 'Aucun mois d’équipe en surcharge sur dates protégées ; arrête Plan mercredi' })
  })
})
