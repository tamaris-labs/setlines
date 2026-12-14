import { describe, expect, it } from 'vitest'

import { DEFAULT_SORT, nextSort, sortProjects, weatherSeverity, type SortKey } from './portfolioSort'

type P = { rank: number | null; name: string; weather: 'calm' | 'swell' | 'rough' | null; budget: number | null }
const p = (rank: number, name: string, weather: P['weather'], budget: number | null): P => ({ rank, name, weather, budget })
const rows = [p(1, 'Migration', 'calm', 260), p(2, 'Postes', 'swell', 240), p(3, 'Cuisine', 'rough', null), p(4, 'Écoles', 'rough', 340)]
const value = (x: P, key: SortKey) => (key === 'rank' ? x.rank : key === 'name' ? x.name : key === 'weather' ? weatherSeverity(x.weather) : key === 'budget' ? x.budget : null)

describe('tri de la liste des projets (#311)', () => {
  it('garde le rang par défaut', () => {
    expect(sortProjects(rows, DEFAULT_SORT, value).map((x) => x.rank)).toEqual([1, 2, 3, 4])
  })

  it('met la grosse mer d’abord, puis le rang', () => {
    expect(sortProjects(rows, nextSort(DEFAULT_SORT, 'weather'), value).map((x) => x.name)).toEqual(['Cuisine', 'Écoles', 'Postes', 'Migration'])
  })

  it('range une valeur absente en fin de liste dans les deux sens', () => {
    const desc = sortProjects(rows, { key: 'budget', dir: 'desc' }, value).map((x) => x.name)
    const asc = sortProjects(rows, { key: 'budget', dir: 'asc' }, value).map((x) => x.name)
    expect(desc).toEqual(['Écoles', 'Migration', 'Postes', 'Cuisine'])
    expect(asc).toEqual(['Postes', 'Migration', 'Écoles', 'Cuisine'])
  })

  it('trie les noms à la française et inverse au second clic', () => {
    const byName = nextSort(DEFAULT_SORT, 'name')
    expect(sortProjects(rows, byName, value).map((x) => x.name)).toEqual(['Cuisine', 'Écoles', 'Migration', 'Postes'])
    expect(nextSort(byName, 'name').dir).toBe('desc')
  })
})
