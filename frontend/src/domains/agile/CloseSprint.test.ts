import { describe, expect, it } from 'vitest'

import type { SprintItem } from '../../api'
import { carryTargets } from './CloseSprint'

const sprint = (id: string, start: string, status: SprintItem['status'] = 'planned', kind: SprintItem['kind'] = 'sprint'): SprintItem => ({
  id, kind, name: id, goal: null, notes: null, start_date: start, end_date: start, status,
  committed_points: null, done_points: null, points: 0, points_done: 0, product_owner_id: null, carried_count: null, carried_to_id: null, retro_summary: null,
})

describe('carryTargets (P22)', () => {
  it('propose les sprints planifiés, le plus proche d’abord, sans inter-sprint ni sprint clos', () => {
    const current = sprint('S4', '2026-11-02', 'active')
    const all = [current, sprint('S6', '2026-11-30'), sprint('S5', '2026-11-16'), sprint('L', '2026-11-14', 'planned', 'lull'), sprint('S3', '2026-10-19', 'closed')]
    expect(carryTargets(all, current).map((s) => s.id)).toEqual(['S5', 'S6'])
  })
})
