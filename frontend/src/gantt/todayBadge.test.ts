import { describe, expect, it } from 'vitest'

import { TODAY_BADGE_W, monthLabelShift, todayBadgeLow } from './todayBadge'

describe('pastille Aujourd’hui du Gantt', () => {
  it('descend dans la moitié basse en vue Mois, sans ligne de dates', () => {
    expect(todayBadgeLow(0)).toBe(true)
    expect(todayBadgeLow(12)).toBe(false)
  })

  it('décale le mois qui commencerait sous elle, pas les autres', () => {
    expect(monthLabelShift(1225, 1177, false)).toBe(1177 + TODAY_BADGE_W - 1225)
    expect(monthLabelShift(1115, 1177, false)).toBe(0)
    expect(monthLabelShift(1400, 1177, false)).toBe(0)
    expect(monthLabelShift(1225, 1177, true)).toBe(0)
    expect(monthLabelShift(1225, null, false)).toBe(0)
  })
})
