import { describe, expect, it } from 'vitest'

import type { ProjectDetail } from '../api'
import { projectSheet } from './projectSheet'

const base = {
  name: 'Groupe scolaire Sud',
  objective: 'Ouvrir  dix classes\nà la rentrée',
  manager: 'Julie Bernard',
  start_date: '2026-01-05',
  end_date: '2027-06-28',
  children: [],
  access: { can_see_amounts: true, can_see_risks: true },
  weather_history: [{ id: 'w', weather: 'swell', comment: 'Permis déposé', author: 'Julie', created_at: '2026-11-10T09:00:00Z' }],
  milestones: [
    { id: 'a', name: 'Permis', planned_date: '2026-12-01', due_date: '2026-12-15', protected: true, done: false, late: true, kind: 'milestone' },
    { id: 'b', name: 'Fait', planned_date: '2026-02-01', due_date: '2026-02-01', protected: false, done: true, late: false, kind: 'milestone' },
  ],
  risks: [
    { id: 'r1', label: 'Retard du permis', action: 'Relancer', closed: false, criticality: 12 },
    { id: 'r2', label: 'Clos', action: null, closed: true, criticality: 20 },
  ],
} as unknown as ProjectDetail

const opts = { today: '2026-11-15', progress: 42, weather: 'swell' as const, planned: 1_200_000, committed: 300_000, spent: 100_000 }

describe('projectSheet', () => {
  it('commence par la phrase d’état, puis jalons, budget et risques ouverts', () => {
    const s = projectSheet(base, { ...opts, forecastEnd: '2027-08-02', slipDays: 35 })
    expect(s.split('\n')[0]).toContain('Groupe scolaire Sud : houle, 42 % réalisé')
    expect(s).toContain('Ouvrir dix classes à la rentrée')
    expect(s).toContain('Permis déposé')
    expect(s).toContain('(+35 j)')
    expect(s).toMatch(/Permis, date due .*menacé/)
    expect(s).not.toContain('Fait')
    expect(s).toContain('## Budget')
    expect(s).toContain('Retard du permis — parade : Relancer')
    expect(s).not.toContain('Clos')
  })

  it('ne montre ni montants ni risques à qui ne les voit pas', () => {
    const reader = { ...base, access: { can_see_amounts: false, can_see_risks: false } } as unknown as ProjectDetail
    const s = projectSheet(reader, opts)
    expect(s).not.toContain('## Budget')
    expect(s).not.toContain('Risques majeurs')
    expect(s).not.toContain('€')
  })
})
