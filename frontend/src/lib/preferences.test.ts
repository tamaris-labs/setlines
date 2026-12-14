import { describe, expect, it } from 'vitest'

import { effectiveStyle, legacyChoice } from './preferences'

/** Style proposé par l'organisation (0.1.2, #164) : par défaut, jamais imposé. */
describe('style proposé par l’organisation', () => {
  it('s’applique à qui n’a pas choisi', () => {
    expect(effectiveStyle(null, 'pilotage')).toBe('pilotage')
    expect(effectiveStyle(null, null)).toBe('registre')
  })
  it('laisse son style à qui l’a choisi', () => {
    expect(effectiveStyle('tech', 'pilotage')).toBe('tech')
  })
  it('ne prend pour un choix que l’ancien style différent du défaut d’alors', () => {
    expect(legacyChoice('registre')).toBeNull()
    expect(legacyChoice('')).toBeNull()
    expect(legacyChoice('editorial')).toBe('editorial')
  })
})
