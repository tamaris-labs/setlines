import { describe, expect, it } from 'vitest'

import { closedGroups, QUESTIONS } from './groups'

describe('groupes par question (rc.14)', () => {
  it('lit les groupes repliés sans jamais échouer', () => {
    expect([...closedGroups('["projet.history"]')]).toEqual(['projet.history'])
    expect(closedGroups('pas du json').size).toBe(0)
    expect(closedGroups(null).size).toBe(0)
    expect(closedGroups('[1, "a"]').has('a')).toBe(true)
  })

  it('pose les questions du cadrage', () => {
    expect(QUESTIONS.blocking).toBe('Ce qui coince')
    expect(QUESTIONS.status).toBe('Où en est-on')
    expect(QUESTIONS.people).toBe('Avec qui')
    expect(QUESTIONS.history).toBe('Historique')
  })
})
