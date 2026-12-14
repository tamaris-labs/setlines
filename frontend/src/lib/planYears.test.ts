import { describe, expect, it } from 'vitest'

import type { PlanRow, Section } from './plan'
import { yearBlocks } from './planYears'

const row = (id: string, start: string | null, end: string | null): PlanRow => ({
  id, name: id, kind: 'project', href: null, start, end, confidence: 'committed', weather: null, masked: false, atRisk: false,
  manager: null, status: 'active', budget: null, total: null, children: [],
})
const section = (key: Section['key'], rows: PlanRow[]): Section => ({ key, groups: [{ name: 'Axe', rows }], totals: null })

describe('plan pluriannuel au téléphone', () => {
  it('range chaque projet dans l’exercice où il se termine, du plus proche au plus lointain', () => {
    const blocks = yearBlocks([
      section('flagship', [row('a', '2026-03-01', '2028-06-30'), row('b', '2026-01-01', '2027-02-01')]),
      section('structural', [row('c', '2027-01-01', '2027-11-30')]),
    ])
    expect(blocks.map((b) => b.year)).toEqual([2027, 2028])
    expect(blocks[0].rows.map((r) => r.row.id)).toEqual(['b', 'c'])
  })

  it('met les projets sans date dans un dernier bloc', () => {
    const blocks = yearBlocks([section('outside', [row('x', null, null), row('y', '2026-05-01', '2026-09-01')])])
    expect(blocks.map((b) => b.year)).toEqual([2026, null])
  })

  it('se rabat sur la date de début quand la fin manque', () => {
    expect(yearBlocks([section('flagship', [row('z', '2029-02-01', null)])])[0].year).toBe(2029)
  })
})
