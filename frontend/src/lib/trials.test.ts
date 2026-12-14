import { describe, expect, it } from 'vitest'

import type { PlatformTenant } from '../api'
import { daysLeft, extended, trialsByDeadline } from './trials'

const NOW = Date.parse('2026-11-02T12:00:00Z')
const org = (name: string, expires_at: string | null) => ({ name, expires_at }) as PlatformTenant

describe('trialsByDeadline', () => {
  it('garde les essais à durée limitée, le plus proche d’abord', () => {
    const list = [org('Sans fin', null), org('Tard', '2027-01-01T00:00:00Z'), org('Tôt', '2026-11-10T00:00:00Z')]
    expect(trialsByDeadline(list).map((t) => t.name)).toEqual(['Tôt', 'Tard'])
  })
})

describe('daysLeft', () => {
  it('compte le jour entamé et signale l’échéance passée', () => {
    expect(daysLeft('2026-11-03T00:00:00Z', NOW)).toBe(1)
    expect(daysLeft('2026-11-01T00:00:00Z', NOW)).toBeLessThanOrEqual(0)
  })
})

describe('extended', () => {
  it('prolonge depuis l’échéance, ou depuis aujourd’hui si elle est passée', () => {
    expect(extended('2026-11-10T00:00:00Z', 30, NOW)).toBe('2026-12-10T00:00:00.000Z')
    expect(extended('2020-01-01T00:00:00Z', 30, NOW)).toBe('2026-12-02T12:00:00.000Z')
  })
})
