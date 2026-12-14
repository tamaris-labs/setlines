import { describe, expect, it } from 'vitest'

import type { Project } from '../api'
import { FULL_ACCESS } from './access'
import { childrenInFilter, consolidatedWeather, expectedOfProgramme, filterProjects, fiscalYear, hasProtectedRisk, leaves, projectCount, preparing, totalBudget, totalCommitted, weightedProgress } from './portfolio'

function project(over: Partial<Project>): Project {
  return {
    id: over.name ?? 'p',
    parent_id: null,
    portfolio: { id: 'pf', name: 'Patrimoine', org_unit: { id: 'dst', name: 'Services techniques' } },
    kind: 'project',
    method: 'waterfall',
    status: 'active',
    rank: 1,
    name: 'Projet',
    objective: null,
    manager: null,
    weather: 'calm',
    progress: 0,
    budget_planned: 0,
    budget_committed: 0,
    start_date: '2027-01-01',
    end_date: '2027-12-28',
    protected_milestone_at_risk: false,
    has_plan: false,
    visibility: 'open',
    masked: false,
    access: FULL_ACCESS,
    type_id: 'travaux',
    type_name: 'Travaux',
    themes: [{ id: 'bat', name: 'Bâtiments', is_primary: true }],
    children: [],
    ...over,
  }
}

const programme = project({
  name: 'Rénovation',
  kind: 'program',
  children: [
    project({ name: 'Nord', budget_planned: 700, progress: 60, weather: 'calm' }),
    project({ name: 'Centre', budget_planned: 600, progress: 35, weather: 'swell' }),
    project({ name: 'Sud', budget_planned: 500, progress: 15, weather: 'rough', protected_milestone_at_risk: true }),
  ],
})

describe('consolidation', () => {
  it('additionne et pondère par le budget', () => {
    expect(leaves(programme)).toHaveLength(3)
    expect(totalBudget(programme)).toBe(1800)
    expect(weightedProgress(programme)).toBe(39) // (420 + 210 + 75) / 1800 = 39,2
    expect(hasProtectedRisk(programme)).toBe(true)
  })

  it('applique les seuils de météo du cahier des charges', () => {
    expect(consolidatedWeather(programme)).toBe('rough') // 500 / 1800 = 27,8 %
    const lighter = { ...programme, children: programme.children.map((c) => (c.name === 'Sud' ? { ...c, budget_planned: 250 } : c)) }
    expect(consolidatedWeather(lighter)).toBe('swell') // 250 / 1550 = 16 %
    const calm = { ...programme, children: programme.children.filter((c) => c.name !== 'Sud') }
    expect(consolidatedWeather(calm)).toBe('calm')
  })
})

describe('programme : prévu à date et montants (0.1.18)', () => {
  const programme = project({
    start_date: '2026-01-01',
    end_date: '2029-12-31',
    children: [
      project({ id: 'a', status: 'done', progress: 100, budget_planned: 100, budget_committed: 100, start_date: '2026-01-01', end_date: '2026-06-30' }),
      project({ id: 'b', progress: 40, budget_planned: 300, budget_committed: 90, start_date: '2026-07-01', end_date: '2027-06-30' }),
      project({ id: 'c', status: 'draft', progress: 0, budget_planned: 200, budget_committed: 0, start_date: '2027-01-01', end_date: '2028-12-31' }),
    ],
  })

  it('prévu à date : celui de chaque projet compté, pondéré par le budget, pas le calendrier du programme', () => {
    // Au 31 déc. 2026 : terminé = 100, b à mi-parcours = 50 ; (100×100 + 300×50) / 400
    expect(expectedOfProgramme(programme, '2026-12-31')).toBe(63)
  })

  it('engagé et prévu sur les mêmes projets, la préparation dite à part', () => {
    expect(totalBudget(programme)).toBe(400)
    expect(totalCommitted(programme)).toBe(190)
    expect(preparing(programme)).toEqual({ count: 1, budget: 200 })
  })
})

describe('filterProjects', () => {
  const it2 = project({
    name: 'Portail',
    type_id: 'app',
    weather: 'swell',
    themes: [{ id: 'num', name: 'Numérique', is_primary: true }],
    portfolio: { id: 'num', name: 'Numérique', org_unit: { id: 'dsi', name: 'SI' } },
  })
  const all = [programme, it2]

  it('filtre par direction, thème, type et météo consolidée', () => {
    expect(filterProjects(all, {}).map((p) => p.name)).toEqual(['Rénovation', 'Portail'])
    expect(filterProjects(all, { orgUnitId: 'dsi' }).map((p) => p.name)).toEqual(['Portail'])
    expect(filterProjects(all, { themeId: 'bat' }).map((p) => p.name)).toEqual(['Rénovation'])
    expect(filterProjects(all, { typeId: 'app' }).map((p) => p.name)).toEqual(['Portail'])
    expect(filterProjects(all, { weather: 'rough' }).map((p) => p.name)).toEqual(['Rénovation'])
    expect(filterProjects(all, { orgUnitId: 'dsi', weather: 'rough' })).toEqual([])
  })

  it('garde les projets à dates protégées menacées, sous-projets compris (P12, 0.1.20)', () => {
    const risky = project({ name: 'Menacé', protected_milestone_at_risk: true })
    expect(filterProjects([it2, risky], { atRisk: true }).map((p) => p.name)).toEqual(['Menacé'])
  })

  it('garde les projets engagés au-delà du prévu, sous-projets compris (« #/?budget=depasse »)', () => {
    const over = project({ name: 'Dépassé', budget_planned: 100, budget_committed: 120 })
    const within = project({ name: 'Dans le prévu', budget_planned: 100, budget_committed: 80 })
    const unknown = project({ name: 'Montants masqués', budget_planned: null, budget_committed: null })
    const parent = project({ name: 'Programme', children: [within, over] })
    expect(filterProjects([over, within, unknown, parent], { overBudget: true }).map((p) => p.name)).toEqual(['Dépassé', 'Programme'])
    expect(childrenInFilter(parent, { overBudget: true }).map((p) => p.name)).toEqual(['Dépassé'])
  })

  it('masque les projets archivés, sauf filtre « Archivés » (CL, 0.1.20)', () => {
    const old = project({ name: 'Ancien', status: 'done', archived_at: '2026-11-01T10:00:00Z' })
    expect(filterProjects([it2, old], {}).map((p) => p.name)).toEqual(['Portail'])
    expect(filterProjects([it2, old], { archived: true }).map((p) => p.name)).toEqual(['Portail', 'Ancien'])
  })
})

describe('fiscalYear', () => {
  const today = new Date('2026-10-25')
  it('prend l’année que couvrent le plus de projets', () => {
    const p = (start_date: string | null, end_date: string | null) => ({ start_date, end_date })
    // L'année en cours dès qu'un projet la couvre (rejeu du 18/11)
    expect(fiscalYear([p('2027-01-01', '2027-06-30'), p('2027-03-01', '2028-02-29'), p('2026-09-01', '2026-12-31')], today)).toBe(2026)
    expect(fiscalYear([p('2027-01-01', '2027-06-30'), p('2027-03-01', '2028-02-29')], today)).toBe(2027)
    expect(fiscalYear([p('2025-01-01', '2025-12-31'), p('2025-03-01', null)], today)).toBe(2025)
  })
  it('année en cours sans projet daté', () => {
    expect(fiscalYear([], today)).toBe(2026)
    expect(fiscalYear([{ start_date: null, end_date: null }], today)).toBe(2026)
  })
})

describe('filtre de météo : sous-projets compris (audit 0.1.18, DSI A4)', () => {
  const autonomie = project({
    name: 'Autonomie',
    kind: 'program',
    children: [
      project({ name: 'SharePoint', weather: 'rough', budget_planned: 50 }),
      project({ name: 'Messagerie', weather: 'swell', budget_planned: 400 }),
      project({ name: 'Postes', weather: 'calm', budget_planned: 600 }),
    ],
  })

  it('un programme en houle apparaît sous « Grosse mer » quand l’un de ses projets y est', () => {
    expect(consolidatedWeather(autonomie)).not.toBe('rough')
    expect(filterProjects([autonomie], { weather: 'rough' }).map((p) => p.name)).toEqual(['Autonomie'])
    expect(filterProjects([project({ name: 'Seul', weather: 'calm' })], { weather: 'rough' })).toEqual([])
  })
})

describe('childrenInFilter (retour du 08/12, 0.9.5)', () => {
  it('ne garde que les sous-projets en cause, et tous sans filtre de météo ni de dates menacées', () => {
    expect(childrenInFilter(programme, { weather: 'rough' }).map((p) => p.name)).toEqual(['Sud'])
    expect(childrenInFilter(programme, { atRisk: true }).map((p) => p.name)).toEqual(['Sud'])
    expect(childrenInFilter(programme, { weather: 'calm', atRisk: true })).toEqual([])
    expect(childrenInFilter(programme, { themeId: 'bat' })).toHaveLength(3)
    // Un sous-programme est retenu par l'un de ses projets
    const parent = project({ name: 'Parent', kind: 'program', children: [programme, project({ name: 'Calme' })] })
    expect(childrenInFilter(parent, { weather: 'swell' }).map((p) => p.name)).toEqual(['Rénovation'])
    // Le compte dit autant de projets que la liste en montre
    expect(projectCount([programme], { weather: 'rough' })).toBe(childrenInFilter(programme, { weather: 'rough' }).length)
  })
})

describe('projectCount (rejeu du 18/11 : « Houle », 5 lignes pour 6 projets)', () => {
  it('compte les sous-projets d’un programme qui répondent au filtre', () => {
    const a = project({ name: 'A', weather: 'swell' })
    const b = project({ name: 'B', weather: 'swell' })
    const c = project({ name: 'C', weather: 'calm' })
    const prog = project({ name: 'Programme', kind: 'program', children: [a, b, c] })
    const alone = project({ name: 'Seul', weather: 'swell' })
    const rows = filterProjects([prog, alone], { weather: 'swell' })
    expect(rows).toHaveLength(2)
    expect(projectCount(rows, { weather: 'swell' })).toBe(3)
    expect(projectCount([prog, alone])).toBe(4)
  })
})
