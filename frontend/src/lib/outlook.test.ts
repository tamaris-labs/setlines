import { describe, expect, it } from 'vitest'

import { definitions } from './indicators'
import {
  definitionFor,
  futureStops,
  indicatorKeys,
  monthEnds,
  outlookSummary,
  projectionTitle,
  sliderLabel,
  sliderStops,
  timeMode,
} from './outlook'

const TODAY = '2026-11-01'

describe('curseur temporel vers l’avant (lot EJ)', () => {
  it('distingue le passé, aujourd’hui et la projection', () => {
    expect(timeMode(null, TODAY)).toBe('today')
    expect(timeMode(TODAY, TODAY)).toBe('today')
    expect(timeMode('2026-10-26', TODAY)).toBe('past')
    expect(timeMode('2027-06-30', TODAY)).toBe('future')
    expect(sliderLabel('2027-06-30', TODAY)).toBe('projeté au 30 juin 2027')
    expect(sliderLabel('2026-10-26', TODAY)).toMatch(/^au 26 /)
    expect(sliderLabel(null, TODAY)).toBe('aujourd’hui')
    expect(projectionTitle('2027-06-30')).toBe('Projection au 30 juin 2027, au rythme constaté')
  })

  it('propose les fins de mois à venir, années bissextiles comprises', () => {
    expect(monthEnds(TODAY, 4)).toEqual(['2026-11-30', '2026-12-31', '2027-01-31', '2027-02-28'])
    expect(monthEnds('2027-12-31', 3)).toEqual(['2028-01-31', '2028-02-29', '2028-03-31'])
    expect(monthEnds(TODAY, 12)).toHaveLength(12)
  })

  it('propose douze fins de mois, les mêmes quelle que soit la date affichée', () => {
    const stops = futureStops(TODAY)
    expect(stops).toHaveLength(12)
    expect(stops[0]).toBe('2026-11-30')
    expect(stops.at(-1)).toBe('2027-10-31')
  })

  it('place aujourd’hui entre les photos passées et les projections', () => {
    expect(sliderStops(['2026-10-19', '2026-10-26', TODAY], TODAY, ['2026-11-30'])).toEqual(['2026-10-19', '2026-10-26', null, '2026-11-30'])
  })

  it('ne garde que les indicateurs qui ont un sens projeté', () => {
    expect(indicatorKeys('future')).toEqual(['weather', 'progress', 'delay', 'protected'])
    expect(indicatorKeys('future')).not.toContain('stale')
    expect(indicatorKeys('past')).toEqual(['weather', 'progress', 'budget'])
    expect(indicatorKeys('today')).toHaveLength(6)
    expect(definitionFor('delay', 'future', definitions).label).toBe('Retard projeté')
    expect(definitionFor('delay', 'today', definitions)).toBe(definitions.delay)
  })

  it('explique l’état projeté de chaque projet', () => {
    const base = { phase: 'running', basis: 'pace', planned_pct: 80, forecast_end: '2027-09-03', slip_days: 63 } as const
    expect(outlookSummary(base, 62)).toBe('prévu 80 % · projeté 62 % · fin projetée 3 sept. 2027 (+9 sem.), au rythme constaté.')
    expect(outlookSummary({ ...base, phase: 'done', slip_days: 0 }, 100)).toBe('Terminé à cette date : fin projetée 3 sept. 2027 (à l’heure).')
    expect(outlookSummary({ ...base, phase: 'not_started', basis: 'plan' }, 0)).toMatch(/^Pas encore commencé/)
    expect(outlookSummary({ ...base, basis: 'stalled', forecast_end: null, slip_days: null }, 0)).toMatch(/non projetable/)
    expect(outlookSummary({ ...base, phase: 'frozen', basis: 'frozen' }, 40)).toMatch(/inchangé/)
    expect(outlookSummary(null, 40)).toBeNull()
  })
})
