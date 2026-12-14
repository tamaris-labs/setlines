import { describe, expect, it } from 'vitest'

import { monthDetail } from './PersonLoad'

describe('détail d’un mois du plan de charge (rejeu du 18/11)', () => {
  it('écrit « 2,3 jours » avec une virgule, libellé accessible compris', () => {
    const detail = monthDetail({ month: '2026-11-01', load: 2.3, capacity: 6.3 }, false)
    expect(detail).toMatch(/2,3 jours prévus pour 6,3 jours disponibles$/)
    expect(monthDetail({ month: '2026-11-01', load: 1.5, capacity: 0 }, true)).toMatch(/1,5 jours à répartir$/)
  })
})
