import { describe, expect, it } from 'vitest'

import { daysUntil, expectedProgress, nextMilestone, plannedToDate } from './expected'

describe('avancement prévu à date', () => {
  it('suit le calendrier entre le début et la fin', () => {
    expect(expectedProgress('2026-01-01', '2026-12-31', '2026-07-02')).toBe(50)
    expect(expectedProgress('2026-01-01', '2026-12-31', '2025-12-01')).toBe(0)
    expect(expectedProgress('2026-01-01', '2026-12-31', '2027-03-01')).toBe(100)
  })

  it('ne dit rien sans dates cohérentes', () => {
    expect(expectedProgress(null, '2026-12-31', '2026-07-01')).toBeNull()
    expect(expectedProgress('2026-12-31', '2026-01-01', '2026-07-01')).toBeNull()
  })
})

describe('prochain jalon', () => {
  const m = (name: string, due_date: string, done = false, overdue = false) => ({ name, due_date, done, overdue })

  it('prend le retard d’abord, puis la date la plus proche', () => {
    expect(nextMilestone([m('B', '2027-02-01'), m('A', '2026-12-01'), m('fait', '2026-11-01', true)])?.name).toBe('A')
    expect(nextMilestone([m('A', '2026-12-01'), m('retard', '2026-10-01', false, true)])?.name).toBe('retard')
    expect(nextMilestone([m('fait', '2026-11-01', true)])).toBeNull()
  })

  it('compte les jours jusqu’à une date', () => {
    expect(daysUntil('2026-11-20', '2026-11-10')).toBe(10)
    expect(daysUntil('2026-11-01', '2026-11-10')).toBe(-9)
  })
})

describe('un seul prévu à date par fiche', () => {
  it('reprend la projection du planning quand elle porte sur tout le projet', () => {
    expect(plannedToDate(76, { planned_pct: 77.8, scope: 'project' })).toBe(78)
    expect(plannedToDate(76, { planned_pct: 77.8 })).toBe(78)
  })

  it('garde le rythme du calendrier sans projection, ou si elle ne couvre que des tâches visibles', () => {
    expect(plannedToDate(76, null)).toBe(76)
    expect(plannedToDate(76, undefined)).toBe(76)
    expect(plannedToDate(76, { planned_pct: null, scope: 'project' })).toBe(76)
    expect(plannedToDate(76, { planned_pct: 40, scope: 'visible' })).toBe(76)
  })

  it('ne dit rien quand la fiche n’a pas de repère (projet non actif)', () => {
    expect(plannedToDate(null, { planned_pct: 77.8, scope: 'project' })).toBeNull()
  })
})
