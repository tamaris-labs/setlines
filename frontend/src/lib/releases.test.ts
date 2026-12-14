import { describe, expect, it } from 'vitest'

import { forecast, forecastAll } from './releases'

const sprints = [
  { start_date: '2026-10-19', end_date: '2026-11-01', kind: 'sprint', status: 'active' },
  { start_date: '2026-10-05', end_date: '2026-10-18', kind: 'sprint', status: 'closed' },
]

describe('prévision des livraisons', () => {
  it('compte les points restants des épics visés et place la fin au rythme de la vélocité', () => {
    const stories = [
      { epic_id: 'a', points: 8, status: 'done' as const },
      { epic_id: 'a', points: 10, status: 'todo' as const },
      { epic_id: 'b', points: 15, status: 'doing' as const },
      { epic_id: 'c', points: 99, status: 'todo' as const },
    ]
    const f = forecast('2026-11-15', ['a', 'b'], stories, sprints, 10, '2026-10-25')
    expect(f).toMatchObject({ epics: 2, epicsDone: 0, remaining: 25 })
    // 25 points à 10 par sprint : 3 sprints, le premier est le sprint en cours
    expect(f.reach).toBe('2026-11-29')
    expect(f.lateWeeks).toBe(2)
  })
  it('place chaque livraison après le reste des précédentes', () => {
    const stories = [
      { epic_id: 'a', points: 44, status: 'todo' as const },
      { epic_id: 'b', points: 34, status: 'todo' as const },
    ]
    const all = forecastAll(
      [
        { id: 'r2', date: '2027-03-01', epicIds: ['b'] },
        { id: 'r1', date: '2026-12-15', epicIds: ['a'] },
      ],
      stories, sprints, 20, '2026-10-25',
    )
    // 44 points : 3 sprints ; puis 44 + 34 = 78 : 4 sprints, la seconde n'est plus le même jour
    expect(all.get('r1')?.reach).toBe('2026-11-29')
    expect(all.get('r2')?.reach).toBe('2026-12-13')
  })
  it('sans vélocité, pas de date ; tout fini, atteint', () => {
    expect(forecast('2026-11-15', ['a'], [{ epic_id: 'a', points: 3, status: 'todo' }], sprints, null, '2026-10-25').reach).toBeNull()
    expect(forecast('2026-11-15', ['a'], [{ epic_id: 'a', points: 3, status: 'done' }], sprints, 5, '2026-10-25')).toMatchObject({ epicsDone: 1, remaining: 0 })
  })
})
