import { describe, expect, it } from 'vitest'

import { easter, frenchHolidays, holidayOf } from './holidays'

describe('jours fériés (N23)', () => {
  it('Pâques et les fêtes mobiles', () => {
    expect(easter(2026)).toBe('2026-04-05')
    expect(easter(2027)).toBe('2027-03-28')
    // Lundi de Pâques 2027 le 29 mars, comme le serveur (audit responsable d'équipe)
    expect(holidayOf('2027-03-29')).toBe('Lundi de Pâques')
    expect(holidayOf('2027-05-06')).toBe('Ascension')
    expect(holidayOf('2027-05-17')).toBe('Lundi de Pentecôte')
  })

  it('onze jours, dont le 11 novembre et Noël', () => {
    expect(frenchHolidays(2026).size).toBe(11)
    expect(holidayOf('2026-11-11')).toBe('Armistice 1918')
    expect(holidayOf('2026-12-25')).toBe('Noël')
    expect(holidayOf('2026-12-24')).toBeNull()
  })
})
