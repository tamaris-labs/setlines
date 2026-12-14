import { describe, expect, it } from 'vitest'

import { splitWork } from './workSplit'

describe('splitWork (D-23)', () => {
  it('sépare ce qu’on peut faire avancer de ce qu’on suit', () => {
    const items = [
      { id: 'a', can_update: true },
      { id: 'b', can_update: false },
      { id: 'c', can_update: true },
    ]
    const { todo, follow } = splitWork(items)
    expect(todo.map((i) => i.id)).toEqual(['a', 'c'])
    expect(follow.map((i) => i.id)).toEqual(['b'])
  })

  it('range à part les tâches en retard confiées à d’autres (N16)', () => {
    const items = [
      { id: 'mine', can_update: true, via: 'vous' },
      { id: 'late', can_update: true, via: 'votre projet' },
      { id: 'team', can_update: false, via: 'Infrastructure' },
    ]
    const { todo, chase, follow } = splitWork(items)
    expect(todo.map((i) => i.id)).toEqual(['mine'])
    expect(chase.map((i) => i.id)).toEqual(['late'])
    expect(follow.map((i) => i.id)).toEqual(['team'])
  })

  it('ne perd rien et garde l’ordre', () => {
    const items = [{ id: 'x', can_update: false }, { id: 'y', can_update: false }]
    const { todo, follow } = splitWork(items)
    expect(todo).toEqual([])
    expect(follow).toEqual(items)
  })
})
