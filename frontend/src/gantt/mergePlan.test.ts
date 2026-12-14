import { describe, expect, it } from 'vitest'

import type { Plan, PlanTask } from '../api'
import { mergePlan } from './mergePlan'

const task = (id: string, sort_order: number, start_date: string) =>
  ({ id, sort_order, start_date, end_date: start_date, version: 1, name: id, kind: 'task' }) as PlanTask

const plan = (over: Partial<Plan>): Plan =>
  ({
    project_id: 'p',
    project_name: 'P',
    has_plan: true,
    start_date: '2027-01-04',
    end_date: '2027-02-01',
    progress: 10,
    tasks: [],
    dependencies: [],
    access: {},
    board_columns: [],
    sprints: [],
    teams: [],
    companies: [],
    people: [],
    assignable: {},
    ...over,
  }) as Plan

describe('mergePlan', () => {
  const before = plan({
    tasks: [task('a', 1, '2027-01-04'), task('b', 2, '2027-01-05'), task('c', 3, '2027-01-06')],
    dependencies: [{ id: 'd', predecessor_id: 'a', successor_id: 'b', lag_days: 0, link_type: 'FS' }],
    sprints: [{ id: 's', kind: 'sprint', name: 'S1', start_date: '2027-01-04', end_date: '2027-01-15', status: 'active' } as Plan['sprints'][0]],
    people: [{ id: 'u1', name: 'Anne' }],
    assignable: { t: [{ id: 'u1', name: 'Anne' }] },
  })

  it('reporte les éléments changés et garde le reste', () => {
    const delta = plan({
      partial: true,
      progress: 40,
      tasks: [{ ...task('b', 2, '2027-01-08'), version: 2 }],
      people: [{ id: 'u2', name: 'Bruno' }],
    })
    const out = mergePlan(before, delta)
    expect(out.partial).toBe(false)
    expect(out.progress).toBe(40)
    expect(out.tasks.map((t) => [t.id, t.version, t.start_date])).toEqual([
      ['a', 1, '2027-01-04'],
      ['b', 2, '2027-01-08'],
      ['c', 1, '2027-01-06'],
    ])
    expect(out.dependencies).toBe(before.dependencies)
    expect(out.sprints).toBe(before.sprints)
    expect(out.assignable).toBe(before.assignable)
    expect(out.people?.map((p) => p.name)).toEqual(['Anne', 'Bruno'])
  })

  it('prend une réponse complète telle quelle', () => {
    const full = plan({ tasks: [task('z', 1, '2027-01-04')] })
    expect(mergePlan(before, full)).toBe(full)
    expect(mergePlan(null, { ...full, partial: true }).tasks[0].id).toBe('z')
  })
})
