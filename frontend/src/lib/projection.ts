import type { FlowForecast, Projection } from '../api'
import { tr } from './i18n'

/**
 * Écart de la fin projetée sur la fin prévue (audit du 30 octobre, A09) : en jours sous une
 * semaine, jamais « +0 sem. ». `slip` est en jours calendaires.
 */
export function slipLabel(slip: number | null): string | null {
  if (slip === null) return null
  if (slip === 0) return tr('à la date prévue')
  const sign = slip > 0 ? '+' : '−'
  const n = Math.abs(slip)
  if (n < 7) return slip > 0 ? tr('{sign}{n} j de retard', { sign, n }) : tr("{sign}{n} j d'avance", { sign, n })
  return tr('{sign}{n} sem.', { sign, n: Math.round(n / 7) })
}

/** Périmètre annoncé en tête de la projection quand elle ne couvre pas tout le projet. */
export function projectionScope(p: Projection): string | null {
  if (p.scope !== 'visible') return null
  const n = p.tasks_counted ?? 0
  return n === 0
    ? tr('Aucune tâche ne vous est visible : pas de projection.')
    : tr('Sur {v}, pas sur l\'ensemble du projet : la fin prévue est celle de {v2}.', { v: n === 1 ? tr('la tâche qui vous est visible') : tr('les {n} tâches qui vous sont visibles', { n }), v2: n === 1 ? tr('cette tâche') : tr('ces tâches') })
}

/** Libellé du coût projeté : une projection sur l'engagé est une approximation. */
export function costLabel(p: Projection): string {
  return p.cost_basis === 'committed' ? tr('Coût à terminaison (approximation)') : tr('Coût à terminaison')
}

const plural = (n: number, one: string, many: string) => `${n} ${n > 1 ? many : one}`

/**
 * Ce qui fonde la prévision Kanban (audit A11) : simulation au débit observé, fenêtre, cartes
 * finies et restantes, hypothèse de périmètre stable ; ou pourquoi elle est suspendue.
 */
export function forecastBasis(f: FlowForecast): { reserve: string | null; basis: string } {
  const weeks = f.observed_weeks ?? 0
  const finished = f.finished ?? 0
  const sample = `${plural(weeks, tr('semaine observée'), tr('semaines observées'))}, ${plural(finished, tr('carte finie'), tr('cartes finies'))}`
  const rest = plural(f.remaining, tr('carte restante'), tr('cartes restantes'))
  switch (f.status) {
    case 'done':
      return { reserve: null, basis: tr('Aucune carte restante.') }
    case 'no_throughput':
      return { reserve: tr('Aucune carte finie sur la période : pas de débit mesuré, pas de date.'), basis: `${sample} ; ${rest}.` }
    case 'insufficient':
      return {
        reserve: tr('Prévision suspendue : historique insuffisant (il faut au moins {v} semaines et {v2} cartes finies).', { v: f.min_weeks ?? 4, v2: f.min_finished ?? 5 }),
        basis: `${sample} ; ${rest}.`,
      }
    case 'ok':
      return {
        reserve: null,
        basis: tr('Simulation au débit observé ({v} tirages) : {sample} ; {rest}. Hypothèse : le périmètre reste stable, aucune carte ajoutée.', { v: f.runs ?? 2000, sample, rest }),
      }
    default:
      return { reserve: null, basis: f.p50 ? tr('Simulation au débit observé.') : tr('Pas encore de débit mesuré.') }
  }
}

/**
 * La fin projetée face au plan validé, référence de l'écart de la carte (rejeu du 18/11 :
 * « −9 sem. » sur la carte, « glisse de 18 semaines » à la projection, sans dire que les deux ne
 * mesurent pas au même point). En semaines, arrondi.
 */
export function baselineGap(p: Pick<Projection, 'forecast_end' | 'baseline_end'>): string | null {
  if (!p.forecast_end || !p.baseline_end) return null
  const weeks = Math.round((Date.parse(p.forecast_end) - Date.parse(p.baseline_end)) / (7 * 86_400_000))
  if (weeks === 0) return tr('fin projetée au plan validé')
  return weeks > 0 ? tr('fin projetée {n} sem. après', { n: weeks }) : tr('fin projetée {n} sem. avant', { n: -weeks })
}
