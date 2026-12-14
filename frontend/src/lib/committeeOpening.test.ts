import { describe, expect, it } from 'vitest'

import type { CommitteeLine, CommitteeOut } from '../api'
import { opening } from './committeeOpening'

const line = (name: string, extra: Partial<CommitteeLine> = {}): CommitteeLine => ({
  id: name,
  name,
  masked: false,
  hidden: false,
  org_unit: null,
  status: 'active',
  weather: 'calm',
  progress: 50,
  start_date: null,
  end_date: null,
  delta_weeks: null,
  slip_weeks: null,
  protected_risk: false,
  risk_max: null,
  budget_planned: null,
  budget_committed: null,
  budget_spent: null,
  pending: [],
  link: null,
  ...extra,
})

const committee = (lines: CommitteeLine[]): CommitteeOut => ({
  id: 'c',
  title: 'Comité',
  held_on: '2026-12-04',
  location: null,
  notes: null,
  closed: false,
  closed_at: null,
  author: null,
  can_edit: true,
  lines,
  totals: { budget_planned: null, budget_committed: null, budget_spent: null, partial: false },
})

const ask = (id: string, due_date: string) => ({ id, question: 'q', due_date, recipient: 'r' })

describe('diapositive d’ouverture d’un comité (0.5.2)', () => {
  it('compte la météo, les décisions attendues et les retards des seuls projets présentés', () => {
    const o = opening(
      committee([
        line('A', { weather: 'rough', pending: [ask('1', '2026-11-28'), ask('2', '2026-12-10')] }),
        line('B', { weather: 'swell' }),
        line('C'),
        line('Confidentiel', { masked: true, weather: 'rough', pending: [ask('3', '2026-11-01')] }),
        line('Projet non visible', { masked: true, hidden: true, weather: null }),
      ]),
      '2026-12-04',
    )
    expect(o.presented).toBe(3)
    expect(o.weather).toEqual({ calm: 1, swell: 1, rough: 1 })
    expect([o.pending, o.late]).toEqual([2, 1])
    // Le confidentiel est compté sans nom ; l'invisible n'est pas compté
    expect(o.confidential).toBe(1)
    expect(o.agenda.map((l) => l.name)).toEqual(['A', 'B', 'C'])
  })

  it('garde quatre projets à l’ordre du jour et compte les autres', () => {
    const o = opening(committee(['A', 'B', 'C', 'D', 'E', 'F'].map((n) => line(n))), '2026-12-04')
    expect(o.agenda).toHaveLength(4)
    expect(o.more).toBe(2)
  })
})
