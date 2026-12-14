import type { PeakProject, PeakScenario } from '../api'
import { tr, locale } from './i18n'

export const emptyScenario = (): PeakScenario => ({ order: [], actions: {}, extras: [], boosts: [] })

/** Déplace l'élément d'index `from` à l'index `to` (liste copiée). */
export function move<T>(list: T[], from: number, to: number): T[] {
  if (from === to || from < 0 || to < 0 || from >= list.length || to >= list.length) return list
  const next = [...list]
  const [item] = next.splice(from, 1)
  next.splice(to, 0, item)
  return next
}

/**
 * Nombre de changements du scénario : déplacements minimaux pour passer de l'ordre validé à
 * l'ordre du scénario (taille moins la plus longue sous-suite déjà dans le bon ordre), plus les
 * actions et les projets insérés. Monter un projet en tête compte pour un.
 */
export function changes(scenario: PeakScenario, validated: string[]): number {
  let moved = 0
  if (scenario.order.length) {
    const rank = new Map(validated.map((id, i) => [id, i]))
    const seq = scenario.order.map((id) => rank.get(id) ?? -1)
    const tails: number[] = []
    for (const x of seq) {
      let lo = 0
      let hi = tails.length
      while (lo < hi) {
        const mid = (lo + hi) >> 1
        if (tails[mid] < x) lo = mid + 1
        else hi = mid
      }
      tails[lo] = x
    }
    moved = seq.length - tails.length
  }
  return moved + Object.keys(scenario.actions).length + scenario.extras.length + (scenario.boosts?.length ?? 0)
}

/** Position (0–100 %) d'une date ISO sur une frise de `months` mois commençant à `first`. */
export function position(iso: string, first: string, months: number, end = false): number {
  const [y, m, d] = iso.slice(0, 10).split('-').map(Number)
  const [fy, fm] = first.slice(0, 7).split('-').map(Number)
  const days = new Date(Date.UTC(y, m, 0)).getUTCDate()
  const index = (y - fy) * 12 + (m - fm) + (d - (end ? 0 : 1)) / days
  return Math.min(100, Math.max(0, (index / months) * 100))
}

/** Couleur de charge : calme sous 85 %, houle jusqu'à 100 %, grosse mer au-delà. */
export function loadTone(load: number, capacity: number): 'empty' | 'calm' | 'swell' | 'rough' {
  if (load <= 0.05) return 'empty'
  const ratio = capacity ? load / capacity : 2
  return ratio > 1.0001 ? 'rough' : ratio >= 0.85 ? 'swell' : 'calm'
}

/** « +3 sem. », « −2 sem. », « à l'heure » */
export function weeks(delta: number | null): string {
  if (delta === null) return '—'
  if (delta === 0) return tr('à l\'heure')
  return delta > 0 ? tr('+{n} sem.', { n: delta }) : tr('−{n} sem.', { n: Math.abs(delta) })
}

/** Arbitrage A2 : la capacité prise reste prise ; on dit jusqu'où et ce qui déborde */
export function unplannableLabel(p: Pick<PeakProject, 'placed_until' | 'beyond_days'>): string {
  if (!p.placed_until) return tr('Ne tient pas dans les 36 mois')
  const until = new Date(p.placed_until).toLocaleDateString(locale(), { month: 'short', year: 'numeric' })
  return tr('Placé jusqu’en {until}, reste {v} jours hors des 36 mois', { until, v: p.beyond_days ?? 0 })
}

/** Le besoin d'un exercice a-t-il bougé depuis le plan validé (plus de 1 000 €) ? (0.2.1, C4) */
export function needMoved(
  budget: { year: number | string; baseline: number }[] | null | undefined,
  now: { year: number | string; scenario: number }[] | null | undefined,
): boolean {
  if (!budget || !now) return false
  const today = new Map(now.map((b) => [String(b.year), b.scenario]))
  return budget.some((b) => Math.abs((today.get(String(b.year)) ?? 0) - b.baseline) >= 1000)
}

/**
 * Projets non visibles qui se suivent dans l'ordre de service : la première ligne les annonce
 * tous (« 13 projets non visibles, rangs 4 à 16 »), les suivantes ne s'affichent pas (rejeu du
 * 18/11 : 13 lignes identiques chez une responsable d'équipe). Une demande insérée à un rang
 * coupe la suite, pour garder sa place.
 */
export function maskedRuns(rows: { masked?: boolean; rank: number }[], cutAt: (index: number) => boolean = () => false): { hidden: boolean; count: number; lastRank: number }[] {
  const out = rows.map((r) => ({ hidden: false, count: 1, lastRank: r.rank }))
  let head = -1
  rows.forEach((r, i) => {
    if (r.masked && head >= 0 && !cutAt(i)) {
      out[i].hidden = true
      out[head].count += 1
      out[head].lastRank = r.rank
    } else head = r.masked ? i : -1
  })
  return out
}

/**
 * Mois de la frise qui portent un libellé : chaque janvier, et le premier mois affiché, sauf si un
 * janvier le suit de trop près (un premier mois en décembre : son libellé chevaucherait celui de
 * janvier, un mois plus loin).
 */
export function friezeLabelled(months: string[], minGap = 3): number[] {
  const januaries = months.flatMap((m, i) => (i > 0 && m.slice(5, 7) === '01' ? [i] : []))
  const first = months[0]?.slice(5, 7) === '01' || (januaries[0] ?? Infinity) >= minGap
  return [...(months.length && first ? [0] : []), ...januaries]
}
