import { describe, expect, it } from 'vitest'

import { landingAfterLogin, needsOrganisationChoice } from './organisationChoice'

const orgs = (n: number) => ({
  organisations: Array.from({ length: n }, (_, i) => ({ id: `o${i}`, name: `Org ${i}`, current: i === 0 })),
})

describe('choix de l’organisation à la connexion', () => {
  it('plusieurs organisations et « choix » dans l’adresse : l’écran de choix', () => {
    expect(needsOrganisationChoice(orgs(2), '#/?choix')).toBe(true)
  })

  it('une seule organisation : jamais d’écran de choix', () => {
    expect(needsOrganisationChoice(orgs(1), '#/?choix')).toBe(false)
    expect(needsOrganisationChoice({ organisations: undefined }, '#/?choix')).toBe(false)
  })

  it('sans « choix » dans l’adresse : l’application, même avec plusieurs organisations', () => {
    expect(needsOrganisationChoice(orgs(3), '#/?accueil')).toBe(false)
    expect(needsOrganisationChoice(orgs(3), '#/projets')).toBe(false)
  })

  it('arrivée après le second facteur', () => {
    expect(landingAfterLogin(orgs(2))).toBe('#/?choix')
    expect(landingAfterLogin(orgs(1))).toBe('#/?accueil')
  })
})
