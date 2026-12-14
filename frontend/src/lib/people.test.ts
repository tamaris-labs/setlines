import { describe, expect, it } from 'vitest'

import { keeps, peopleOf } from './people'

describe('qui fait quoi (D7)', () => {
  it('liste chaque personne une fois, par nom', () => {
    const rows = [
      { id: 'b', name: 'Thomas Roux' },
      { id: null, name: null },
      { id: 'a', name: 'Julie Bernard' },
      { id: 'b', name: 'Thomas Roux' },
    ]
    expect(peopleOf(rows)).toEqual([
      { id: 'a', name: 'Julie Bernard' },
      { id: 'b', name: 'Thomas Roux' },
    ])
  })

  it('garde tout sans filtre, sinon les cartes de la personne', () => {
    expect(keeps('', null)).toBe(true)
    expect(keeps('a', 'a')).toBe(true)
    expect(keeps('a', 'b')).toBe(false)
    expect(keeps('a', null)).toBe(false)
  })
})
