/**
 * Contenu d'un incrément à l'échelle (0.6.7) : libellés sans interface de la vue « Features et
 * objectifs », puis du pilotage (0.6.8) : priorité, bilan. Testés par `increment.test.ts`.
 */
import type { FeatureOut, FeatureState, ObjectiveOut, ReviewDependencyOut, ReviewOut } from '../api/agile'
import { tr } from './i18n'

/** Prévisibilité d'une équipe : « non calculée » avant la clôture ou sans objectif engagé */
export function predictabilityLabel(p: number | null): string {
  return p === null ? tr('non calculée') : `${Math.round(p * 100)} %`
}

/** « 8 / — » : valeur prévue / obtenue */
export function objectiveValue(o: Pick<ObjectiveOut, 'planned_value' | 'actual_value'>): string {
  return `${o.planned_value ?? '—'} / ${o.actual_value ?? '—'}`
}

/** La même chose, dite au lecteur d'écran */
export function objectiveValueLabel(o: Pick<ObjectiveOut, 'planned_value' | 'actual_value'>): string {
  const planned = o.planned_value === null ? tr('valeur prévue à donner') : tr('{n} prévus', { n: o.planned_value })
  const actual = o.actual_value === null ? tr('pas encore obtenu') : tr('{n} obtenus', { n: o.actual_value })
  return `${planned}, ${actual}`
}

/** « 9 sur 14 » */
export function storiesLabel(f: Pick<FeatureOut, 'stories_done' | 'stories_total'>): string {
  return tr('{done} sur {total}', { done: f.stories_done, total: f.stories_total })
}

/** Équipes d'une feature, ou un tiret */
export function teamsLabel(f: Pick<FeatureOut, 'teams'>): string {
  return f.teams.length ? f.teams.join(', ') : '—'
}

/** Ligne de méta d'une feature au téléphone : équipes · itération, ou catalyseur · motif */
export function featureMeta(f: Pick<FeatureOut, 'teams' | 'iteration' | 'enabler' | 'reason'>): string {
  const parts = f.enabler ? [tr('Catalyseur'), f.reason, teamsLabel(f)] : [teamsLabel(f), f.iteration ? tr('itération {n}', { n: f.iteration }) : null]
  return parts.filter(Boolean).join(' · ')
}

/** État d'une feature, en texte (« En retard » s'écrit en gras, jamais en couleur) */
export function featureStateLabel(state: FeatureState): string {
  return { upcoming: tr('À venir'), ongoing: tr('En cours'), late: tr('En retard'), done: tr('Terminée') }[state]
}

/** Priorité calculée, au dixième et à la française ; un tiret sans les quatre notes */
export function priorityLabel(p: number | null | undefined): string {
  return p === null || p === undefined ? '—' : p.toFixed(1).replace('.', ',')
}

const RISK_WORDS: Record<ReviewOut['risks'][number]['key'], [string, string]> = {
  open: ['à traiter', 'à traiter'],
  resolved: ['résolu', 'résolus'],
  owned: ['pris en charge', 'pris en charge'],
  accepted: ['accepté', 'acceptés'],
  mitigated: ['atténué', 'atténués'],
}

/** « 1 à traiter (1 survenu) · 2 résolus · … » : risques à la clôture, classes non vides */
export function riskCountsLabel(risks: ReviewOut['risks']): string {
  const parts = risks
    .filter((r) => r.count > 0)
    .map((r) => {
      const [one, many] = RISK_WORDS[r.key] ?? [r.label, r.label]
      const text = `${r.count} ${tr(r.count > 1 ? many : one)}`
      return r.occurred ? `${text} (${tr('{n} survenu', { n: r.occurred })})` : text
    })
  return parts.length ? parts.join(' · ') : tr('aucun risque ouvert')
}

const DEP_WORDS: Record<ReviewDependencyOut['state'], [string, string]> = {
  delivered: ['livrée à l’heure', 'livrées à l’heure'],
  delivered_late: ['livrée en retard', 'livrées en retard'],
  conflict: ['en conflit', 'en conflit'],
  on_time: ['à l’heure', 'à l’heure'],
  unplanned: ['non planifiée', 'non planifiées'],
}

/** « 4 livrées à l'heure, 1 en conflit » : dépendances à la clôture, par état */
export function dependencyCountsLabel(deps: ReviewDependencyOut[]): string {
  if (deps.length === 0) return tr('aucune dépendance déclarée')
  return (Object.keys(DEP_WORDS) as ReviewDependencyOut['state'][])
    .map((state) => {
      const n = deps.filter((d) => d.state === state).length
      return n ? `${n} ${tr(DEP_WORDS[state][n > 1 ? 1 : 0])}` : null
    })
    .filter(Boolean)
    .join(', ')
}
