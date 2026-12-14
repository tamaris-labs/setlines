/**
 * Demandes : libellés, score expliqué, tri de la file et décisions possibles.
 * Module pur ; le serveur reste l'arbitre des droits et du score enregistré.
 */
import type { Criterion, PeakExtra, RequestDetail, RequestRow, RequestStatus, Urgency } from '../api'
import { formatCode } from './codes'
import { tr } from './i18n'

export const statusLabel: Record<RequestStatus, string> = {
  submitted: tr('Déposée'),
  review: tr('En instruction'),
  arbitration: tr('À arbitrer'),
  accepted: tr('Acceptée'),
  rejected: tr('Refusée'),
  on_hold: tr('En attente'),
  withdrawn: tr('Retirée'),
}

export const statusTone: Record<RequestStatus, 'neutral' | 'accent' | 'calm' | 'swell' | 'rough'> = {
  submitted: 'accent',
  review: 'accent',
  arbitration: 'swell',
  accepted: 'calm',
  rejected: 'rough',
  on_hold: 'neutral',
  withdrawn: 'neutral',
}

export const urgencyLabel: Record<Urgency, string> = {
  low: tr('Faible'),
  normal: tr('Normale'),
  high: tr('Forte'),
  critical: tr('Obligation ou sécurité'),
}

const URGENCY_RANK: Record<Urgency, number> = { critical: 0, high: 1, normal: 2, low: 3 }

/** Ce qui reste à traiter, ce qui est décidé. */
export const OPEN: RequestStatus[] = ['submitted', 'review', 'arbitration', 'on_hold']
export const isOpen = (s: RequestStatus) => OPEN.includes(s)

/** Score sur 100, même règle que le serveur : moyenne pondérée des notes (0–5) des critères notés. */
export function scoreOf(values: Record<string, number>, criteria: Criterion[]): number | null {
  const rated = criteria.filter((c) => c.active && values[c.id] !== undefined)
  const total = rated.reduce((s, c) => s + c.weight, 0)
  if (!rated.length || !total) return null
  return Math.round((100 * rated.reduce((s, c) => s + c.weight * values[c.id], 0)) / (5 * total))
}

export interface ScorePart {
  criterion: Criterion
  value: number | null
  /** Points apportés au score sur 100 */
  points: number
  /** Points perdus par rapport à la note maximale */
  missed: number
}

/** Décomposition du score : ce que chaque critère apporte et ce qu'il lui manque. */
export function explainScore(values: Record<string, number>, criteria: Criterion[]): ScorePart[] {
  const active = criteria.filter((c) => c.active)
  const rated = active.filter((c) => values[c.id] !== undefined)
  const total = rated.reduce((s, c) => s + c.weight, 0)
  return active.map((c) => {
    const value = values[c.id] ?? null
    if (value === null || !total) return { criterion: c, value, points: 0, missed: 0 }
    const share = (100 * c.weight) / total
    return { criterion: c, value, points: (share * value) / 5, missed: (share * (5 - value)) / 5 }
  })
}

/**
 * File des demandes : d'abord celles à traiter — les notées sur tous les critères, puis les
 * provisoires, puis les non notées (arbitrage A3 : 100 sur un critère ne passe pas devant 80 sur
 * cinq), chacune par score décroissant, puis par urgence et ancienneté ; les décidées ensuite,
 * les plus récentes d'abord. `total` : nombre de critères actifs.
 */
export function sortQueue(rows: RequestRow[], total = 0): RequestRow[] {
  const tier = (r: RequestRow) => (r.score === null ? 2 : r.scored < total ? 1 : 0)
  return [...rows].sort((a, b) => {
    const open = Number(isOpen(b.status)) - Number(isOpen(a.status))
    if (open) return open
    if (!isOpen(a.status)) return b.updated_at.localeCompare(a.updated_at)
    const complete = tier(a) - tier(b)
    if (complete) return complete
    const score = (b.score ?? -1) - (a.score ?? -1)
    if (score) return score
    const urgency = URGENCY_RANK[a.urgency] - URGENCY_RANK[b.urgency]
    if (urgency) return urgency
    return a.created_at.localeCompare(b.created_at)
  })
}

export type Filter = 'todo' | 'mine' | 'decided' | 'all'

export function filterQueue(rows: RequestRow[], filter: Filter, text = ''): RequestRow[] {
  const q = text.trim().toLowerCase()
  return rows.filter(
    (r) =>
      (filter === 'all' ||
        (filter === 'mine' && r.mine) ||
        (filter === 'todo' && isOpen(r.status) && (r.can_instruct || r.mine)) ||
        (filter === 'decided' && !isOpen(r.status))) &&
      (!q || `d-${r.number} ${r.title} ${r.requester_name}`.toLowerCase().includes(q)),
  )
}

/** Décisions proposées à l'instructeur selon l'état de la demande. */
export function nextStatuses(r: Pick<RequestDetail, 'status' | 'project_id'>): RequestStatus[] {
  if (r.project_id || r.status === 'withdrawn') return []
  switch (r.status) {
    case 'submitted':
      return ['review', 'rejected']
    case 'review':
      return ['arbitration', 'accepted', 'on_hold', 'rejected']
    case 'arbitration':
      return ['accepted', 'on_hold', 'rejected', 'review']
    case 'on_hold':
      return ['review', 'rejected']
    case 'accepted':
    case 'rejected':
      return ['review']
  }
}

/** Une décision s'explique au demandeur. */
export const needsComment = (s: RequestStatus) => s === 'rejected' || s === 'on_hold'

/** Projet candidat pour Arbitrage, si l'estimation est complète. */
export function peakCandidate(r: RequestDetail, rank: number): PeakExtra | null {
  if (!r.estimate_team || !r.estimate_days_per_month || !r.estimate_months) return null
  return {
    key: `${formatCode('request', r.number)}`,
    name: `${formatCode('request', r.number)} · ${r.title}`.slice(0, 200),
    team_id: r.estimate_team.id,
    days_per_month: r.estimate_days_per_month,
    months: r.estimate_months,
    start: r.desired_date,
    rank,
    // Budget estimé de la demande (0.5.1, P14), absent pour qui ne le voit pas
    budget: r.estimate_budget ?? null,
  }
}

export const requestPath = (id: string) => `#/demandes/${id}`

/** Saisies d'instruction pas encore enregistrées (notation, estimation). */
export type Unsaved = 'scores' | 'estimate'

/**
 * Avertissement avant une décision : la notation et l'estimation restent en brouillon tant qu'on
 * ne les enregistre pas, et le projet créé reprend l'estimation enregistrée (audit 0.1.18, DSI A1).
 */
export function unsavedWarning(unsaved: Unsaved[]): string | null {
  if (!unsaved.length) return null
  const parts = unsaved.map((u) => (u === 'scores' ? tr('la notation') : tr('l’estimation')))
  return tr('Enregistrez d’abord {list} : la décision ne reprend que ce qui est enregistré.', { list: parts.join(tr(' et ')) })
}
