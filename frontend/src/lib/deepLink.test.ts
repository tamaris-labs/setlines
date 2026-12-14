import { beforeEach, describe, expect, it, vi } from 'vitest'

import { bareArrival, rememberRequested, takeRequested, worthKeeping } from './deepLink'

describe('lien profond après connexion (D16)', () => {
  beforeEach(() => {
    const stored = new Map<string, string>()
    vi.stubGlobal('localStorage', {
      getItem: (k: string) => stored.get(k) ?? null,
      setItem: (k: string, v: string) => void stored.set(k, v),
      removeItem: (k: string) => void stored.delete(k),
    })
  })

  it('retient un écran, pas l’accueil ni la connexion', () => {
    expect(worthKeeping('#/projets/abc/sprints?story=1')).toBe(true)
    expect(worthKeeping('#/')).toBe(false)
    expect(worthKeeping('#/?accueil')).toBe(false)
    expect(worthKeeping('#/connexion?lien=expire')).toBe(false)
    expect(worthKeeping('')).toBe(false)
  })

  it('rend l’adresse demandée une seule fois', () => {
    rememberRequested('#/projets/abc/sprints?story=1', 1000)
    expect(takeRequested(2000)).toBe('#/projets/abc/sprints?story=1')
    expect(takeRequested(3000)).toBeNull()
  })

  it('oublie une adresse de plus d’une heure', () => {
    rememberRequested('#/projets/abc', 0)
    expect(takeRequested(61 * 60 * 1000)).toBeNull()
  })

  it('ne retient pas la page de connexion par-dessus l’adresse demandée', () => {
    rememberRequested('#/projets/abc', 0)
    rememberRequested('#/connexion?code=1', 10)
    expect(takeRequested(20)).toBe('#/projets/abc')
  })
})

describe('arrivée par l’adresse nue (P10)', () => {
  it('mène à l’accueil du profil, sauf un lien filtré ou un écran demandé', () => {
    for (const h of ['', '#', '#/', '#/?']) expect(bareArrival(h)).toBe(true)
    for (const h of ['#/?meteo=rough', '#/?vue=priorisation', '#/projets/abc', '#/tableau']) expect(bareArrival(h)).toBe(false)
  })
})
