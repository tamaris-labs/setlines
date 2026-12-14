/**
 * Calendrier ouvré du Gantt (0.3.1, P15), sans interface : jumeau de `WorkCalendar` du serveur
 * (`backend/app/core/holidays.py`). Les jours sont des entiers depuis l'origine du calendrier de
 * l'écran ; le serveur garde la main et recale tout à l'enregistrement, ce calendrier évite que la
 * barre saute au retour de la réponse.
 */

export interface WorkCalendar {
  isWorking(day: number): boolean
}

const DAY = 86_400_000
const GUARD = 3700

/** Le calendrier de l'organisation : lundi à vendredi, hors fériés et jours non travaillés (AAAA-MM-JJ). */
export function buildCalendar(origin: number, off: Iterable<string>): WorkCalendar {
  const closed = new Set(off)
  return {
    isWorking(day: number) {
      const date = new Date(origin + day * DAY)
      const weekday = (date.getUTCDay() + 6) % 7 // lundi = 0
      return weekday < 5 && !closed.has(date.toISOString().slice(0, 10))
    },
  }
}

/** `day` s'il est ouvré, sinon le premier jour ouvré qui suit. */
export function nextWorking(cal: WorkCalendar, day: number): number {
  let d = day
  for (let i = 0; i < GUARD; i++, d++) if (cal.isWorking(d)) return d
  return day
}

/** `day` s'il est ouvré, sinon le dernier jour ouvré qui précède. */
function previousWorking(cal: WorkCalendar, day: number): number {
  let d = day
  for (let i = 0; i < GUARD; i++, d--) if (cal.isWorking(d)) return d
  return day
}

/**
 * Avance (ou recule, `days` négatif) une limite entre deux jours d'autant de jours ouvrés (0.4.0).
 * Une limite est le début d'un jour (début ou fin exclusive d'une tâche). Jumeau de
 * `shift_working` du serveur (`backend/app/planning/schedule.py`).
 */
export function shiftWorking(cal: WorkCalendar, boundary: number, days: number): number {
  let b = boundary
  for (let i = 0; i < days; i++) b = nextWorking(cal, b) + 1
  for (let i = 0; i < -days; i++) b = previousWorking(cal, b - 1)
  return b
}

/** Dernier jour (inclus) d'une tâche de `length` jours ouvrés qui commence à `start`. */
export function lastDay(cal: WorkCalendar, start: number, length: number): number {
  let d = nextWorking(cal, start)
  for (let i = 1; i < Math.max(length, 1); i++) d = nextWorking(cal, d + 1)
  return d
}

/** Durée en jours ouvrés d'une période (début et fin inclus), un jour au moins. */
export function workingLength(cal: WorkCalendar, start: number, end: number): number {
  let n = 0
  for (let d = start; d <= end; d++) if (cal.isWorking(d)) n++
  return Math.max(1, n)
}

/** Calendrier posé pour les manipulations du Gantt : un par session, celui de l'organisation. */
let active: WorkCalendar | null = null
export const setWorkCalendar = (cal: WorkCalendar | null) => {
  active = cal
}
export const currentCalendar = () => active
