/**
 * Atelier de décision, comparaison ligne à ligne (0.3.1, lot 3) : A et B alignés sur les mêmes
 * critères, la meilleure valeur repérée pour être mise en gras. Module pur.
 */
import { locale, tr } from './i18n'
import type { OptionFacts } from './workshop'

export interface CompareRow {
  key: string
  label: string
  a: string
  b: string
  /** L'option qui fait mieux sur cette ligne ; null à égalité */
  best: 'a' | 'b' | null
  /** Une valeur qui pose problème (surcharge, projets non planifiables) : en rouge */
  bad: boolean
}

/** Plus petit est meilleur (`lower`), ou plus grand (`higher`) ; null si les deux se valent. */
export function better(a: number, b: number, prefer: 'lower' | 'higher'): 'a' | 'b' | null {
  if (a === b) return null
  return (prefer === 'lower' ? a < b : a > b) ? 'a' : 'b'
}

/** Les critères de l'atelier : un renfort ou un coût n'apparaissent que si une option en porte. */
export function compareRows(a: OptionFacts, b: OptionFacts): CompareRow[] {
  const plus = (n: number) => (n ? tr('+{n} sem.', { n }) : '0')
  const minus = (n: number) => (n ? tr('−{n} sem.', { n }) : '0')
  const rows: CompareRow[] = [
    { key: 'conflicts', label: tr('Mois d’équipe en surcharge'), a: String(a.conflicts), b: String(b.conflicts), best: better(a.conflicts, b.conflicts, 'lower'), bad: a.conflicts > 0 || b.conflicts > 0 },
    { key: 'shifted', label: tr('Projets décalés'), a: String(a.shifted), b: String(b.shifted), best: better(a.shifted, b.shifted, 'lower'), bad: false },
    { key: 'delay', label: tr('Retard cumulé'), a: plus(a.delayWeeks), b: plus(b.delayWeeks), best: better(a.delayWeeks, b.delayWeeks, 'lower'), bad: a.delayWeeks > 0 || b.delayWeeks > 0 },
    { key: 'gain', label: tr('Gain cumulé'), a: minus(a.gainWeeks), b: minus(b.gainWeeks), best: better(a.gainWeeks, b.gainWeeks, 'higher'), bad: false },
    { key: 'unplannable', label: tr('Non planifiables'), a: String(a.unplannable), b: String(b.unplannable), best: better(a.unplannable, b.unplannable, 'lower'), bad: a.unplannable > 0 || b.unplannable > 0 },
  ]
  if (a.boostDays || b.boostDays)
    rows.push({ key: 'boost', label: tr('Renfort'), a: `${a.boostDays.toLocaleString(locale())} jours`, b: `${b.boostDays.toLocaleString(locale())} jours`, best: better(a.boostDays, b.boostDays, 'lower'), bad: false })
  if (a.boostCost || b.boostCost)
    rows.push({
      key: 'cost',
      label: tr('Coût du renfort'),
      a: `${Math.round(a.boostCost ?? 0).toLocaleString(locale())} €`,
      b: `${Math.round(b.boostCost ?? 0).toLocaleString(locale())} €`,
      best: better(a.boostCost ?? 0, b.boostCost ?? 0, 'lower'),
      bad: false,
    })
  return rows
}
