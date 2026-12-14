import { describe, expect, it } from 'vitest'

import {
  addDependency,
  brokenMilestones,
  criticalPath,
  CycleError,
  end,
  history,
  movePhase,
  moveTask,
  propagate,
  referenceGap,
  resizeTask,
  setPredecessors,
  type Task,
} from './schedule'

describe('tableur et référence (N17)', () => {
  const base: Task[] = [
    { id: 'a', name: 'A', start: 0, duration: 5, deps: [] },
    { id: 'b', name: 'B', start: 0, duration: 3, deps: [] },
    { id: 'c', name: 'C', start: 10, duration: 2, deps: ['a'] },
  ]

  it('remplace les prédécesseurs et repousse la suite', () => {
    const next = setPredecessors(base, 'b', ['a'])
    expect(next.find((t) => t.id === 'b')).toMatchObject({ deps: ['a'], start: 5 })
    expect(setPredecessors(next, 'b', []).find((t) => t.id === 'b')!.deps).toEqual([])
  })

  it('refuse une boucle', () => {
    expect(() => setPredecessors(base, 'a', ['c'])).toThrow(CycleError)
  })

  it('mesure l’écart de fin à la référence', () => {
    expect(referenceGap({ id: 't', name: 'T', start: 7, duration: 3, deps: [], refStart: 0, refEnd: 3 })).toBe(7)
    expect(referenceGap({ id: 'm', name: 'M', start: 4, duration: 0, deps: [], milestone: true, refStart: 6, refEnd: 6 })).toBe(-2)
    expect(referenceGap({ id: 'x', name: 'X', start: 0, duration: 1, deps: [] })).toBeUndefined()
  })
})

const plan: Task[] = [
  { id: 'p', name: 'Phase', isPhase: true, start: 0, duration: 0, deps: [] },
  { id: 'a', name: 'A', phaseId: 'p', start: 0, duration: 5, deps: [], progress: 100 },
  { id: 'b', name: 'B', phaseId: 'p', start: 5, duration: 3, deps: ['a'], progress: 0 },
  { id: 'c', name: 'C', phaseId: 'p', start: 0, duration: 2, deps: [], progress: 50 },
  { id: 'm', name: 'Jalon', start: 8, duration: 0, deps: ['b'], milestone: true },
]
const get = (tasks: Task[], id: string) => tasks.find((t) => t.id === id)!

describe('propagate', () => {
  it('calcule la phase à partir de ses tâches', () => {
    const p = get(propagate(plan), 'p')
    expect([p.start, p.duration]).toEqual([0, 8])
    expect(p.progress).toBe(60) // (100×5 + 0×3 + 50×2) / 10
  })
})

describe('moveTask', () => {
  it('repousse les successeurs quand une tâche est retardée', () => {
    const next = moveTask(plan, 'a', 2)
    expect(get(next, 'a').start).toBe(2)
    expect(get(next, 'b').start).toBe(7)
    expect(get(next, 'm').start).toBe(10)
    expect(end(get(next, 'p'))).toBe(10)
  })

  it('ne tire pas les successeurs quand une tâche est avancée', () => {
    const later = moveTask(plan, 'b', 9)
    expect(get(moveTask(later, 'a', 0), 'b').start).toBe(9)
  })

  it('refuse de placer une tâche avant ses prédécesseurs', () => {
    expect(get(moveTask(plan, 'b', 1), 'b').start).toBe(5)
  })

  it('ne descend pas sous le jour 0 et ne déplace pas une phase directement', () => {
    expect(get(moveTask(plan, 'c', -4), 'c').start).toBe(0)
    expect(get(moveTask(plan, 'p', 10), 'p').start).toBe(0)
  })
})

describe('resizeTask', () => {
  it('allonge une tâche et pousse la suite', () => {
    const next = resizeTask(plan, 'a', 7)
    expect(get(next, 'b').start).toBe(7)
  })

  it('garde une durée minimale d’un jour et ne redimensionne pas un jalon', () => {
    expect(get(resizeTask(plan, 'a', 0), 'a').duration).toBe(1)
    expect(get(resizeTask(plan, 'm', 4), 'm').duration).toBe(0)
  })
})

describe('movePhase', () => {
  it('fait glisser toutes les tâches de la phase', () => {
    const next = movePhase(propagate(plan), 'p', 3)
    expect(['a', 'b', 'c'].map((id) => get(next, id).start)).toEqual([3, 8, 3])
    expect(get(next, 'm').start).toBe(11)
  })
})

describe('addDependency', () => {
  it('crée le lien et recale le successeur', () => {
    const next = addDependency(plan, 'c', 'a')
    expect(get(next, 'a').start).toBe(2)
    expect(get(next, 'b').start).toBe(7)
  })

  it('refuse un lien qui crée une boucle', () => {
    expect(() => addDependency(plan, 'b', 'a')).toThrow(CycleError)
  })
})

describe('criticalPath', () => {
  it('repère la chaîne sans marge', () => {
    expect([...criticalPath(plan)].sort()).toEqual(['a', 'b', 'm'])
  })
})

describe('history', () => {
  it('annule et rétablit', () => {
    let h = history.init(1)
    h = history.push(h, 2)
    h = history.push(h, 3)
    h = history.undo(h)
    expect(h.present).toBe(2)
    h = history.redo(h)
    expect(h.present).toBe(3)
    h = history.undo(history.undo(h))
    expect(history.undo(h).present).toBe(1)
  })
})

describe('brokenMilestones', () => {
  it('signale un jalon protégé repoussé au-delà de sa date due', () => {
    const guarded = plan.map((t) => (t.id === 'm' ? { ...t, protected: true, due: 8 } : t))
    expect(brokenMilestones(propagate(guarded))).toEqual([])
    expect(brokenMilestones(moveTask(guarded, 'a', 1)).map((t) => t.id)).toEqual(['m'])
  })
})
