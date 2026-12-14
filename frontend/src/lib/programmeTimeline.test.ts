import { describe, expect, it } from 'vitest'

import { monthLabels, monthTicks, placeOn, timelineRange, type TimelineRow } from './programmeTimeline'

const row = (over: Partial<TimelineRow>): TimelineRow => ({
  id: 'r',
  name: 'R',
  kind: 'subproject',
  status: 'active',
  weather: 'calm',
  progress: 0,
  start_date: null,
  end_date: null,
  ref_start: null,
  ref_end: null,
  milestones: [],
  ...over,
})

describe('frise d’un programme', () => {
  it('borne la frise aux mois entiers, référence et jalons compris', () => {
    const rows = [
      row({ start_date: '2027-03-15', end_date: '2027-06-10' }),
      row({ start_date: '2027-04-01', end_date: '2027-05-01', ref_end: '2027-08-20' }),
      row({ milestones: [{ name: 'J', date: '2027-02-03', done: false, late: true }] }),
    ]
    expect(timelineRange(rows)).toEqual({ start: '2027-02-01', end: '2027-08-31' })
    expect(timelineRange([row({})])).toBeNull()
  })

  it('place les dates et les mois', () => {
    const range = { start: '2027-01-01', end: '2027-01-10' }
    expect(placeOn(range, '2027-01-01')).toBe(0)
    expect(placeOn(range, '2027-01-10', true)).toBe(100)
    expect(placeOn(range, '2027-01-06')).toBe(50)
    expect(placeOn(range, '2026-12-01')).toBe(0)
    const ticks = monthTicks({ start: '2027-11-01', end: '2028-02-29' })
    expect(ticks.map((t) => t.iso)).toEqual(['2027-11-01', '2027-12-01', '2028-01-01', '2028-02-01'])
    expect(ticks[0].at).toBe(0)
  })
})

describe('monthLabels', () => {
  it('espace les libellés et redit l\'année quand elle change', () => {
    const ticks = monthTicks({ start: '2026-07-01', end: '2028-01-31' })
    const labels = monthLabels(ticks)
    expect(ticks.length).toBe(19)
    const shown = labels.filter((l) => l.month >= 0)
    expect(shown.length).toBeLessThanOrEqual(7)
    expect(shown.map((l) => [l.month + 1, l.year])).toEqual([
      [7, 2026], [10, null], [1, 2027], [4, null], [7, null], [10, null], [1, 2028],
    ])
    expect(monthLabels(ticks.slice(0, 5)).every((l) => l.month >= 0)).toBe(true)
  })
})
