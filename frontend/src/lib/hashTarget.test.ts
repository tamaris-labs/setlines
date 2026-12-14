import { describe, expect, it } from 'vitest'
import { innerTabFor, targetsOf } from './hashTarget'

describe('cible désignée par l’adresse (lot SJ)', () => {
  it('lit message, action, décision et arbitrage', () => {
    const id = '0b6f1c1e-1c2d-4e5f-8a9b-0c1d2e3f4a5b'
    expect(targetsOf(`#/projets/p?onglet=echanges&message=${id}`)).toEqual([`message-${id}`])
    expect(targetsOf(`#/projets/p?onglet=instances&action=${id}`)).toEqual([`action-${id}`])
    expect(targetsOf(`#/projets/p?onglet=gouvernance&decision=${id}`)).toEqual([`decision-${id}`])
    expect(targetsOf(`#/projets/p?onglet=arbitrages&arbitrage=${id}`)).toEqual([`arbitrage-${id}`])
  })
  it('ignore une adresse sans cible ou une valeur suspecte', () => {
    expect(targetsOf('#/projets/p?onglet=instances')).toEqual([])
    expect(targetsOf('#/projets/p?message="]<x>')).toEqual([])
  })

  it('ouvre l’onglet intérieur qui contient l’élément (rc.21.1)', () => {
    const id = '0b6f1c1e-1c2d-4e5f-8a9b-0c1d2e3f4a5b'
    const tabs = { action: 'actions', decision: 'decisions' } as const
    expect(innerTabFor(`#/projets/p?onglet=gouvernance&action=${id}`, tabs, 'meetings')).toBe('actions')
    expect(innerTabFor(`#/projets/p?onglet=gouvernance&decision=${id}`, tabs, 'meetings')).toBe('decisions')
    expect(innerTabFor('#/projets/p?onglet=gouvernance', tabs, 'meetings')).toBe('meetings')
    expect(targetsOf(`#/projets/p/agile?sprint=${id}`)).toEqual([`sprint-${id}`])
  })
})
