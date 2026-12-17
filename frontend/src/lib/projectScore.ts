/** Notation des projets en cours (0.5.2, P27) : logique de lecture, sans interface. */
import { day } from './format'
import { tr } from './i18n'

export interface Notation {
  scored_on: string
  author: string | null
  score: number | null
  items: { criterion_id: string | null; name: string; weight: number; value: number }[]
}

/** « en baisse de 8 depuis le 3 octobre » ; vide sans note précédente. */
export function trendText(score: number | null, previous: number | null, previousOn: string | null): string {
  if (score === null || previous === null || !previousOn) return ''
  const gap = score - previous
  const on = day(previousOn, false)
  if (gap === 0) return tr('stable depuis le {on}', { on })
  return gap < 0 ? tr('en baisse de {n} depuis le {on}', { n: -gap, on }) : tr('en hausse de {n} depuis le {on}', { n: gap, on })
}

export interface ScoreRow {
  key: string
  name: string
  /** Poids du jour de la dernière notation qui note ce critère */
  weight: number
  /** Une note par notation montrée, la plus récente d'abord ; vide si le critère n'y était pas */
  values: (number | null)[]
}

/** Le tableau de la fiche : un critère par ligne, les `shown` dernières notations en colonnes.
 * Les noms et poids sont ceux gardés par chaque notation (note figée). */
export function scoreRows(notations: Notation[], shown = 2): ScoreRow[] {
  const cols = notations.slice(0, shown)
  const rows = new Map<string, ScoreRow>()
  cols.forEach((n, i) => {
    for (const it of n.items) {
      const key = it.criterion_id ?? `nom:${it.name}`
      const row = rows.get(key) ?? { key, name: it.name, weight: it.weight, values: cols.map(() => null) }
      row.values[i] = it.value
      rows.set(key, row)
    }
  })
  return [...rows.values()]
}

/** À partir de combien de projets notés le Panorama les compare */
export const PANORAMA_MIN = 3

export interface Rated {
  id: string
  code?: string | null
  name: string
  score: number
  previous: number | null
}

/** Projets en cours notés, du mieux noté au moins bien noté. */
export function ranked(projects: { id: string; code?: string | null; name: string; status: string; masked?: boolean; score?: number | null; score_previous?: number | null }[]): Rated[] {
  return projects
    .filter((p) => !p.masked && (p.status === 'active' || p.status === 'suspended') && typeof p.score === 'number')
    .map((p) => ({ id: p.id, code: p.code, name: p.name, score: p.score as number, previous: p.score_previous ?? null }))
    .sort((a, b) => b.score - a.score || a.name.localeCompare(b.name))
}
