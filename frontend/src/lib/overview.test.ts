import { describe, expect, it } from 'vitest'

import type { MapProject } from '../api'
import { synthesis, timeline, timelineWindow } from './overview'

const project = (over: Partial<MapProject>): MapProject => ({
  id: over.id ?? 'p',
  name: over.name ?? 'Projet',
  masked: false,
  kind: 'project',
  parent_id: null,
  top_id: over.id ?? 'p',
  rank: 1,
  portfolio_id: null,
  org_unit_id: null,
  type_id: null,
  theme_ids: [],
  status: 'active',
  weather: 'calm',
  progress: 50,
  budget_planned: 100_000,
  budget_committed: 40_000,
  effort_total: 10,
  effort_left: 5,
  delta_weeks: 0,
  protected_risk: false,
  risk_max: 0,
  stale_days: 1,
  start_date: '2026-09-01',
  end_date: '2027-03-31',
  has_plan: true,
  ...over,
})

const masked = project({ id: 'm', name: '', masked: true, weather: null, progress: null, risk_max: null, start_date: null, end_date: null, rank: 3 })

describe('synthèse de la Vue d’ensemble', () => {
  it('compte la ligne confidentielle sans lire sa météo ni ses risques', () => {
    const s = synthesis([
      project({ id: 'a', weather: 'rough', risk_max: 12 }),
      project({ id: 'b', weather: 'swell', risk_max: 6 }),
      project({ id: 'c', weather: 'calm', budget_committed: 150_000, protected_risk: true }),
      masked,
    ])
    expect(s).toMatchObject({ count: 4, masked: 1, rough: 1, swell: 1, protectedRisk: 1, overBudget: 1, risksHigh: 1, risksModerate: 1, risksVisible: true })
  })

  it('dit quand les risques ne sont pas lisibles', () => {
    expect(synthesis([project({ risk_max: null })]).risksVisible).toBe(false)
  })
})

describe('frise du portefeuille', () => {
  it('part du mois en cours, sur quatorze mois, et place aujourd’hui', () => {
    const { window } = timelineWindow('2026-11-10')
    expect(window.months).toHaveLength(14)
    expect(window.months[0]).toMatch(/26$/)
    expect(window.months[2]).toMatch(/27$/)
    expect(window.todayAt).toBeGreaterThan(0.015)
    expect(window.todayAt).toBeLessThan(0.03)
  })

  it('range par rang, rogne le passé et ne date pas la ligne confidentielle', () => {
    const rows = timeline(
      [
        project({ id: 'b', rank: 2, name: 'B' }),
        project({ id: 'a', rank: 1, name: 'A', start_date: '2025-01-01', end_date: '2026-12-31' }),
        project({ id: 'done', rank: 0, status: 'done' }),
        masked,
      ],
      '2026-11-10',
    )
    expect(rows.map((r) => r.id)).toEqual(['a', 'b', 'm'])
    expect(rows[0].bar?.from).toBe(0)
    expect(rows[0].bar!.to).toBeGreaterThan(0)
    expect(rows[2]).toMatchObject({ masked: true, bar: null, look: 'masked', protectedRisk: false })
  })

  it('garde dix projets au plus', () => {
    const many = Array.from({ length: 15 }, (_, i) => project({ id: `p${i}`, rank: i + 1 }))
    expect(timeline(many, '2026-11-10')).toHaveLength(10)
  })
})
