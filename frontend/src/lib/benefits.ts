import type { Adoption, Benefit, BenefitInput, BenefitNature, BenefitPatch, BenefitsSummary, Delivery, Outcome } from '../api'
import { lang, locale, percentText, tr } from './i18n'

/** Bénéfices attendus et bilan de clôture (lot EC, rc.12) : libellés et règles d'affichage. */

export const deliveryLabel: Record<Delivery, string> = { yes: tr('Oui'), partial: tr('En partie'), no: tr('Non') }
export const adoptionLabel: Record<Adoption, string> = {
  yes: tr('Oui'),
  partial: tr('En partie'),
  no: tr('Non'),
  too_early: tr('Trop tôt pour le dire'),
}

const number = new Intl.NumberFormat(locale(), { maximumFractionDigits: 2 })

/** Périodes d'une unité (« €/an », « tickets/mois ») : en anglais « €/year », « tickets/month ». */
const PERIODS: Record<string, string> = { an: 'year', ans: 'years', mois: 'month', jour: 'day', jours: 'days', semaine: 'week', heure: 'hour', trimestre: 'quarter' }

/** Unité de l'utilisateur dans la langue courante : seules les périodes connues se traduisent. */
function unitText(unit: string): string {
  if (lang() !== 'en') return unit
  return unit.replace(/\/(\p{L}+)$/u, (all, p: string) => (PERIODS[p.toLowerCase()] ? `/${PERIODS[p.toLowerCase()]}` : all))
}

/**
 * Une valeur et son unité : « 98 % », « 6 000 €/an », « 15 tickets/mois ». En anglais, la
 * monnaie se place devant : « €78k/year » (et non « 78 k€/year »).
 */
export function valueText(value: number | null | undefined, unit: string | null | undefined): string {
  if (value === null || value === undefined) return '—'
  const n = number.format(value)
  if (!unit) return n
  if (unit === '%') return percentText(n)
  if (lang() === 'en') {
    const money = /^([kM]?)€(\/.+)?$/.exec(unit)
    if (money) return `€${n}${money[1]}${money[2] ? unitText(money[2]) : ''}`
  }
  return `${n} ${unitText(unit)}`
}

/** « 92 → 98 % » : du départ à la cible (la cible seule sans départ). */
export function expectedText(b: Pick<Benefit, 'baseline' | 'target' | 'unit' | 'amounts_hidden'>): string {
  if (b.amounts_hidden) return tr('Montant réservé aux responsables et pilotes')
  if (b.target === null) return b.baseline === null ? tr('Cible à fixer') : tr('Départ {valueText}, cible à fixer', { valueText: valueText(b.baseline, b.unit) })
  if (b.baseline === null) return tr('Cible {valueText}', { valueText: valueText(b.target, b.unit) })
  return `${valueText(b.baseline, null)} → ${valueText(b.target, b.unit)}`
}

export type BenefitState = 'reached' | 'missed' | 'pending' | 'unknown'

/** Où en est le bénéfice : atteint, pas atteint, à mesurer, ou sans cible pour en juger. */
export function benefitState(b: Pick<Benefit, 'reached' | 'actual' | 'target'>): BenefitState {
  if (b.reached === true) return 'reached'
  if (b.reached === false) return 'missed'
  if (b.actual === null) return 'pending'
  return 'unknown'
}

export const stateLabel: Record<BenefitState, string> = {
  reached: tr('Atteint'),
  missed: tr('Pas encore atteint'),
  pending: tr('À mesurer'),
  unknown: tr('Mesuré, sans cible'),
}

export const stateTone: Record<BenefitState, 'calm' | 'swell' | 'neutral'> = {
  reached: 'calm',
  missed: 'swell',
  pending: 'neutral',
  unknown: 'neutral',
}

/** Champ numérique saisi : vide → null ; « 6 000,5 » → 6000.5 ; invalide → undefined. */
export function parseNumber(text: string): number | null | undefined {
  const clean = text.replace(/[\s  ]/g, '').replace(',', '.')
  if (!clean) return null
  const n = Number(clean)
  return Number.isFinite(n) ? n : undefined
}

/** Nature d'un bénéfice (lot RB, rc.21) : le retour en euros ne se calcule que pour le financier. */
export const natureLabel: Record<BenefitNature, string> = {
  financial: tr('Financier'),
  functional: tr('Fonctionnel'),
  quality: tr('Qualité de service'),
  compliance: tr('Conformité'),
  risk: tr('Risque évité'),
  satisfaction: tr('Satisfaction'),
  other: tr('Autre'),
}

export interface BenefitDraft {
  label: string
  indicator: string
  unit: string
  baseline: string
  target: string
  target_date: string
  nature: BenefitNature | ''
  /** Gain par an et durée, pour un bénéfice financier */
  annual_value: string
  value_years: string
}

export const emptyDraft: BenefitDraft = { label: '', indicator: '', unit: '', baseline: '', target: '', target_date: '', nature: '', annual_value: '', value_years: '' }

export function draftOf(b: Benefit): BenefitDraft {
  const n = (v: number | null) => (v === null ? '' : String(v).replace('.', ','))
  return {
    label: b.label,
    indicator: b.indicator ?? '',
    unit: b.unit ?? '',
    baseline: n(b.baseline),
    target: n(b.target),
    target_date: b.target_date ?? '',
    nature: b.nature ?? '',
    annual_value: n(b.annual_value ?? null),
    value_years: b.value_years ? String(b.value_years) : '',
  }
}

/** Le brouillon devient un envoi ; `null` si un champ est invalide (libellé trop court, nombre illisible). */
export function inputOf(d: BenefitDraft, withAmounts = true): BenefitInput | null {
  const label = d.label.trim()
  if (label.length < 2) return null
  const baseline = parseNumber(d.baseline)
  const target = parseNumber(d.target)
  if (baseline === undefined || target === undefined) return null
  const annual = parseNumber(d.annual_value)
  const years = d.value_years.trim() ? Number(d.value_years) : null
  if (annual === undefined || (annual !== null && annual < 0)) return null
  if (years !== null && !(Number.isInteger(years) && years >= 1 && years <= 30)) return null
  const body: BenefitInput = {
    label,
    indicator: d.indicator.trim() || null,
    unit: d.unit.trim() || null,
    target_date: d.target_date || null,
    nature: d.nature || null,
  }
  if (withAmounts) {
    const financial = d.nature === 'financial'
    Object.assign(body, { baseline, target, annual_value: financial ? annual : null, value_years: financial ? years : null })
  }
  return body
}

/** Phrase du tableau de bord : « 1 projet clos sur 3 a ses bénéfices mesurés · 1 sur 2 atteints ». */
export function summarySentence(s: BenefitsSummary): string {
  if (!s.closed) return tr('Aucun projet clos pour l’instant.')
  const closed = tr('{closed} projet{v} clos', { closed: s.closed, v: s.closed > 1 ? 's' : '' })
  if (!s.with_benefits) return tr('{closed}, sans bénéfice attendu déclaré.', { closed })
  const measured = tr('{measured_projects} sur {with_benefits} avec des bénéfices mesurés', { measured_projects: s.measured_projects, with_benefits: s.with_benefits })
  const reached = s.benefits_measured ? tr(' · {benefits_reached} bénéfice{v} atteint{v2} sur {benefits_measured} mesuré{v3}', { benefits_reached: s.benefits_reached, v: s.benefits_reached > 1 ? 's' : '', v2: s.benefits_reached > 1 ? 's' : '', benefits_measured: s.benefits_measured, v3: s.benefits_measured > 1 ? 's' : '' }) : ''
  return `${closed} : ${measured}${reached}.`
}

export interface ResultDraft {
  actual: string
  measured_on: string
  comment: string
  /** Gain mesuré par an (bénéfice financier) */
  annual_value_actual: string
}

export function resultDraftOf(b: Benefit | null): ResultDraft {
  return {
    actual: b?.actual === null || b?.actual === undefined ? '' : String(b.actual).replace('.', ','),
    measured_on: b?.measured_on ?? '',
    comment: b?.comment ?? '',
    annual_value_actual: b?.annual_value_actual === null || b?.annual_value_actual === undefined ? '' : String(b.annual_value_actual).replace('.', ','),
  }
}

/**
 * Le résultat saisi devient un envoi : seuls les champs changés partent (un montant masqué ne
 * part jamais) ; `null` si la valeur obtenue est illisible.
 */
export function resultPatchOf(d: ResultDraft, b: Benefit | null, withAmounts = true): BenefitPatch | null {
  const actual = parseNumber(d.actual)
  if (actual === undefined) return null
  const gain = parseNumber(d.annual_value_actual)
  if (gain === undefined || (gain !== null && gain < 0)) return null
  const patch: BenefitPatch = {}
  if (withAmounts && actual !== (b?.actual ?? null)) patch.actual = actual
  if (withAmounts && gain !== (b?.annual_value_actual ?? null)) patch.annual_value_actual = gain
  const measured = d.measured_on || null
  if (measured !== (b?.measured_on ?? null)) patch.measured_on = measured
  const comment = d.comment.trim() || null
  if (comment !== (b?.comment ?? null)) patch.comment = comment
  return patch
}

/** Le bilan est-il écrit ? Au moins « livré » ou « adopté » renseigné. */
export function outcomeWritten(o: Outcome): boolean {
  return o.delivered !== null || o.adopted !== null
}

/** « Livré : oui · Adopté : trop tôt pour le dire » ; vide si rien n'est dit. */
export function outcomeText(o: Outcome): string {
  const parts: string[] = []
  if (o.delivered) parts.push(tr('Livré : {toLowerCase}', { toLowerCase: deliveryLabel[o.delivered].toLowerCase() }))
  if (o.adopted) parts.push(tr('Adopté : {toLowerCase}', { toLowerCase: adoptionLabel[o.adopted].toLowerCase() }))
  return parts.join(' · ')
}

/** Retour sur investissement en clair : « ROI prévu : +100 % · retour en 2,5 ans ». */
export function ratioText(ratio: number | null | undefined): string | null {
  if (ratio === null || ratio === undefined) return null
  const pct = Math.round(ratio * 100)
  return `${pct > 0 ? '+' : ''}${percentText(pct)}`
}

/** Délai de retour en clair ; aucun délai : le cumul des flux ne couvre pas le coût sur la
 * période (1.1.6, revue externe du 15/12). À n'appeler que si le coût est connu. */
export function paybackText(years: number | null | undefined): string {
  const y = yearsText(years)
  return y ? tr('rentabilisé en {years}', { years: y }) : tr('non atteint sur la période')
}

export function yearsText(years: number | null | undefined): string | null {
  if (years === null || years === undefined) return null
  const v = Math.round(years * 10) / 10
  return tr('{n} an{v}', { n: String(v).replace('.', lang() === 'en' ? '.' : ','), v: v >= 2 ? 's' : '' })
}


/** Un taux en clair : 0,0793 → « 7,9 % » (TRI, taux d'actualisation). */
export function rateText(rate: number | null | undefined): string | null {
  if (rate === null || rate === undefined) return null
  const v = Math.round(rate * 1000) / 10
  return percentText(String(v).replace('.', lang() === 'en' ? '.' : ','))
}

/**
 * Explication de chaque chiffre du retour (rc.21.1, lot SH) : d'où il vient, en une phrase,
 * avec les valeurs du projet. `money` met un montant en forme.
 */
export function roiExplanations(
  r: { annual_gain: number | null; running_cost: number | null; net_annual_gain: number | null; cost_planned: number | null; discount_rate: number | null; cash_flows: number[] | null; npv: number | null; irr: number | null },
  money: (n: number) => string,
): { label: string; text: string }[] {
  const out: { label: string; text: string }[] = []
  if (r.running_cost && r.annual_gain != null && r.net_annual_gain != null) {
    out.push({ label: tr('Gain net'), text: tr('Gain annuel {gain} moins le coût de fonctionnement {running} (maintenance et licences) : {net} par an.', { gain: money(r.annual_gain), running: money(r.running_cost), net: money(r.net_annual_gain) }) })
  }
  if (r.cash_flows && r.cash_flows.length > 1) {
    out.push({ label: tr('Flux'), text: tr('Année 0 : le coût du projet, en négatif. Années 1 à {last} : les gains de l’année, moins le fonctionnement ; un gain s’arrête à la fin de sa durée.', { last: r.cash_flows.length - 1 }) })
  }
  if (r.npv != null && r.discount_rate != null) {
    out.push({ label: tr('VAN'), text: tr('Somme des flux, chacun divisé par (1 + {rate}) puissance son année : ce que le projet rapporte en euros d’aujourd’hui. Positive, il rapporte plus qu’un placement à {rate}.', { rate: rateText(r.discount_rate) ?? '' }) })
  }
  if (r.cash_flows && r.cash_flows.length > 1) {
    out.push({ label: tr('TRI'), text: r.irr != null ? tr('Le taux pour lequel la VAN vaut zéro : {irr}. Au-dessus du taux d’actualisation, le projet crée de la valeur.', { irr: rateText(r.irr) ?? '' }) : tr('Aucun : les flux ne changent pas de signe (gains nuls, ou toujours inférieurs au fonctionnement).') })
  }
  return out
}
