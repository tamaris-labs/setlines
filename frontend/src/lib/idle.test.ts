import { describe, expect, it, vi } from 'vitest'

import { countsAsActivity, idleDeadline, minutesLeftToWarn, SERVER_LAG_MS, shareActivity, sharedActivity, WARN_BEFORE_MS } from './idle'

const H = 3_600_000
const M = 60_000

describe('fin de session annoncée (RGAA 13.1)', () => {
  it('compte la fin depuis la dernière requête, moins le décalage du serveur', () => {
    expect(idleDeadline(0, 12)).toBe(12 * H - SERVER_LAG_MS)
  })
  it('n’avertit pas trop tôt', () => {
    expect(minutesLeftToWarn(0, 12 * H - SERVER_LAG_MS - WARN_BEFORE_MS - M, 12)).toBeNull()
  })
  it('avertit dix minutes avant, puis compte les minutes', () => {
    expect(minutesLeftToWarn(0, 12 * H - SERVER_LAG_MS - WARN_BEFORE_MS, 12)).toBe(10)
    expect(minutesLeftToWarn(0, 12 * H - SERVER_LAG_MS - 90_000, 12)).toBe(2)
    expect(minutesLeftToWarn(0, 12 * H, 12)).toBe(0)
  })
  it('sans limite d’inactivité, rien à annoncer', () => {
    expect(minutesLeftToWarn(0, 100 * H, 0)).toBeNull()
    expect(minutesLeftToWarn(0, 100 * H, undefined)).toBeNull()
  })
})

describe('ce qui repousse la fin de session', () => {
  it('compte les appels authentifiés, dont « Rester connecté »', () => {
    expect(countsAsActivity('/projects')).toBe(true)
    expect(countsAsActivity('/auth/me')).toBe(true)
  })
  it('ne compte pas les appels sans session (bandeau de maintenance toutes les cinq minutes)', () => {
    expect(countsAsActivity('/maintenance')).toBe(false)
    expect(countsAsActivity('/public/site')).toBe(false)
    expect(countsAsActivity('/auth/personas')).toBe(false)
    expect(countsAsActivity('/auth/login')).toBe(false)
  })
})

describe('activité partagée entre onglets', () => {
  it('un autre onglet plus récent tient la session ouverte', () => {
    const store = new Map<string, string>()
    vi.stubGlobal('localStorage', { getItem: (k: string) => store.get(k) ?? null, setItem: (k: string, v: string) => void store.set(k, v) })
    expect(sharedActivity(100)).toBe(100)
    shareActivity(500)
    expect(sharedActivity(100)).toBe(500)
    expect(sharedActivity(900)).toBe(900)
    vi.unstubAllGlobals()
  })
  it('sans stockage, l’onglet compte seul', () => {
    vi.stubGlobal('localStorage', { getItem: () => { throw new Error('refusé') }, setItem: () => { throw new Error('refusé') } })
    expect(() => shareActivity(1)).not.toThrow()
    expect(sharedActivity(7)).toBe(7)
    vi.unstubAllGlobals()
  })
})
