/** Repères de la fiche projet (#307, points 5 et 8) : modules purs, testés. */

const DAY = 86_400_000
const at = (iso: string) => Date.parse(`${iso.slice(0, 10)}T00:00:00Z`)

/**
 * Avancement attendu à date, en %, si le projet avançait au rythme du calendrier entre son
 * début et sa fin prévue ; null sans dates ou si la fin précède le début.
 */
export function expectedProgress(start: string | null | undefined, end: string | null | undefined, today: string): number | null {
  if (!start || !end) return null
  const from = at(start)
  const to = at(end)
  if (!(to > from)) return null
  const share = (at(today) - from) / (to - from)
  return Math.round(Math.min(1, Math.max(0, share)) * 100)
}

/** Prochain jalon non atteint, par date ; ceux en retard passent d'abord. */
export function nextMilestone<T extends { done: boolean; due_date: string; overdue?: boolean }>(milestones: readonly T[]): T | null {
  const open = milestones.filter((m) => !m.done)
  if (!open.length) return null
  return [...open].sort((a, b) => Number(Boolean(b.overdue)) - Number(Boolean(a.overdue)) || a.due_date.localeCompare(b.due_date))[0]
}

/** Jours entre aujourd'hui et une date (négatif : passée). */
export function daysUntil(date: string, today: string): number {
  return Math.round((at(date) - at(today)) / DAY)
}

/**
 * Un seul « prévu à date » par fiche (revue du design, 0.1.18) : celui de la projection, tiré du
 * planning en jours ouvrés, quand elle porte sur tout le projet ; sinon le repère au rythme du
 * calendrier. Sans repère de calendrier (projet non actif, dates manquantes), rien.
 */
export function plannedToDate(
  calendar: number | null,
  projection?: { planned_pct: number | null; scope?: 'project' | 'visible' } | null,
): number | null {
  if (calendar === null) return null
  if (!projection || projection.scope === 'visible' || projection.planned_pct === null) return calendar
  return Math.round(projection.planned_pct)
}
