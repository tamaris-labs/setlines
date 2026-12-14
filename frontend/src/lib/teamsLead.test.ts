import { describe, expect, it } from 'vitest'

import { loadPercent, teamsLead } from './teamsLead'

const team = (name: string, load: number | null, capacity: number | null, late = 0) => ({ name, load, capacity, late })

describe('teamsLead', () => {
  it('nomme l’équipe en surcharge et compte les retards', () => {
    const parts = teamsLead([team('Bâtiments', 80, 63, 3), team('Applications', 35, 35, 1), team('Vie scolaire', 6, 21)])
    expect(parts.map((p) => p.text).join(' ')).toBe('1 équipe au-dessus de sa capacité ce mois : Bâtiments (127 %). 4 tâches en retard.')
    expect(parts.every((p) => p.tone === 'rough')).toBe(true)
  })
  it('classe plusieurs surcharges de la plus forte à la moins forte', () => {
    const parts = teamsLead([team('A', 11, 10), team('B', 30, 10), team('C', 5, 10)])
    expect(parts[0].text).toBe('2 équipes au-dessus de leur capacité ce mois : B (300 %), A (110 %).')
  })
  it('rassure quand tout tient', () => {
    const parts = teamsLead([team('A', 10, 10), team('B', null, null)])
    expect(parts.map((p) => p.text).join(' ')).toBe('Aucune équipe au-dessus de sa capacité ce mois. Aucune tâche en retard.')
    expect(parts.some((p) => p.tone)).toBe(false)
  })
  it('ne dit rien sans équipe, ni pourcentage sans capacité', () => {
    expect(teamsLead([])).toEqual([])
    expect(loadPercent({ load: 5, capacity: 0 })).toBeNull()
  })
})
