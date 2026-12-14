import { describe, expect, it } from 'vitest'

import type { Risk } from '../api'
import {
  countsByCell,
  countsByZone,
  filtered,
  grid,
  inCell,
  moved,
  NO_FILTER,
  placeSentence,
  riskTone,
  risksToHandle,
  zoneOf,
} from './risks'

const risk = (over: Partial<Risk>): Risk => ({
  id: 'r',
  label: 'Risque',
  severity: 'medium',
  action: null,
  due_date: null,
  closed: false,
  probability: 3,
  impact: 2,
  criticality: 6,
  zone: 'moderate',
  residual_probability: null,
  residual_impact: null,
  residual_criticality: null,
  residual_zone: null,
  owner: null,
  category: null,
  strategy: null,
  state: 'identified',
  ...over,
})

describe('Risques : échelle 4 × 4', () => {
  it('range la criticité en quatre zones, comme l’API', () => {
    expect([1, 3, 4, 8, 9, 11, 12, 16].map(zoneOf)).toEqual(['low', 'low', 'moderate', 'moderate', 'high', 'high', 'critical', 'critical'])
    expect(placeSentence(3, 3)).toBe('Probable × Important : criticité 9, forte')
  })

  it('dessine seize cases, probabilité forte en haut, impact fort à droite', () => {
    const cells = grid()
    expect(cells).toHaveLength(16)
    expect(cells[0]).toEqual({ probability: 4, impact: 1 })
    expect(cells[15]).toEqual({ probability: 1, impact: 4 })
  })

  it('déplace au clavier sans sortir de la grille', () => {
    expect(moved({ probability: 2, impact: 2 }, 'ArrowUp')).toEqual({ probability: 3, impact: 2 })
    expect(moved({ probability: 2, impact: 2 }, 'ArrowRight')).toEqual({ probability: 2, impact: 3 })
    expect(moved({ probability: 4, impact: 4 }, 'ArrowUp')).toBeNull()
    expect(moved({ probability: 1, impact: 1 }, 'ArrowLeft')).toBeNull()
    expect(moved({ probability: 2, impact: 2 }, 'Enter')).toBeNull()
  })

  it('filtre la liste par case, zone et catégorie ; les clos à part', () => {
    const risks = [
      risk({ id: 'a', probability: 3, impact: 4, criticality: 12, zone: 'critical', category: 'legal' }),
      risk({ id: 'b' }),
      risk({ id: 'c', closed: true }),
    ]
    expect(filtered(risks, NO_FILTER).map((r) => r.id)).toEqual(['a', 'b'])
    expect(filtered(risks, { ...NO_FILTER, closed: true }).map((r) => r.id)).toEqual(['a', 'b', 'c'])
    expect(filtered(risks, { ...NO_FILTER, cell: { probability: 3, impact: 2 } }).map((r) => r.id)).toEqual(['b'])
    expect(filtered(risks, { ...NO_FILTER, zone: 'critical' }).map((r) => r.id)).toEqual(['a'])
    expect(filtered(risks, { ...NO_FILTER, category: 'legal' }).map((r) => r.id)).toEqual(['a'])
    expect(countsByCell(risks).get('P3 × I2')?.length).toBe(1)
    expect(countsByZone(risks.filter((r) => !r.closed))).toEqual({ low: 0, moderate: 1, high: 0, critical: 1 })
    expect(countsByZone([{ zone: 'high', count: 3 }]).high).toBe(3)
  })

  it('À traiter : critiques ouverts et actions échues', () => {
    const risks = [
      risk({ id: 'c', criticality: 12, zone: 'critical' }),
      risk({ id: 'o', due_date: '2026-10-01' }),
      risk({ id: 'f', due_date: '2026-12-01' }),
      risk({ id: 'x', criticality: 16, zone: 'critical', closed: true }),
    ]
    expect(risksToHandle(risks, '2026-10-30').map((x) => [x.risk.id, x.why])).toEqual([
      ['c', 'critical'],
      ['o', 'overdue'],
    ])
  })

  it('portefeuille : la case liste ses risques ; Spot reste neutre sans droit', () => {
    const rows = [{ id: 'a', probability: 3, impact: 4 }, { id: 'b', probability: 1, impact: 1 }] as never[]
    expect(inCell(rows, { probability: 3, impact: 4 })).toHaveLength(1)
    expect(inCell(rows, null)).toHaveLength(2)
    expect(riskTone(null)).toBe('neutral')
    expect(riskTone(0)).toBe('calm')
    expect(riskTone(6)).toBe('swell')
    expect(riskTone(12)).toBe('rough')
  })
})
