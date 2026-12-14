import { describe, expect, it } from 'vitest'

import type { Budget, OrderItem } from '../api'
import { eurosExact } from './format'
import { budgetLead, byYear, orderRows, pct, toInvoice } from './budget'

const order = (over: Partial<OrderItem> = {}): OrderItem => ({
  id: 'o',
  number: 'BC-1',
  label: 'Migration',
  amount: 100,
  ordered_on: '2027-01-10',
  status: 'ordered',
  budget_line_id: 'l1',
  company: { id: 'c', name: 'Hexa' },
  contract: null,
  invoiced: 40,
  committed: 100,
  invoices: [],
  ...over,
})

describe('budget', () => {
  it('regroupe par exercice', () => {
    const blocks = byYear([
      { fiscal_year: 2028, section: 'investment', planned: 10, committed: 0, spent: 0, available: 10 },
      { fiscal_year: 2027, section: 'investment', planned: 100, committed: 60, spent: 20, available: 40 },
      { fiscal_year: 2027, section: 'operating', planned: 50, committed: 50, spent: 50, available: 0 },
    ])
    expect(blocks.map((b) => b.year)).toEqual([2027, 2028])
    expect(blocks[0].total).toEqual({ planned: 150, committed: 110, spent: 70, paid: 0, available: 40 })
    expect(pct(110, 150)).toBe(73)
    expect(pct(1, 0)).toBe(0)
  })

  it('calcule le reste à facturer', () => {
    expect(toInvoice(order())).toBe(60)
    expect(toInvoice(order({ status: 'closed' }))).toBe(0)
  })

  it('exporte une ligne par facture', () => {
    const b = {
      unit: 'TTC',
      labels: { investment: 'Investissement', operating: 'Fonctionnement', unassigned: 'Non affecté' },
      lines: [{ id: 'l1', section: 'investment', fiscal_year: 2027, label: 'X', amount: 1, committed: 0 }],
      orders: [
        order({ invoices: [{ id: 'i', number: 'F1', amount: 40, invoice_date: '2027-02-01', paid_on: null }] }),
        order({ id: 'o2', number: 'BC-2', budget_line_id: null }),
      ],
    } as unknown as Budget
    const rows = orderRows(b)
    expect(rows[0][7]).toBe('Montant commandé (€ TTC)')
    expect(rows[1]).toEqual(['BC-1', 'Migration', 'Hexa', '', 'Investissement', 2027, 'Engagée', 100, 'F1', '2027-02-01', 40, ''])
    expect(rows[2][4]).toBe('Non affecté')
    expect(eurosExact(180000).replace(/\s/g, ' ')).toBe('180 000,00 €')
  })

  it('exporte l’exercice de l’engagement et le montant commandé une seule fois (0.5.0)', () => {
    const invoice = (id: string, amount: number) => ({ id, number: id, amount, invoice_date: '2028-02-01', paid_on: null })
    const b = {
      unit: 'TTC',
      labels: { investment: 'Investissement', operating: 'Fonctionnement', unassigned: 'Non affecté' },
      lines: [],
      orders: [order({ fiscal_year: 2026, invoices: [invoice('F1', 40), invoice('F2', 60)] })],
    } as unknown as Budget
    const [, first, second] = orderRows(b)
    expect(first[5]).toBe(2026)
    expect([first[7], second[7]]).toEqual([100, null])
  })
})

describe('budgetLead', () => {
  const text = (b: { planned: number; committed: number; spent: number }) => budgetLead(b).map((p) => p.text).join(' ')
  it('dit l’engagé, le facturé et le reste', () => {
    expect(text({ planned: 260000, committed: 170000, spent: 125000 })).toBe('170 k€ engagés sur 260 k€ prévus (65 %), dont 125 k€ facturés. Reste 90 k€ à engager.')
  })
  it('signale un dépassement en rouge', () => {
    const parts = budgetLead({ planned: 100000, committed: 120000, spent: 0 })
    expect(parts[1]).toEqual({ text: 'Dépassement de 20 k€.', tone: 'rough' })
  })
  it('ne parle pas de facturé quand il n’y en a pas', () => {
    expect(text({ planned: 100000, committed: 100000, spent: 0 })).toBe('100 k€ engagés sur 100 k€ prévus (100 %). Tout le budget est engagé.')
  })
  it('reste sobre sans budget', () => {
    expect(text({ planned: 0, committed: 0, spent: 0 })).toBe('Aucun budget prévu pour l’instant.')
    expect(budgetLead({ planned: 0, committed: 5000, spent: 0 })[1].tone).toBe('rough')
  })
})
