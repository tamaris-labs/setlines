import type { CommitteeOut, CommitteeLine } from '../api'

/** Projets présentés : ceux du dossier que la personne peut lire, dans l'ordre du jour. */
export const presentable = (c: CommitteeOut) => c.lines.filter((l) => !l.masked && !l.hidden)

/** Quatre projets au plus dans l'ordre du jour de la diapositive d'ouverture, les autres comptés. */
const AGENDA_MAX = 4

export interface Opening {
  presented: number
  weather: { calm: number; swell: number; rough: number }
  /** Arbitrages en attente des projets présentés, dont en retard */
  pending: number
  late: number
  /** Projets confidentiels du dossier : comptés, jamais nommés. Un projet invisible n'est pas compté. */
  confidential: number
  agenda: CommitteeLine[]
  more: number
}

/**
 * Diapositive d'ouverture d'un comité (0.5.2, P26) : ce que la séance va voir, calculé sur les
 * lignes du dossier que le serveur a déjà rendues dans les droits de qui présente.
 */
export function opening(c: CommitteeOut, today: string): Opening {
  const lines = presentable(c)
  const weather = { calm: 0, swell: 0, rough: 0 }
  for (const l of lines) if (l.weather) weather[l.weather] += 1
  const all = lines.flatMap((l) => l.pending)
  return {
    presented: lines.length,
    weather,
    pending: all.length,
    late: all.filter((p) => p.due_date < today).length,
    confidential: c.lines.filter((l) => l.masked && !l.hidden).length,
    agenda: lines.slice(0, AGENDA_MAX),
    more: Math.max(lines.length - AGENDA_MAX, 0),
  }
}
