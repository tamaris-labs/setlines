import { describe, expect, it } from 'vitest'

import type { CellOut, IterationOut } from '../api/agile'
import { cellState, incrementEnd, misalignedLabel, phoneIterations, spanLabel, summaryParts } from './scale'
import { projectTabs } from '../components/ProjectTabs'
import type { ProjectDetail } from '../api'

// Incrément 2027-1 de la maquette : cinq itérations de deux semaines, puis innovation et planification
const its: IterationOut[] = [
  { number: 1, start: '2027-01-04', end: '2027-01-17', ip: false, current: false },
  { number: 2, start: '2027-01-18', end: '2027-01-31', ip: false, current: false },
  { number: 3, start: '2027-02-01', end: '2027-02-14', ip: false, current: true },
  { number: 4, start: '2027-02-15', end: '2027-02-28', ip: false, current: false },
  { number: 5, start: '2027-03-01', end: '2027-03-14', ip: false, current: false },
  { number: 6, start: '2027-03-15', end: '2027-03-28', ip: true, current: false },
]
const cell = (iteration: number, over: Partial<CellOut> = {}): CellOut => ({
  iteration,
  sprint_id: `s${iteration}`,
  name: `Sprint ${iteration}`,
  status: 'planned',
  start: its[iteration - 1].start,
  end: its[iteration - 1].end,
  aligned: true,
  ...over,
})

describe('carte d’équipe au téléphone (maquette « Incrément au téléphone »)', () => {
  it('l’itération précédente, celle en cours et la suivante', () => {
    expect(phoneIterations(its, { cells: [1, 2, 3, 4, 5].map((n) => cell(n)) }, '2027-02-03')).toEqual([2, 3, 4])
  })

  it('un sprint non aligné plus loin prend la place de la précédente', () => {
    const cells = [cell(3), cell(4), cell(5, { aligned: false, end: '2027-03-17' })]
    expect(phoneIterations(its, { cells }, '2027-02-03')).toEqual([3, 4, 5])
  })

  it('avant l’incrément, les trois premières ; pendant l’itération commune ou après, les trois dernières', () => {
    expect(phoneIterations(its, { cells: [] }, '2026-12-20')).toEqual([1, 2, 3])
    expect(phoneIterations(its, { cells: [] }, '2027-03-20')).toEqual([3, 4, 5])
    expect(phoneIterations(its, { cells: [] }, '2027-01-05')).toEqual([1, 2, 3])
  })

  it('l’itération d’innovation et planification n’a jamais de carte', () => {
    expect(phoneIterations(its.slice(0, 2).concat(its[5]), { cells: [] }, '2027-01-05')).toEqual([1, 2])
  })
})

describe('libellés de l’incrément', () => {
  it('une cellule dit ses points livrés, en cours, à venir, ou non aligné en alerte', () => {
    expect(cellState(cell(1, { status: 'closed', done_points: 18 }))).toEqual({ text: '18 pts livrés', warn: false })
    expect(cellState(cell(3, { status: 'active' })).text).toBe('en cours')
    expect(cellState(cell(4)).text).toBe('à venir')
    expect(cellState(cell(5, { aligned: false, end: '2027-03-17' }))).toEqual({ text: 'non aligné : finit le 17 mars', warn: true })
    // Un sprint clos ne se recale plus : ses points, sans alerte
    expect(cellState(cell(1, { status: 'closed', done_points: 18, aligned: false }))).toEqual({ text: '18 pts livrés', warn: false })
  })

  it('dates courtes d’une itération, dans un mois ou à cheval', () => {
    expect(spanLabel('2027-01-05', '2027-01-16')).toBe('5–16 janv.')
    expect(spanLabel('2027-01-26', '2027-02-06')).toBe('26 janv. – 6 févr.')
  })

  it('la ligne de synthèse n’additionne que des nombres d’éléments, jamais des points', () => {
    expect(summaryParts({ stories_done: 41, flow_done: 12, active_sprints: 3 }, true)).toEqual(['41 stories et 12 éléments de flux terminés', '3 sprints en cours'])
    expect(summaryParts({ stories_done: 1, flow_done: 0, active_sprints: 1 }, false)).toEqual(['1 story terminée', '1 sprint en cours'])
    expect(misalignedLabel(0)).toBe('')
    expect(misalignedLabel(1)).toBe('1 sprint non aligné')
  })

  it('la fin annoncée de l’incrément suit le serveur (cadence.increment_end)', () => {
    expect(incrementEnd('2027-01-04', 5, 2, true)).toBe('2027-03-28')
    expect(incrementEnd('2027-01-04', 4, 3, false)).toBe('2027-03-28')
  })
})

describe('onglet Incréments', () => {
  const access = { can_see_amounts: true, vendor_view: false, can_see_risks: true } as ProjectDetail['access']
  const programme = (over: Partial<ProjectDetail> = {}) =>
    ({ id: 'p1', kind: 'program', method: 'scrum', children: [{}], risks: [], access, agile_scale: true, ...over }) as unknown as ProjectDetail
  const ids = (p: ProjectDetail, hidden = new Set<string>()) => projectTabs(p, hidden).map((t) => t.id)

  it('seulement pour un programme qui a l’option, module montré, jamais pour un prestataire', () => {
    expect(ids(programme())).toContain('increments')
    expect(projectTabs(programme()).find((t) => t.id === 'increments')?.href).toBe('#/projets/p1?onglet=increments')
    expect(ids(programme({ agile_scale: false }))).not.toContain('increments')
    expect(ids(programme(), new Set(['agile_scale']))).not.toContain('increments')
    expect(ids(programme({ access: { ...access, vendor_view: true } }))).not.toContain('increments')
    expect(ids(programme({ kind: 'project' }))).not.toContain('increments')
  })
})
