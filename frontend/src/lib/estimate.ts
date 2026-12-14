import { parseNumber } from './benefits'
import { tr } from './i18n'

/**
 * Éditeur d'estimation d'une demande (audit rc.17, U03 et U04).
 *
 * - Une saisie invalide (« abc », « 2..5 ») est refusée au champ : elle n'est jamais envoyée, et
 *   l'estimation enregistrée reste intacte. Seul un champ vidé exprès efface la valeur.
 * - Le budget garde toute sa précision dans l'éditeur (12 500 € → « 12,5 ») : l'arrondi est
 *   réservé aux synthèses.
 * - Seuls les champs réellement modifiés partent au serveur.
 *
 * Bornes alignées sur le schéma du serveur (`RequestPatch`) : budget ≥ 0, charge > 0 et ≤ 10 000,
 * durée entière de 1 à 36 mois.
 */

export interface EstimateValues {
  estimate_budget: number | null
  estimate_team_id: string | null
  estimate_days_per_month: number | null
  estimate_months: number | null
}

export interface EstimateDraft {
  budget: string
  team: string
  days: string
  months: string
}

export type EstimateErrors = Partial<Record<keyof EstimateDraft, string>>

const decimal = (n: number) => String(n).replace('.', ',')

/** Valeur en euros → champ en k€, sans arrondi (12 500 → « 12,5 »). */
export function kiloEuros(budget: number | null): string {
  if (budget === null) return ''
  // Corrige les restes binaires (12 345 / 1000) sans arrondir une saisie au centime près
  return decimal(Number((budget / 1000).toFixed(6)))
}

export function draftOf(v: EstimateValues): EstimateDraft {
  return {
    budget: kiloEuros(v.estimate_budget),
    team: v.estimate_team_id ?? '',
    days: v.estimate_days_per_month === null ? '' : decimal(v.estimate_days_per_month),
    months: v.estimate_months === null ? '' : String(v.estimate_months),
  }
}

export function validate(d: EstimateDraft): EstimateErrors {
  const errors: EstimateErrors = {}
  const budget = parseNumber(d.budget)
  if (budget === undefined) errors.budget = tr('Un nombre en k€, par exemple 12,5')
  else if (budget !== null && budget < 0) errors.budget = tr('Le budget ne peut pas être négatif')
  const days = parseNumber(d.days)
  if (days === undefined) errors.days = tr('Un nombre de jours, par exemple 2,5')
  else if (days !== null && (days <= 0 || days > 10_000)) errors.days = tr('Entre 0 et 10 000 jours par mois')
  const months = parseNumber(d.months)
  if (months === undefined) errors.months = tr('Un nombre entier de mois')
  else if (months !== null && (!Number.isInteger(months) || months < 1 || months > 36)) {
    errors.months = tr('Un nombre entier de 1 à 36 mois')
  }
  return errors
}

/** Les champs modifiés, normalisés ; `null` si la saisie a une erreur ou ne change rien. */
export function patchOf(saved: EstimateValues, d: EstimateDraft): Partial<EstimateValues> | null {
  if (Object.keys(validate(d)).length > 0) return null
  const next: EstimateValues = {
    estimate_budget: toEuros(parseNumber(d.budget) as number | null),
    estimate_team_id: d.team || null,
    estimate_days_per_month: parseNumber(d.days) as number | null,
    estimate_months: parseNumber(d.months) as number | null,
  }
  const patch: Partial<EstimateValues> = {}
  for (const key of Object.keys(next) as (keyof EstimateValues)[]) {
    if (next[key] !== saved[key]) (patch as Record<string, unknown>)[key] = next[key]
  }
  return Object.keys(patch).length > 0 ? patch : null
}

/** k€ → euros, au centime : 12,5 → 12 500 ; 0,0015 → 2 (et non 1,5000000000000002). */
function toEuros(k: number | null): number | null {
  return k === null ? null : Math.round(k * 100_000) / 100
}
