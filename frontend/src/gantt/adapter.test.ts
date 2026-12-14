import { describe, expect, it } from 'vitest'

import type { Plan, PlanTask } from '../api'
import { FULL_ACCESS } from '../lib/access'
import { dateOf, dayOf, dependencyIndex, diffPlans, isEmpty, newTaskDay, originOf, toGantt } from './adapter'
import { addDependency, moveTask, resizeTask } from './schedule'

function item(over: Partial<PlanTask> & Pick<PlanTask, 'id' | 'kind' | 'start_date'>): PlanTask {
  return {
    parent_id: null,
    name: over.id,
    end_date: over.start_date,
    progress: 0,
    done: false,
    milestone_kind: null,
    due_date: null,
    vendor: false,
    company_id: null,
    sort_order: 0,
    protected: false,
    ...over,
  }
}

// Le 6 janvier 2027 est un mercredi : l'origine est le lundi 4
const plan: Plan = {
  project_id: 'p',
  project_name: 'Projet',
  has_plan: true,
  start_date: '2027-01-06',
  end_date: '2027-01-20',
  progress: 0,
  access: FULL_ACCESS,
  board_columns: [],
  sprints: [],
  teams: [],
  companies: [],
  tasks: [
    item({ id: 'ph', kind: 'phase', start_date: '2027-01-06', end_date: '2027-01-15' }),
    item({ id: 'a', kind: 'task', parent_id: 'ph', start_date: '2027-01-06', end_date: '2027-01-10', progress: 40 }),
    item({ id: 'b', kind: 'task', parent_id: 'ph', start_date: '2027-01-11', end_date: '2027-01-15' }),
    item({
      id: 'm',
      kind: 'milestone',
      start_date: '2027-01-20',
      milestone_kind: 'contractual',
      due_date: '2027-01-18',
      protected: true,
    }),
  ],
  dependencies: [{ id: 'd1', predecessor_id: 'a', successor_id: 'b', lag_days: 0, link_type: 'FS' }],
}

describe('dates', () => {
  it('cale l’origine sur le lundi', () => {
    const origin = originOf(plan)
    expect(dateOf(origin, 0)).toBe('2027-01-04')
    expect(dayOf(origin, '2027-01-06')).toBe(2)
  })
})

describe('toGantt', () => {
  it('convertit dates, durées, liens et jalons protégés', () => {
    const tasks = toGantt(plan, originOf(plan))
    const a = tasks.find((t) => t.id === 'a')!
    const b = tasks.find((t) => t.id === 'b')!
    const m = tasks.find((t) => t.id === 'm')!
    expect([a.start, a.duration, a.phaseId, a.progress]).toEqual([2, 5, 'ph', 40]) // 6 au 10 inclus
    expect(b.deps).toEqual(['a'])
    expect([m.milestone, m.duration, m.protected, m.due, m.start]).toEqual([true, 0, true, 14, 16])
    expect(tasks.find((t) => t.id === 'ph')!.isPhase).toBe(true)
    expect(a.refStart).toBeUndefined()
  })

  it('porte la référence figée au lancement (N17)', () => {
    const launched: Plan = {
      ...plan,
      tasks: plan.tasks.map((t) =>
        t.id === 'a' ? { ...t, ref_start: '2027-01-04', ref_end: '2027-01-08' } : t.id === 'm' ? { ...t, ref_start: '2027-01-18', ref_end: '2027-01-18' } : t,
      ),
    }
    const tasks = toGantt(launched, originOf(launched))
    const a = tasks.find((t) => t.id === 'a')!
    const m = tasks.find((t) => t.id === 'm')!
    expect([a.refStart, a.refEnd]).toEqual([0, 5])
    expect([m.refStart, m.refEnd]).toEqual([14, 14])
  })
})

describe('diffPlans', () => {
  const origin = originOf(plan)
  const before = toGantt(plan, origin)
  const ids = dependencyIndex(plan)

  it('ne renvoie rien si rien n’a changé', () => {
    expect(isEmpty(diffPlans(origin, before, before, ids))).toBe(true)
  })

  it('envoie les dates des tâches déplacées, cascade comprise', () => {
    const after = moveTask(before, 'a', 4) // deux jours plus tard : b suit
    const changes = diffPlans(origin, before, after, ids, 'Déplacement')
    expect(changes.label).toBe('Déplacement')
    expect(changes.updates).toEqual([
      { id: 'a', start_date: '2027-01-08', end_date: '2027-01-12' },
      { id: 'b', start_date: '2027-01-13', end_date: '2027-01-17' },
    ])
  })

  it('envoie la nouvelle fin d’une tâche étirée', () => {
    const after = resizeTask(before, 'b', 3)
    expect(diffPlans(origin, before, after, ids).updates).toEqual([{ id: 'b', end_date: '2027-01-13' }])
  })

  it('envoie un jalon déplacé sans date de fin', () => {
    const after = moveTask(before, 'm', 20)
    expect(diffPlans(origin, before, after, ids).updates).toEqual([{ id: 'm', start_date: '2027-01-24' }])
  })

  it('envoie les liens ajoutés et retirés', () => {
    const linked = addDependency(before, 'b', 'm')
    expect(diffPlans(origin, before, linked, ids).add_dependencies).toEqual([{ predecessor_id: 'b', successor_id: 'm' }])
    const unlinked = before.map((t) => (t.id === 'b' ? { ...t, deps: [] } : t))
    expect(diffPlans(origin, before, unlinked, ids).remove_dependencies).toEqual(['d1'])
  })

  it('envoie renommage et avancement', () => {
    const after = before.map((t) => (t.id === 'a' ? { ...t, name: 'Audit', progress: 80 } : t))
    expect(diffPlans(origin, before, after, ids).updates).toEqual([{ id: 'a', name: 'Audit', progress: 80 }])
  })
})

describe('tâche ajoutée à une phase (audit 0.1.18, chef de projet A1)', () => {
  const phase = { start: 10, duration: 100 }
  it('commence aujourd’hui dans une phase en cours, au début sinon', () => {
    expect(newTaskDay(phase, 95)).toBe(95)
    expect(newTaskDay(phase, 5)).toBe(10)
    expect(newTaskDay(phase, 200)).toBe(10)
    expect(newTaskDay(phase, 108)).toBe(105) // la tâche de 5 jours finit avec la phase
  })
})
