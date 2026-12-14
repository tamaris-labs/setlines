import { describe, expect, it } from 'vitest'

import type { Criterion, RequestDetail, RequestRow } from '../api'
import { explainScore, filterQueue, nextStatuses, peakCandidate, scoreOf, sortQueue, unsavedWarning } from './lineup'

const crit = (id: string, weight: number, active = true): Criterion => ({ id, name: id, description: null, weight, active })
const criteria = [crit('valeur', 3), crit('urgence', 3), crit('alignement', 2), crit('risque', 2), crit('facilite', 1)]

const row = (n: number, over: Partial<RequestRow> = {}): RequestRow => ({
  id: `r${n}`,
  number: n,
  title: `Demande ${n}`,
  requester_name: 'Nadia Haddad',
  mine: false,
  org_unit: null,
  portfolio: null,
  type: null,
  theme: null,
  urgency: 'normal',
  desired_date: null,
  status: 'review',
  score: null,
  scored: 0,
  estimate_budget: null,
  project_id: null,
  created_at: `2026-10-0${n}T10:00:00Z`,
  updated_at: `2026-10-0${n}T10:00:00Z`,
  can_instruct: true,
  ...over,
})

describe('score', () => {
  it('reprend la règle du serveur', () => {
    const notes = { valeur: 3, urgence: 5, alignement: 3, risque: 5, facilite: 4 }
    expect(scoreOf(notes, criteria)).toBe(80) // 44 / 55
    expect(scoreOf({}, criteria)).toBeNull()
    expect(scoreOf({ valeur: 4 }, criteria)).toBe(80) // seuls les critères notés comptent
    expect(scoreOf({ valeur: 5 }, [crit('valeur', 3, false)])).toBeNull()
  })

  it('dit ce que chaque critère apporte et ce qu’il lui manque', () => {
    const parts = explainScore({ valeur: 5, urgence: 0 }, criteria)
    expect(parts.map((p) => Math.round(p.points))).toEqual([50, 0, 0, 0, 0])
    expect(Math.round(parts[1].missed)).toBe(50)
    expect(parts[2].value).toBeNull()
    expect(parts.reduce((s, p) => s + p.points, 0)).toBeCloseTo(scoreOf({ valeur: 5, urgence: 0 }, criteria) ?? 0)
  })
})

describe('file', () => {
  it('trie ce qui est à traiter par score, urgence puis ancienneté', () => {
    const rows = [
      row(1, { score: 40 }),
      row(2, { status: 'accepted', score: 90 }),
      row(3, { score: null, urgency: 'critical' }),
      row(4, { score: 75 }),
      row(5, { score: null, urgency: 'low' }),
      row(6, { score: 40, urgency: 'high' }),
    ]
    expect(sortQueue(rows).map((r) => r.number)).toEqual([4, 6, 1, 3, 5, 2])
  })

  it('range les notations provisoires après les complètes (arbitrage A3)', () => {
    const rows = [row(1, { score: 100, scored: 1 }), row(2, { score: 80, scored: 5 }), row(3, { score: null, scored: 0 }), row(4, { score: 60, scored: 5 })]
    expect(sortQueue(rows, 5).map((r) => r.number)).toEqual([2, 4, 1, 3])
  })

  it('filtre par onglet et par texte', () => {
    const rows = [row(1, { mine: true, can_instruct: false }), row(2, { status: 'rejected' }), row(3, { title: 'Climatisation' })]
    expect(filterQueue(rows, 'todo').map((r) => r.number)).toEqual([1, 3])
    expect(filterQueue(rows, 'mine').map((r) => r.number)).toEqual([1])
    expect(filterQueue(rows, 'decided').map((r) => r.number)).toEqual([2])
    expect(filterQueue(rows, 'all', 'clim').map((r) => r.number)).toEqual([3])
    expect(filterQueue(rows, 'all', 'd-2').map((r) => r.number)).toEqual([2])
  })
})

describe('décisions', () => {
  it('propose les statuts suivants', () => {
    expect(nextStatuses({ status: 'submitted', project_id: null })).toEqual(['review', 'rejected'])
    expect(nextStatuses({ status: 'arbitration', project_id: null })).toContain('accepted')
    expect(nextStatuses({ status: 'accepted', project_id: 'p' })).toEqual([])
    expect(nextStatuses({ status: 'withdrawn', project_id: null })).toEqual([])
  })

  it('prépare un projet candidat pour Peak quand l’estimation est complète', () => {
    const base = { ...row(2), need: '', benefits: null, decision_note: null, scores: {}, events: [], can_edit: true, can_withdraw: false, can_create_project: false }
    const r: RequestDetail = { ...base, estimate_team: null, estimate_days_per_month: 8, estimate_months: 4 }
    expect(peakCandidate(r, 5)).toBeNull()
    const full = { ...r, estimate_team: { id: 't', name: 'Infrastructure' }, desired_date: '2027-03-01' }
    expect(peakCandidate(full, 5)).toEqual({
      key: 'D-2',
      name: 'D-2 · Demande 2',
      team_id: 't',
      days_per_month: 8,
      months: 4,
      start: '2027-03-01',
      rank: 5,
      budget: null,
    })
    // Budget estimé repris de la demande (0.5.1, P14)
    expect(peakCandidate({ ...full, estimate_budget: 95000 }, 5)?.budget).toBe(95000)
  })
})

describe('décision avec des saisies non enregistrées (audit 0.1.18, DSI A1)', () => {
  it('rien à dire quand tout est enregistré', () => {
    expect(unsavedWarning([])).toBeNull()
  })
  it('nomme la notation et l’estimation en attente', () => {
    expect(unsavedWarning(['scores', 'estimate'])).toBe('Enregistrez d’abord la notation et l’estimation : la décision ne reprend que ce qui est enregistré.')
    expect(unsavedWarning(['estimate'])).toContain('l’estimation')
  })
})
