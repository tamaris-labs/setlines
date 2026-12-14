/**
 * Curseur temporel de Spot vers l'avant (rc.12, lot EJ) : dates proposées, mode affiché et
 * indicateurs qui gardent un sens. Le calcul de l'état projeté est fait par le serveur
 * (`app/projects/projection.py`), avec les droits de la personne ; ici, rien que l'affichage.
 */
import type { MapOutlook } from '../api'
import { day } from './format'
import type { IndicatorKey } from './indicators'
import { tr } from './i18n'

export type TimeMode = 'today' | 'past' | 'future'

export function timeMode(at: string | null | undefined, today: string): TimeMode {
  if (!at || at === today) return 'today'
  return at < today ? 'past' : 'future'
}

const iso = (y: number, m: number, d: number) => new Date(Date.UTC(y, m, d)).toISOString().slice(0, 10)

/** Fins de mois strictement après `today` : la prochaine, puis une par mois. */
export function monthEnds(today: string, count: number): string[] {
  const [y, m] = today.slice(0, 10).split('-').map(Number)
  const out: string[] = []
  // Jour 0 du mois suivant : dernier jour du mois (mois JS de 0 à 11)
  for (let i = 0; out.length < count && i <= count; i++) {
    const end = iso(y, m + i, 0)
    if (end > today) out.push(end)
  }
  return out
}

/**
 * Dates futures du curseur : les douze fins de mois à venir. Toujours les mêmes, quelle que soit
 * la date affichée : les dates des projets changent d'une photo ou d'une projection à l'autre,
 * le curseur ne doit pas bouger sous le doigt.
 */
export function futureStops(today: string, months = 12): string[] {
  return monthEnds(today, months)
}

/** Arrêts du curseur : photos passées, aujourd'hui (null), puis projections. */
export function sliderStops(past: string[], today: string, future: string[]): (string | null)[] {
  return [...past.filter((d) => d < today), null, ...future.filter((d) => d > today)]
}

export function sliderLabel(at: string | null, today: string): string {
  const mode = timeMode(at, today)
  if (mode === 'today' || !at) return tr('aujourd’hui')
  return mode === 'past' ? `au ${day(at)}` : tr('projeté au {day}', { day: day(at) })
}

export function projectionTitle(at: string): string {
  return tr('Projection au {day}, au rythme constaté', { day: day(at) })
}

/** Indicateurs affichés : le passé et la projection gardent ceux qui y ont un sens. */
export function indicatorKeys(mode: TimeMode): IndicatorKey[] {
  if (mode === 'past') return ['weather', 'progress', 'budget']
  // Montants : ceux du jour, non projetés ; fraîcheur : n'a de sens qu'aujourd'hui
  if (mode === 'future') return ['weather', 'progress', 'delay', 'protected']
  return ['weather', 'progress', 'budget', 'delay', 'protected', 'stale']
}

/** Définitions propres à la projection, là où l'indicateur change de sens. */
const projectedDefinitions: Partial<Record<IndicatorKey, { label: string; definition: string; rule: string }>> = {
  weather: {
    label: tr('Météo projetée'),
    definition: tr('État de la mer projeté à cette date, d’après le retard projeté de chaque projet.'),
    rule: tr('Grosse mer au-delà de 4 semaines de retard projeté ou si une date protégée est menacée ; houle pour un retard, ou un projet qui devait avoir commencé sans avancement ; jamais meilleure que la météo déclarée aujourd’hui. Consolidation : même règle qu’aujourd’hui.'),
  },
  progress: {
    label: tr('Avancement projeté'),
    definition: tr('Part du travail qui sera faite à cette date si le rythme constaté se maintient.'),
    rule: tr('Avancement du jour, plus le rythme constaté depuis le début (par jour ouvré) jusqu’à cette date ; projet pas encore commencé : le planning est supposé tenu. Consolidation pondérée comme aujourd’hui.'),
  },
  delay: {
    label: tr('Retard projeté'),
    definition: tr('Décalage de la fin projetée par rapport à la fin prévue aujourd’hui.'),
    rule: tr('Fin projetée au rythme constaté moins fin prévue, en semaines : écart maximal et moyenne pondérée par le budget. Vide pour un projet sans rythme mesurable.'),
  },
  protected: {
    label: tr('Dates protégées menacées'),
    definition: tr('Dates protégées que le retard projeté ferait dépasser.'),
    rule: tr('Chaque date protégée glisse comme la fin projetée ; nombre de projets dont au moins une date protégée serait dépassée.'),
  },
}

export function definitionFor<T>(k: IndicatorKey, mode: TimeMode, base: Record<IndicatorKey, T>): T {
  return mode === 'future' ? ((projectedDefinitions[k] as T | undefined) ?? base[k]) : base[k]
}

/** Une ligne lisible sur l'état projeté d'un projet. */
export function outlookSummary(o: MapOutlook | null | undefined, progress: number | null): string | null {
  if (!o) return null
  if (o.basis === 'frozen') return tr('Terminé, suspendu ou arrêté : inchangé dans la projection.')
  if (o.basis === 'none') return tr('Dates du projet manquantes : rien à projeter.')
  if (o.phase === 'not_started') return tr('Pas encore commencé à cette date (planning supposé tenu).')
  if (o.basis === 'stalled') return tr('Aucun avancement alors que le travail devait commencer : fin non projetable.')
  const planned = o.planned_pct !== null ? tr('prévu {round} %', { round: Math.round(o.planned_pct) }) : null
  const projected = tr('projeté {v} %', { v: progress ?? 0 })
  const weeks = o.slip_days !== null ? Math.round(o.slip_days / 7) : null
  const slip = weeks === null ? '' : weeks > 0 ? tr(' (+{weeks} sem.)', { weeks }) : tr(' (à l’heure)')
  const end = o.forecast_end ? tr('fin projetée {day}{slip}', { day: day(o.forecast_end), slip }) : null
  if (o.phase === 'done') return tr('Terminé à cette date{v}.', { v: end ? ` : ${end}` : '' })
  const basis = o.basis === 'plan' ? tr('trop tôt pour un rythme, planning supposé tenu') : tr('au rythme constaté')
  return `${[planned, projected, end].filter(Boolean).join(' · ')}, ${basis}.`
}
