import { describe, expect, it } from 'vitest'

import { crewPeople } from './crew'

describe('personnes affectables des Lots (audit 0.1.18, responsable d’équipe A2)', () => {
  it('nomme chaque personne une fois, membres du projet et équipes dirigées', () => {
    const aurelie = { id: 'a', name: 'Aurélie Martin' }
    const thomas = { id: 't', name: 'Thomas Roux' }
    const members = [{ user: aurelie }, { user: aurelie }, { user: null }]
    expect(crewPeople(members, { infra: [aurelie, thomas] }).map((p) => p.name)).toEqual(['Aurélie Martin', 'Thomas Roux'])
  })

  it('ne propose pas un simple lecteur du projet (rejeu du 18/11)', () => {
    const helene = { id: 'h', name: 'Hélène Vidal' }
    const thomas = { id: 't', name: 'Thomas Roux' }
    const members = [{ user: helene, role: 'reader' }, { user: thomas, role: 'contributor' }]
    expect(crewPeople(members).map((p) => p.name)).toEqual(['Thomas Roux'])
  })
})
