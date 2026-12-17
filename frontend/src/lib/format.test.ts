import { describe, expect, it } from 'vitest'

import { addDays, day, daysBetween, decimal, dotted, euros, localDay, localToday, nextMonday, otherYear } from './format'
import { setLangForTests } from './i18n'

describe('format', () => {
  it('colle le point médian au morceau qui le suit, jamais seul en fin de ligne', () => {
    expect(dotted(['A', null, 'B', false, 'C'])).toBe('A · B · C')
    expect(dotted([null])).toBe('')
  })

  it('écrit un nombre décimal à la langue de l’écran (« 32,2 jours », 1.2.0)', () => {
    expect(decimal(32.2)).toBe('32,2')
    expect(decimal(32)).toBe('32')
    setLangForTests('en')
    expect(decimal(32.25, 1)).toBe('32.3')
    setLangForTests('fr')
  })

  it('formate les montants', () => {
    expect(euros(8_310_000)).toBe('8,31 M€')
    expect(euros(420_000)).toBe('420 k€')
    expect(euros(null)).toBe('—')
  })

  it('place le symbole devant en anglais', () => {
    setLangForTests('en')
    expect(euros(1_910_000)).toBe('€1.91M')
    expect(euros(-380_000)).toBe('−€380k')
    setLangForTests('fr')
  })

  it('formate les dates sans décalage de fuseau', () => {
    expect(day('2027-03-01')).toBe('1er mars 2027')
    expect(day('2027-12-31', false)).toBe('31 déc.')
    expect(day('2026-07-01')).toBe('1er juil. 2026')
    expect(day(null)).toBe('—')
  })

  it('compte les jours', () => {
    expect(daysBetween('2027-01-01', '2027-01-15')).toBe(14)
  })
})

describe('addDays et nextMonday', () => {
  it('décale sans effet de fuseau, y compris au passage à l’heure d’hiver', () => {
    expect(addDays('2026-10-24', 2)).toBe('2026-10-26')
    expect(addDays('2027-01-04', 26 * 7 - 1)).toBe('2027-07-04')
  })
  it('propose le lundi suivant', () => {
    expect(nextMonday('2026-10-25')).toBe('2026-10-26') // dimanche
    expect(nextMonday('2026-10-26')).toBe('2026-10-26') // lundi
    expect(nextMonday('2026-10-27')).toBe('2026-11-02') // mardi
  })
})

describe('jour local (audit rc.17, U01)', () => {
  it('donne le jour du calendrier local, pas le jour UTC', () => {
    // 00 h 47 le 3 novembre, heure locale : le jour reste le 3, quel que soit le fuseau
    expect(localDay(new Date(2026, 10, 3, 0, 47))).toBe('2026-11-03')
    expect(localToday(new Date(2026, 10, 3, 23, 59))).toBe('2026-11-03')
  })
})

describe('devise de l’organisation (lot PB, rc.20)', () => {
  it('affiche le symbole de la devise choisie, euro par défaut', async () => {
    const { setCurrency, euros, eurosExact } = await import('./format')
    setCurrency('CHF')
    expect(euros(250_000)).toBe('250 k CHF')
    expect(eurosExact(12)).toMatch(/CHF/)
    setCurrency('inconnue')
    expect(euros(1_500_000)).toBe('1,5 M€')
    setCurrency(null)
  })
})

describe('année d’une date (audit DSI 0.1.18, A7)', () => {
  it('dit l’année d’une fin qui n’est pas de l’année en cours', () => {
    expect(otherYear('2029-06-28', '2026-11-16')).toBe(true)
    expect(otherYear('2026-12-01', '2026-11-16')).toBe(false)
    setLangForTests('fr')
    expect(day('2029-06-28', otherYear('2029-06-28', '2026-11-16'))).toBe('28 juin 2029')
  })
})
