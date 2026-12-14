import { readFileSync } from 'node:fs'
import { describe, expect, it } from 'vitest'

import { isIos } from './pwa'

describe('application installable', () => {
  it('reconnaît iPhone et iPad', () => {
    expect(isIos('Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X)')).toBe(true)
    expect(isIos('Mozilla/5.0 (Windows NT 10.0; Win64; x64)')).toBe(false)
  })

  it('ne met jamais en cache les réponses de l’API', () => {
    const sw = readFileSync(new URL('../../public/sw.js', import.meta.url), 'utf8')
    // Les requêtes /api/ sortent avant toute stratégie de cache
    const apiGuard = sw.indexOf("url.pathname.startsWith('/api/')) return")
    expect(apiGuard).toBeGreaterThan(0)
    expect(apiGuard).toBeLessThan(sw.indexOf("request.mode === 'navigate'"))
    expect(sw).not.toMatch(/cache\.put\([^)]*api/)
  })
})
