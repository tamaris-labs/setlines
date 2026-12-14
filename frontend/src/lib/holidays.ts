/**
 * Jours fériés de métropole (N23), les mêmes que ceux que le serveur retire de la capacité
 * (`backend/app/core/holidays.py`) : l'Agenda les marque, pour qu'on comprenne pourquoi décembre est
 * plus court. Module pur.
 */
import { addDays } from './format'
import { tr } from './i18n'

/** Dimanche de Pâques (calendrier grégorien, algorithme de Meeus), en « AAAA-MM-JJ ». */
export function easter(year: number): string {
  const a = year % 19
  const b = Math.floor(year / 100)
  const c = year % 100
  const d = Math.floor(b / 4)
  const e = b % 4
  const f = Math.floor((b + 8) / 25)
  const g = Math.floor((b - f + 1) / 3)
  const h = (19 * a + b - d - g + 15) % 30
  const i = Math.floor(c / 4)
  const k = c % 4
  const m = (32 + 2 * e + 2 * i - h - k) % 7
  const n = Math.floor((a + 11 * h + 22 * m) / 451)
  const month = Math.floor((h + m - 7 * n + 114) / 31)
  const day = ((h + m - 7 * n + 114) % 31) + 1
  return `${year}-${String(month).padStart(2, '0')}-${String(day).padStart(2, '0')}`
}

/** Les onze jours fériés d'une année : date ISO → nom. */
export function frenchHolidays(year: number): Map<string, string> {
  const sunday = easter(year)
  const fixed = (md: string) => `${year}-${md}`
  return new Map([
    [fixed('01-01'), tr('Jour de l’an')],
    [addDays(sunday, 1), tr('Lundi de Pâques')],
    [fixed('05-01'), tr('Fête du travail')],
    [fixed('05-08'), tr('Victoire 1945')],
    [addDays(sunday, 39), tr('Ascension')],
    [addDays(sunday, 50), tr('Lundi de Pentecôte')],
    [fixed('07-14'), tr('Fête nationale')],
    [fixed('08-15'), tr('Assomption')],
    [fixed('11-01'), tr('Toussaint')],
    [fixed('11-11'), tr('Armistice 1918')],
    [fixed('12-25'), tr('Noël')],
  ])
}

/** Nom du jour férié, ou null. */
export function holidayOf(iso: string): string | null {
  return frenchHolidays(Number(iso.slice(0, 4))).get(iso.slice(0, 10)) ?? null
}
