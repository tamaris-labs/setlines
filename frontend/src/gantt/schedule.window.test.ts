import { afterEach, describe, expect, it } from 'vitest'

import { moveTask, moveTasks, movePhase, propagate, resizeTask, successorsOf, type LinkType, type Task } from './schedule'
import { setWorkCalendar, type WorkCalendar } from './workCalendar'

/**
 * Saisie par fenêtre (0.4.1, plan § 4, lot 2) : déplacer, allonger ou décaler une phase ne
 * recalcule que ce qui bouge et ses successeurs. Sur des plannings tirés au hasard et déjà
 * recalés, le résultat est le même que le recalcul complet de l'ancien calcul.
 */

function random(seed: number) {
  let s = seed
  return () => {
    s = (s * 1103515245 + 12345) % 2147483648
    return s / 2147483648
  }
}

/** Un planning de `n` tâches en chaînes, avec des liens croisés des quatre types. */
function plan(seed: number, n = 300): Task[] {
  const rnd = random(seed)
  const tasks: Task[] = []
  const phases = Math.max(2, Math.round(n / 50))
  for (let p = 0; p < phases; p++) tasks.push({ id: `p${p}`, name: `Phase ${p}`, isPhase: true, start: 0, duration: 1, deps: [] })
  for (let i = 0; i < n; i++) {
    const deps: string[] = []
    const links: Task['links'] = {}
    if (i > 0 && rnd() < 0.8) deps.push(`t${i - 1}`)
    if (i > 10 && rnd() < 0.2) {
      const other = `t${Math.floor(rnd() * (i - 5))}`
      if (!deps.includes(other)) {
        deps.push(other)
        const types: LinkType[] = ['FS', 'SS', 'FF', 'SF']
        links[other] = { type: types[Math.floor(rnd() * 4)], lag: Math.floor(rnd() * 5) - 2 }
      }
    }
    const milestone = rnd() < 0.08
    tasks.push({
      id: `t${i}`,
      name: `Tâche ${i}`,
      phaseId: `p${i % phases}`,
      start: Math.floor(rnd() * 200),
      duration: milestone ? 0 : 1 + Math.floor(rnd() * 8),
      milestone,
      deps,
      ...(Object.keys(links).length ? { links } : {}),
      progress: Math.floor(rnd() * 100),
    })
  }
  return propagate(tasks) // planning enregistré : il respecte déjà ses liens
}

const weekdays: WorkCalendar = { isWorking: (d: number) => ((d % 7) + 7) % 7 < 5 } as WorkCalendar

afterEach(() => setWorkCalendar(null))

describe('saisie par fenêtre', () => {
  it('les successeurs se lisent de proche en proche', () => {
    const tasks: Task[] = [
      { id: 'a', name: 'a', start: 0, duration: 1, deps: [] },
      { id: 'b', name: 'b', start: 1, duration: 1, deps: ['a'] },
      { id: 'c', name: 'c', start: 2, duration: 1, deps: ['b'] },
      { id: 'd', name: 'd', start: 0, duration: 1, deps: [] },
    ]
    expect([...successorsOf(tasks, new Set(['a']))].sort()).toEqual(['a', 'b', 'c'])
    expect([...successorsOf(tasks, new Set(['d']))]).toEqual(['d'])
  })

  for (const [label, calendar] of [
    ['jours calendaires', null],
    ['jours ouvrés', weekdays],
  ] as const) {
    it(`même résultat que le recalcul complet (${label})`, () => {
      setWorkCalendar(calendar)
      for (let seed = 1; seed <= 12; seed++) {
        const tasks = plan(seed)
        const rnd = random(seed * 7)
        const pick = () => tasks.filter((t) => !t.isPhase)[Math.floor(rnd() * 300)]
        const t = pick()
        const start = t.start + Math.floor(rnd() * 30) - 10
        const full = (raw: Task[]) => propagate(raw, calendar)
        expect(moveTask(tasks, t.id, start)).toEqual(
          full(tasks.map((x) => (x.id === t.id ? { ...x, start: Math.max(0, start) } : x))),
        )
        const r = pick()
        if (!r.milestone) {
          expect(resizeTask(tasks, r.id, r.duration + 4)).toEqual(
            full(tasks.map((x) => (x.id === r.id ? { ...x, duration: r.duration + 4 } : x))),
          )
        }
        const ids = new Set([pick().id, pick().id])
        expect(moveTasks(tasks, ids, 6)).toEqual(full(tasks.map((x) => (ids.has(x.id) ? { ...x, start: x.start + 6 } : x))))
        expect(movePhase(tasks, 'p1', 3)).toEqual(full(tasks.map((x) => (x.phaseId === 'p1' ? { ...x, start: x.start + 3 } : x))))
      }
    })
  }

  it('1 000 tâches liées : un déplacement en quelques millisecondes', () => {
    const tasks = plan(99, 1000)
    const begin = performance.now()
    for (let i = 0; i < 20; i++) moveTask(tasks, `t${i * 50}`, tasks[i * 50 + 20].start + 3)
    expect((performance.now() - begin) / 20).toBeLessThan(50)
  })
})
