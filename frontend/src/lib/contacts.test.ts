import { readFileSync } from 'node:fs'
import { describe, expect, it } from 'vitest'
import type { PlatformTenant } from '../api'
import { attention, mailto } from './contacts'

const NOW = Date.parse('2026-11-10T09:00:00Z')
const DAY = 86_400_000

describe('console · à faire aujourd’hui', () => {
  it('n’affiche rien quand rien ne demande l’attention', () => {
    expect(attention({ tenants: [] }, NOW)).toEqual([])
  })

  it('signale les essais qui finissent', () => {
    const tenants = [
      { id: 't', name: 'Essai', expires_at: new Date(NOW + 3 * DAY).toISOString(), suspended_at: null },
      { id: 'u', name: 'Loin', expires_at: new Date(NOW + 30 * DAY).toISOString(), suspended_at: null },
    ] as PlatformTenant[]
    expect(attention({ tenants }, NOW).map((i) => i.text)).toEqual(['1 essai échu ou finissant sous 7 jours'])
  })

  it('mène à une carte de la console sans passer par le routeur (rc.21.1)', () => {
    const machine = { status: 'late', instances: [], host: null, services: [], checks: [] } as unknown as Parameters<typeof attention>[0]['machine']
    const tenants = [{ id: 't', name: 'Essai', expires_at: new Date(NOW + DAY).toISOString(), suspended_at: null }] as PlatformTenant[]
    const items = attention({ tenants, machine }, NOW)
    const page = readFileSync(new URL('../domains/platform/PlatformPage.tsx', import.meta.url), 'utf8')
    expect(items.length).toBe(2)
    for (const i of items) {
      expect(i.anchor.startsWith('#')).toBe(false)
      expect(page).toContain(`id="${i.anchor}"`)
    }
  })

  it('prépare un courriel avec son objet', () => {
    expect(mailto('a@b.fr', 'Votre essai Setlines')).toBe('mailto:a@b.fr?subject=Votre%20essai%20Setlines')
  })
})
