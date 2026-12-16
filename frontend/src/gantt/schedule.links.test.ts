import { describe, expect, it } from 'vitest'

import { criticalPath, CycleError, moveTasks, propagate, setPredecessors, withProgress, type LinkType, type Task } from './schedule'
import { buildCalendar, shiftWorking } from './workCalendar'

/**
 * Quatre types de liens (0.4.0) : cas jumeaux de `backend/tests/test_schedule_links.py`. Jours
 * depuis le lundi 4 janvier 2027 ; A occupe les jours 0 à 4, B commence le jour 1 et dure trois jours.
 */
const ORIGIN = Date.parse('2027-01-04T00:00:00Z')
const CAL = buildCalendar(ORIGIN, [])

// [type, décalage, calendrier ouvré, premier jour de B, dernier jour de B]
const CASES: [LinkType, number, boolean, number, number][] = [
  ['FS', 0, false, 5, 7],
  ['FS', 2, false, 7, 9],
  ['FS', -2, false, 3, 5],
  ['SS', 0, false, 1, 3],
  ['SS', 2, false, 2, 4],
  ['FF', 0, false, 2, 4],
  ['FF', 3, false, 5, 7],
  ['SF', 0, false, 1, 3],
  ['SF', 6, false, 3, 5],
  ['FS', 0, true, 7, 9],
  ['FS', 2, true, 9, 11],
  ['FS', -1, true, 4, 8],
  ['SS', 2, true, 2, 4],
  ['FF', 0, true, 2, 4],
  ['FF', 1, true, 3, 7],
  ['SF', 5, true, 2, 4],
]

const pair = (type: LinkType, lag: number, bStart = 1): Task[] => [
  { id: 'a', name: 'A', start: 0, duration: 5, deps: [] },
  { id: 'b', name: 'B', start: bStart, duration: 3, deps: ['a'], links: { a: { type, lag } } },
]
const get = (tasks: Task[], id: string) => tasks.find((t) => t.id === id)!

describe('quatre types de liens (jumeaux du serveur)', () => {
  it.each(CASES)('%s %i (ouvré : %s) → B du jour %i au jour %i', (type, lag, worked, first, last) => {
    const next = propagate(pair(type, lag), worked ? CAL : null)
    const b = get(next, 'b')
    expect([b.start, b.start + b.duration - 1]).toEqual([first, last])
    expect(get(next, 'a')).toMatchObject({ start: 0, duration: 5 })
  })

  it('un jalon finit avec son prédécesseur', () => {
    const tasks: Task[] = [
      { id: 'a', name: 'A', start: 0, duration: 5, deps: [] },
      { id: 'm', name: 'Recette', start: 0, duration: 0, milestone: true, deps: ['a'], links: { a: { type: 'FF', lag: 0 } } },
    ]
    expect(get(propagate(tasks, CAL), 'm').start).toBe(5)
  })

  it('un lien ne tire jamais en arrière', () => {
    expect(get(propagate(pair('SS', -5, 10), CAL), 'b').start).toBe(10)
  })

  it('refuse une boucle, quels que soient les types', () => {
    const tasks: Task[] = [
      { id: 'a', name: 'A', start: 0, duration: 5, deps: ['b'], links: { b: { type: 'FF', lag: 0 } } },
      { id: 'b', name: 'B', start: 1, duration: 3, deps: ['a'], links: { a: { type: 'SS', lag: 0 } } },
    ]
    expect(() => propagate(tasks, null)).toThrow(CycleError)
  })

  it('franchit le week-end dans les deux sens', () => {
    expect(shiftWorking(CAL, 5, 0)).toBe(5)
    expect(shiftWorking(CAL, 5, 1)).toBe(8)
    expect(shiftWorking(CAL, 5, -1)).toBe(4)
  })

  it('un lien sans type reste fin-début', () => {
    const tasks: Task[] = [
      { id: 'a', name: 'A', start: 0, duration: 5, deps: [] },
      { id: 'b', name: 'B', start: 1, duration: 3, deps: ['a'] },
    ]
    expect(get(propagate(tasks, CAL), 'b').start).toBe(7)
  })
})

describe('saisie et chemin critique', () => {
  it('ne garde que les liens avancés', () => {
    const base = pair('FS', 0)
    expect(get(setPredecessors(base, 'b', ['a'], { a: { type: 'FS', lag: 0 } }), 'b').links).toBeUndefined()
    const dd = setPredecessors(base, 'b', ['a'], { a: { type: 'SS', lag: 2 } })
    expect(get(dd, 'b').links).toEqual({ a: { type: 'SS', lag: 2 } })
  })

  it('suit un lien fin-fin', () => {
    // B finit avec A : les deux sont critiques
    expect(criticalPath(propagate(pair('FF', 0), null))).toEqual(new Set(['a', 'b']))
  })
})

describe('déplacement groupé et dates réelles (0.4.0)', () => {
  const three: Task[] = [
    { id: 'a', name: 'A', start: 2, duration: 2, deps: [] },
    { id: 'b', name: 'B', start: 4, duration: 2, deps: [] },
    { id: 'c', name: 'C', start: 6, duration: 2, deps: ['b'] },
  ]

  it('déplace les tâches choisies ensemble et recale la suite', () => {
    const next = moveTasks(three, new Set(['a', 'b']), 3)
    expect([get(next, 'a').start, get(next, 'b').start, get(next, 'c').start]).toEqual([5, 7, 9])
    expect(moveTasks(three, new Set(['a']), -10).find((t) => t.id === 'a')!.start).toBe(0)
    expect(moveTasks(three, new Set(), 3)).toBe(three)
  })

  it('propose les dates réelles avec une référence, comme le serveur', () => {
    const t: Task = { id: 't', name: 'T', start: 0, duration: 5, deps: [], progress: 0, refStart: 0, refEnd: 5 }
    expect(withProgress(t, 30, 9)).toMatchObject({ progress: 30, actualStart: 9 })
    expect(withProgress({ ...t, progress: 30, actualStart: 9 }, 100, 9)).toMatchObject({ actualStart: 9, actualEnd: 9 })
    expect(withProgress(t, 100, 9)).toMatchObject({ actualStart: 0, actualEnd: 9 })
    const plain = withProgress({ ...t, refStart: undefined, refEnd: undefined }, 30, 9)
    expect(plain.actualStart).toBeUndefined()
  })
})

describe('intervention exceptionnelle (1.1.8, jumelle de backend/tests/test_interventions.py)', () => {
  it('garde son samedi quand une tâche ordinaire passe au lundi', () => {
    // A finit le vendredi (jour 4) ; samedi = jour 5, lundi = jour 7
    const tasks: Task[] = [
      { id: 'a', name: 'Préparation', start: 0, duration: 5, deps: [] },
      { id: 'x', name: 'Bascule', start: 1, duration: 1, deps: ['a'], exceptional: true },
      { id: 'r', name: 'Recette', start: 1, duration: 1, deps: ['a'] },
    ]
    const out = propagate(tasks, CAL)
    expect([get(out, 'x').start, get(out, 'x').duration]).toEqual([5, 1])
    expect(get(out, 'r').start).toBe(7)
  })
})
