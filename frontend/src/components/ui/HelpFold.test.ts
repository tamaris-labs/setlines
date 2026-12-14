import { describe, expect, it } from 'vitest'

import { firstVisit, helpSeenKey } from './HelpFold'

const memory = () => {
  const m = new Map<string, string>()
  return { getItem: (k: string) => m.get(k) ?? null, setItem: (k: string, v: string) => void m.set(k, v), m }
}

describe('aide repliée (audit DES-03)', () => {
  it('s’ouvre à la première visite d’un écran, puis reste repliée', () => {
    const s = memory()
    expect(firstVisit('arbitrage', s)).toBe(true)
    expect(s.m.get(helpSeenKey('arbitrage'))).toBe('1')
    expect(firstVisit('arbitrage', s)).toBe(false)
    expect(firstVisit('lots', s)).toBe(true)
  })

  it('reste repliée sans stockage ou quand il refuse', () => {
    expect(firstVisit('arbitrage', null)).toBe(false)
    const refuse = { getItem: () => { throw new Error('bloqué') }, setItem: () => {} }
    expect(firstVisit('arbitrage', refuse)).toBe(false)
  })
})
