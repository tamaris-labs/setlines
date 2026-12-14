/**
 * Référence d'un projet lancé (rc.27, option C). Le lancement fige le début, la fin, le budget prévu
 * et la date des jalons ; un changement de l'un d'eux demande ensuite un motif, et la fiche montre
 * l'écart. Le serveur fait foi (`backend/app/projects/lifecycle.py`) : ce module évite seulement de
 * demander le motif quand il n'est pas utile.
 */
import type { ProjectReference } from '../api'
import { daysBetween } from './format'
import { tr } from './i18n'

const FIELDS = ['start_date', 'end_date', 'budget_planned'] as const
type Field = (typeof FIELDS)[number]
type Current = Partial<Record<Field, string | number | null | undefined>>

/** Les champs de la référence que ce changement modifie vraiment. */
export function movedFromReference(reference: ProjectReference | null | undefined, current: Current, body: Current): Field[] {
  if (!reference) return []
  return FIELDS.filter((f) => f in body && body[f] !== undefined && body[f] !== current[f])
}

/** Écart en jours entre la date de référence et la date actuelle ; null si l'une manque ou s'il n'y en a pas. */
export function dayGap(reference: string | null | undefined, value: string | null | undefined): number | null {
  if (!reference || !value) return null
  const gap = daysBetween(reference, value)
  return gap === 0 ? null : gap
}

/** « +12 j » ou « −3 j ». */
export function signedDays(gap: number): string {
  return tr('{sign}{n} j', { sign: gap > 0 ? '+' : '−', n: Math.abs(gap) })
}
