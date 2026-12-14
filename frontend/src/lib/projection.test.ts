import { describe, expect, it } from 'vitest'

import type { FlowForecast, Projection } from '../api'
import { baselineGap, costLabel, forecastBasis, projectionScope, slipLabel } from './projection'

const projection = (over: Partial<Projection> = {}): Projection => ({
  project_id: 'p1',
  project_name: 'Migration Microsoft 365',
  as_of: '2026-10-30',
  planned_pct: 100,
  earned_pct: 83.8,
  spi: 0.84,
  forecast_end: '2026-12-01',
  planned_end: '2026-11-28',
  slip_days: 3,
  cpi: null,
  estimate_at_completion: null,
  budget_planned: null,
  hypotheses: [],
  verdict: '',
  scope: 'project',
  tasks_counted: 5,
  cost_basis: null,
  ...over,
})

describe('projection (audit A09)', () => {
  it('garde les jours sous une semaine, jamais « +0 sem. »', () => {
    expect(slipLabel(3)).toBe('+3 j de retard')
    expect(slipLabel(-2)).toBe("−2 j d'avance")
    expect(slipLabel(0)).toBe('à la date prévue')
    expect(slipLabel(28)).toBe('+4 sem.')
    expect(slipLabel(null)).toBeNull()
    for (let d = 1; d < 7; d++) expect(slipLabel(d)).not.toContain('sem.')
  })

  it('annonce son périmètre quand il ne couvre que les tâches visibles', () => {
    expect(projectionScope(projection())).toBeNull()
    expect(projectionScope(projection({ scope: 'visible', tasks_counted: 2 }))).toContain('les 2 tâches qui vous sont visibles')
    expect(projectionScope(projection({ scope: 'visible', tasks_counted: 0 }))).toContain('Aucune tâche')
  })

  it('nomme approximation un coût projeté sur l’engagé', () => {
    expect(costLabel(projection({ cost_basis: 'committed' }))).toBe('Coût à terminaison (approximation)')
    expect(costLabel(projection({ cost_basis: 'invoiced' }))).toBe('Coût à terminaison')
  })
})

const forecast = (over: Partial<FlowForecast> = {}): FlowForecast => ({
  remaining: 2,
  p50: null,
  p85: null,
  status: 'ok',
  observed_weeks: 8,
  finished: 12,
  runs: 2000,
  min_weeks: 4,
  min_finished: 5,
  ...over,
})

describe('prévision Kanban (audit A11)', () => {
  it('dit sa base à côté de la date', () => {
    const b = forecastBasis(forecast({ p50: '2026-11-20', p85: '2026-12-04' }))
    expect(b.reserve).toBeNull()
    expect(b.basis).toContain('Simulation au débit observé')
    expect(b.basis).toContain('8 semaines observées, 12 cartes finies')
    expect(b.basis).toContain('2 cartes restantes')
    expect(b.basis).toContain('périmètre reste stable')
  })

  it('suspend la date sur une seule carte finie', () => {
    const b = forecastBasis(forecast({ status: 'insufficient', finished: 1, observed_weeks: 8 }))
    expect(b.reserve).toContain('Prévision suspendue')
    expect(b.basis).toContain('1 carte finie')
  })

  it('zéro débit et reste nul', () => {
    expect(forecastBasis(forecast({ status: 'no_throughput', finished: 0 })).reserve).toContain('pas de débit mesuré')
    expect(forecastBasis(forecast({ status: 'done', remaining: 0 })).basis).toBe('Aucune carte restante.')
  })
})

describe('fin projetée face au plan validé (rejeu du 18/11)', () => {
  it('dit l’écart en semaines, dans le même repère que la carte', () => {
    expect(baselineGap({ forecast_end: '2027-07-01', baseline_end: '2027-04-01' })).toBe('fin projetée 13 sem. après')
    expect(baselineGap({ forecast_end: '2027-03-04', baseline_end: '2027-04-01' })).toBe('fin projetée 4 sem. avant')
    expect(baselineGap({ forecast_end: '2027-04-02', baseline_end: '2027-04-01' })).toBe('fin projetée au plan validé')
    expect(baselineGap({ forecast_end: null, baseline_end: '2027-04-01' })).toBeNull()
  })
})
