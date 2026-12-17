import { describe, expect, it } from 'vitest'

import type { MultiPlan, MultiProject } from '../api/planning'
import type { Project } from '../api/projects'
import { linkPaths, multiRows, scopeFromHash, scopeOptions, scopeParams, visibleSlice, waitsFor, windowAround, worthMulti } from './multiPlan'

const project = (id: string, extra: Partial<MultiProject> = {}): MultiProject => ({
  id,
  name: `Projet ${id}`,
  parent_id: null,
  kind: 'project',
  method: 'waterfall',
  weather: 'calm',
  start_date: '2026-01-01',
  end_date: '2026-06-30',
  progress: 10,
  has_plan: true,
  open: false,
  can_edit: false,
  ...extra,
})

const plan: MultiPlan = {
  start: '2026-01-01',
  end: '2026-12-31',
  projects: [project('a', { code: 'P-1' }), project('b', { start_date: '2026-07-01', end_date: '2026-12-31' }), project('c', { parent_id: 'a', kind: 'subproject' })],
  items: [
    { id: 'pa', code: 'T-1', project_id: 'a', parent_id: null, kind: 'phase', name: 'Phase A', start_date: '2026-01-01', end_date: '2026-03-31', progress: 50, done: false },
    { id: 'ta', project_id: 'a', parent_id: 'pa', kind: 'task', name: 'Tâche A', start_date: '2026-01-01', end_date: '2026-01-31', progress: 100, done: false },
    { id: 'ma', project_id: 'a', parent_id: null, kind: 'milestone', name: 'Jalon A', start_date: '2026-06-30', end_date: '2026-06-30', progress: 0, done: false },
  ],
  links: [
    { predecessor_id: 'a', successor_id: 'b' },
    { predecessor_id: 'a', successor_id: 'caché' },
  ],
}

describe('Gantt multi-projets', () => {
  it('replié : une ligne par projet, sous-projet sous son programme, jalons sur la barre', () => {
    const rows = multiRows(plan, new Set())
    expect(rows.map((r) => [r.id, r.depth])).toEqual([
      ['a', 0],
      ['c', 1],
      ['b', 0],
    ])
    expect(rows[0].milestones.map((m) => m.id)).toEqual(['ma'])
  })

  it('déplié : phases, leurs tâches, puis le hors phase', () => {
    const rows = multiRows(plan, new Set(['a']))
    expect(rows.map((r) => r.id)).toEqual(['a', 'pa', 'ta', 'ma', 'c', 'b'])
    // Projet et phase gardent leur code (règle des codes courts, 1.2.1)
    expect([rows[0].code, rows[1].code]).toEqual(['P-1', 'T-1'])
    expect(rows[0].milestones).toEqual([])
  })

  it('un lien ne se trace que si ses deux projets sont montrés', () => {
    const rows = multiRows(plan, new Set())
    const paths = linkPaths(rows, plan.links, () => 50)
    expect(paths.map((p) => p.key)).toEqual(['a-b'])
    expect(paths[0]).toMatchObject({ fromRow: 0, toRow: 2 })
  })

  it('défilement : seule la tranche visible, avec une marge', () => {
    expect(visibleSlice(5000, 0, 360, 36, 8)).toEqual([0, 18])
    expect(visibleSlice(5000, 36 * 1000, 360, 36, 8)).toEqual([992, 1018])
    expect(visibleSlice(3, 0, 360, 36, 8)).toEqual([0, 3])
  })

  it('fenêtre de six mois de part et d’autre, décalable', () => {
    expect(windowAround('2026-11-26')).toEqual({ start: '2026-05-01', end: '2027-04-30' })
    expect(windowAround('2026-11-26', 1)).toEqual({ start: '2026-11-01', end: '2027-10-31' })
  })

  it('proposée dès trois projets planifiés, liés ou non (0.4.2)', () => {
    expect(worthMulti(plan)).toBe(true)
    expect(worthMulti({ projects: plan.projects })).toBe(true)
    expect(worthMulti({ projects: plan.projects.slice(0, 2) })).toBe(false)
    expect(worthMulti({ projects: [...plan.projects.slice(0, 2), project('d', { has_plan: false })] })).toBe(false)
  })

  it('périmètre d’un programme ou d’un portefeuille (0.4.2, lot 7)', () => {
    expect(scopeFromHash({ programme: 'p1' })).toBe('programme:p1')
    expect(scopeFromHash({ portefeuille: 'f1' })).toBe('portefeuille:f1')
    expect(scopeFromHash({})).toBe('')
    expect(scopeParams('programme:p1')).toEqual({ program_id: 'p1' })
    expect(scopeParams('portefeuille:f1')).toEqual({ portfolio_id: 'f1' })
    expect(scopeParams('')).toEqual({})
    const pf = { id: 'f1', name: 'Numérique', org_unit: null }
    const leaf = (id: string, name: string) => ({ id, name, kind: 'subproject', portfolio: pf, children: [] }) as unknown as Project
    const tree = [{ id: 'p1', name: 'Programme NIS2', kind: 'program', portfolio: pf, children: [leaf('s1', 'A'), leaf('s2', 'B')] }] as unknown as Project[]
    expect(scopeOptions(tree).map((o) => o.id)).toEqual(['', 'programme:p1', 'portefeuille:f1'])
  })
})

describe('waitsFor', () => {
  it('nomme les projets attendus, rien pour un lien vers un projet absent', () => {
    const plan = {
      projects: [{ id: 'a', name: 'A' }, { id: 'b', name: 'B' }] as never,
      links: [{ predecessor_id: 'a', successor_id: 'b' }, { predecessor_id: 'x', successor_id: 'b' }],
    }
    expect(waitsFor(plan, 'b')).toEqual(['A'])
    expect(waitsFor(plan, 'a')).toEqual([])
  })
})
