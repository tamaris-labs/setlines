/**
 * Budget et achats (V1) : regroupements et libellés de l'écran budget. Module pur.
 * Secteur public : investissement et fonctionnement, montants TTC ; privé : CAPEX et OPEX, HT.
 */
import type { Budget, BudgetRow, ContractItem, OrderItem, OrderStatus } from '../api'
import { euros } from './format'
import { tr } from './i18n'

export const statusLabel: Record<OrderStatus, string> = { ordered: tr('Engagée'), closed: tr('Soldée'), cancelled: tr('Annulée') }
export const contractStateLabel: Record<ContractItem['state'], string> = {
  open: tr('Disponible'),
  near: tr('Bientôt atteint'),
  reached: tr('Maximum atteint'),
}

export interface YearBlock {
  year: number
  rows: BudgetRow[]
  total: Omit<BudgetRow, 'fiscal_year' | 'section'>
}

/** Une ligne par exercice, avec ses sections et son total. */
export function byYear(rows: BudgetRow[]): YearBlock[] {
  const years = [...new Set(rows.map((r) => r.fiscal_year))].sort((a, b) => a - b)
  return years.map((year) => {
    const mine = rows.filter((r) => r.fiscal_year === year)
    const sum = (k: 'planned' | 'committed' | 'spent' | 'paid' | 'available') => Math.round(mine.reduce((s, r) => s + (r[k] ?? 0), 0) * 100) / 100
    return { year, rows: mine, total: { planned: sum('planned'), committed: sum('committed'), spent: sum('spent'), paid: sum('paid'), available: sum('available') } }
  })
}

/**
 * Le réalisé est le facturé : toutes les factures enregistrées, payées ou non. Même définition
 * sur la vitrine, la fiche, les synthèses et la documentation ; un « payé » serait un autre chiffre.
 */
export const SPENT_HINT = tr('Factures enregistrées, payées ou non')

export const pct = (part: number, whole: number) => (whole > 0 ? Math.round((part / whole) * 100) : 0)

/** Ce qu'il reste à facturer sur une commande engagée. */
export const toInvoice = (o: OrderItem) => (o.status === 'ordered' ? Math.max(0, Math.round((o.amount - o.invoiced) * 100) / 100) : 0)

/**
 * Export tableur : une ligne par facture, ou par commande sans facture. L'exercice est celui de
 * l'engagement (0.5.0), et le montant commandé n'est porté qu'une fois, sur la première ligne de
 * la commande : additionner la colonne ne le compte pas autant de fois qu'il y a de factures.
 */
export function orderRows(b: Budget): (string | number | null)[][] {
  const head = [tr('Commande'), tr('Objet'), tr('Fournisseur'), tr('Marché'), tr('Section'), tr('Exercice'), tr('Statut'), tr('Montant commandé (€ {unit})', { unit: b.unit }), tr('Facture'), tr('Date de facture'), tr('Montant facturé (€ {unit})', { unit: b.unit }), tr('Payée le')]
  const lines = new Map(b.lines.map((l) => [l.id, l]))
  const out: (string | number | null)[][] = [head]
  for (const o of b.orders) {
    const line = o.budget_line_id ? lines.get(o.budget_line_id) : undefined
    const base = [o.number, o.label, o.company?.name ?? '', o.contract?.reference ?? '', line ? b.labels[line.section] : b.labels.unassigned, o.fiscal_year ?? Number(o.ordered_on.slice(0, 4)), statusLabel[o.status], o.amount]
    if (!o.invoices.length) out.push([...base, '', '', null, ''])
    o.invoices.forEach((i, n) => out.push([...base.slice(0, -1), n ? null : o.amount, i.number, i.invoice_date, i.amount, i.paid_on ?? '']))
  }
  return out
}

/**
 * Phrase d'état du budget d'un projet (revue du design, 0.1.18) : le verdict avant les tableaux.
 * « 170 k€ engagés sur 260 k€ prévus (65 %), dont 125 k€ facturés. Reste 90 k€ à engager. »
 */
export function budgetLead(b: { planned: number; committed: number; spent: number }): { text: string; tone?: 'rough' }[] {
  const { planned, committed, spent } = b
  if (planned <= 0 && committed <= 0) return [{ text: tr('Aucun budget prévu pour l’instant.') }]
  const billed = spent > 0 ? tr(', dont {spent} facturés', { spent: euros(spent) }) : ''
  if (planned <= 0) return [{ text: `${tr('{committed} engagés', { committed: euros(committed) })}${billed}.` }, { text: tr('Aucun budget prévu en face.'), tone: 'rough' }]
  const first = `${tr('{committed} engagés sur {planned} prévus ({pct} %)', { committed: euros(committed), planned: euros(planned), pct: pct(committed, planned) })}${billed}.`
  if (committed > planned) return [{ text: first }, { text: tr('Dépassement de {over}.', { over: euros(committed - planned) }), tone: 'rough' }]
  if (committed === planned) return [{ text: first }, { text: tr('Tout le budget est engagé.') }]
  return [{ text: first }, { text: tr('Reste {rest} à engager.', { rest: euros(planned - committed) }) }]
}
