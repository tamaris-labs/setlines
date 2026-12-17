import { describe, expect, it } from 'vitest'

import type { Task } from '../gantt/schedule'
import { nextMilestone, phaseTasks, planOutline } from './planList'

const t = (over: Partial<Task> & Pick<Task, 'id'>): Task => ({ name: over.id, start: 0, duration: 1, deps: [], ...over })

describe('planning en lecture au téléphone', () => {
  const tasks: Task[] = [
    t({ id: 'Recette', milestone: true, start: 40, duration: 0, protected: true, due: 45 }),
    t({ id: 'Cadrage', isPhase: true, start: 0, duration: 10, progress: 100 }),
    t({ id: 'tâche', phaseId: 'Cadrage', start: 0, duration: 5 }),
    t({ id: 'Déploiement', isPhase: true, start: 12, duration: 30, progress: 40 }),
    t({ id: 'Lancement', milestone: true, start: 0, duration: 0, progress: 100 }),
    t({ id: 'Bascule', milestone: true, start: 20, duration: 0 }),
  ]

  it('garde les phases et les jalons, dans l’ordre du temps, sans les tâches', () => {
    expect(planOutline(tasks, 25).map((r) => r.id)).toEqual(['Cadrage', 'Lancement', 'Déploiement', 'Bascule', 'Recette'])
  })

  it('donne l’état de chacun au jour dit', () => {
    const state = Object.fromEntries(planOutline(tasks, 25).map((r) => [r.id, r.state]))
    expect(state).toEqual({ Cadrage: 'done', Lancement: 'done', Déploiement: 'current', Bascule: 'late', Recette: 'future' })
  })

  it('calcule la marge d’un jalon protégé, pas des autres', () => {
    const rows = planOutline(tasks, 25)
    expect(rows.find((r) => r.id === 'Recette')?.margin).toBe(5)
    expect(rows.find((r) => r.id === 'Bascule')?.margin).toBeNull()
    expect(planOutline([t({ id: 'Tard', milestone: true, start: 50, duration: 0, protected: true, due: 45 })], 0)[0].margin).toBe(-5)
  })

  it('un jalon marqué atteint dans le planning est terminé, sans avancement', () => {
    const rows = planOutline([t({ id: 'Lancement', milestone: true, start: 0, duration: 0 })], 25, new Set(['Lancement']))
    expect(rows[0].state).toBe('done')
    expect(nextMilestone(rows)).toBeUndefined()
  })

  it('le prochain jalon est le premier non atteint, même en retard', () => {
    expect(nextMilestone(planOutline(tasks, 25))?.id).toBe('Bascule')
    expect(nextMilestone(planOutline(tasks.filter((x) => x.id !== 'Bascule'), 25))?.id).toBe('Recette')
  })
})

describe('tâches d’une phase au téléphone (G1)', () => {
  const tasks: Task[] = [
    t({ id: 'Déploiement', isPhase: true, start: 12, duration: 30 }),
    t({ id: 'Généralisation', phaseId: 'Déploiement', start: 20, duration: 10, progress: 60 }),
    t({ id: 'Pilote', phaseId: 'Déploiement', start: 12, duration: 5, progress: 100 }),
    t({ id: 'Recette', phaseId: 'Déploiement', milestone: true, start: 40, duration: 0 }),
    t({ id: 'Ailleurs', phaseId: 'Cadrage', start: 0, duration: 3 }),
  ]
  it('liste les tâches de la phase, sans les jalons ni les autres phases, dans l’ordre du temps', () => {
    expect(phaseTasks(tasks, 'Déploiement', 25).map((r) => r.id)).toEqual(['Pilote', 'Généralisation'])
  })
  it('donne leur état et leur avancement', () => {
    const rows = phaseTasks(tasks, 'Déploiement', 25)
    expect(rows.map((r) => [r.state, r.progress])).toEqual([['done', 100], ['current', 60]])
  })
  it('garde le code des phases, jalons et tâches (règle des codes courts, 1.2.1)', () => {
    const coded = tasks.map((x) => ({ ...x, code: `T-${x.id.length}` }))
    expect(phaseTasks(coded, 'Déploiement', 25).map((r) => r.code)).toEqual(['T-6', 'T-14'])
    expect(planOutline(coded, 25).map((r) => r.code)).toEqual(['T-11', 'T-7'])
  })
})
