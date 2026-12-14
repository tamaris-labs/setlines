import { describe, expect, it } from 'vitest'

import type { CrossRisk } from '../api'
import { crossRisksFor } from './risks'

const risk = (id: string, scope: 'direction' | 'portfolio', target_id: string, criticality: number, closed = false) =>
  ({ id, label: id, scope, target_id, criticality, closed }) as unknown as CrossRisk

describe('Spot : risques transverses du niveau affiché', () => {
  const units = [
    { id: 'dst', parent_id: null },
    { id: 'bat', parent_id: 'dst' },
    { id: 'dsi', parent_id: null },
  ]
  const risks = [risk('fournisseur', 'direction', 'dst', 6), risk('numerique', 'portfolio', 'pf-num', 12), risk('clos', 'direction', 'dsi', 16, true)]

  it('à la racine, tous les risques ouverts, du plus critique', () => {
    expect(crossRisksFor(risks, [], units, true).map((r) => r.id)).toEqual(['numerique', 'fournisseur'])
  })

  it('plus bas, ceux d’une direction au-dessus des projets ou de leur portefeuille', () => {
    const leaves = [{ portfolio_id: null, org_unit_id: 'bat' }]
    expect(crossRisksFor(risks, leaves, units, false).map((r) => r.id)).toEqual(['fournisseur'])
    const num = [{ portfolio_id: 'pf-num', org_unit_id: 'dsi' }]
    expect(crossRisksFor(risks, num, units, false).map((r) => r.id)).toEqual(['numerique'])
  })
})
