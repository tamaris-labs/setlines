import { describe, expect, it } from 'vitest'

import type { ArbitrationItem, WeekOut, WorkItem } from '../api'
import { CARD_ITEMS, weekCards } from './mobileWeek'

const week = {
  projects: [
    { id: 'p1', code: 'P-1', name: 'Portail', weather: 'rough', before: 'swell', change: 'worse' },
    { id: 'p2', name: 'Réseau', weather: 'calm', before: 'swell', change: 'better' },
    { id: 'p3', name: 'Stable', weather: 'calm', before: null, change: 'same' },
  ],
  decisions_taken: 0,
} as unknown as WeekOut

const decision = (id: string, late = false) => ({ id, question: `Question ${id}`, project: 'Portail', late }) as unknown as ArbitrationItem
const task = (id: string, late = false) => ({ id, code: `T-${id}`, title: `Tâche ${id}`, project: 'Portail', late }) as unknown as WorkItem

describe('Ma semaine au téléphone', () => {
  it('compose trois cartes : changé, à décider, à faire', () => {
    const cards = weekCards({ week, arbitrations: [decision('a')], todo: [task('t')] })
    expect(cards.map((c) => c.key)).toEqual(['changed', 'decide', 'do'])
  })

  it('ce qui a changé ne garde que les projets qui ont bougé, les dégradations d’abord', () => {
    const [changed] = weekCards({ week, arbitrations: [], todo: [] })
    expect(changed.count).toBe(2)
    expect(changed.items.map((i) => i.key)).toEqual(['p1', 'p2'])
    expect(changed.items[0].code).toBe('P-1')
    expect(changed.tone).toBe('rough')
  })

  it('la couleur suit la mer du projet, pas le sens du changement (revue des parcours 0.9.2)', () => {
    const better = { projects: [{ id: 'p', name: 'Pistes', weather: 'swell', before: 'rough', change: 'better' }], decisions_taken: 0 } as unknown as WeekOut
    const [changed] = weekCards({ week: better, arbitrations: [], todo: [] })
    expect(changed.items[0].tone).toBe('swell')
    expect(changed.tone).toBe('swell')
    const [all] = weekCards({ week, arbitrations: [], todo: [] })
    expect(all.items.map((i) => i.tone)).toEqual(['rough', 'calm'])
  })

  it('une carte vide le dit, sans chiffre inventé', () => {
    const [, decide, todo] = weekCards({ week: null, arbitrations: [], todo: [] })
    expect(decide.count).toBe(0)
    expect(decide.items).toEqual([])
    expect(todo.count).toBe(0)
  })

  it('montre trois lignes au plus par carte, le retard en tête', () => {
    const many = Array.from({ length: 6 }, (_, i) => task(`t${i}`, i === 5))
    const [, , todo] = weekCards({ week, arbitrations: [], todo: many })
    expect(todo.count).toBe(6)
    expect(todo.items).toHaveLength(CARD_ITEMS)
    expect(todo.items[0].key).toBe('t5')
    expect(todo.items[0].code).toBe('T-t5')
    expect(todo.tone).toBe('rough')
  })

  it('une décision en retard rougit la carte', () => {
    const [, decide] = weekCards({ week, arbitrations: [decision('a'), decision('b', true)], todo: [] })
    expect(decide.tone).toBe('rough')
  })
})
