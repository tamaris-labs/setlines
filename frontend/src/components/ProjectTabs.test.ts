import { describe, expect, it } from 'vitest'

import type { ProjectDetail } from '../api'
import { methodLabelOf, projectTabs, splitMobileTabs } from './ProjectTabs'
import { tabFromHash } from '../lib/places'
import { compose, PRESETS } from '../lib/modules'

const access = (over: Partial<ProjectDetail['access']> = {}) =>
  ({ can_see_amounts: true, vendor_view: false, can_see_risks: true, ...over }) as ProjectDetail['access']
const project = (over: Partial<ProjectDetail> = {}) =>
  ({ id: 'p1', method: 'waterfall', children: [], risks: [], access: access(), ...over }) as unknown as ProjectDetail
const ids = (p: ProjectDetail) => projectTabs(p).map((t) => t.id)

describe('pastille de méthode', () => {
  it('un projet simple se dit « Projet simple », pas « Par phases »', () => {
    expect(methodLabelOf({ method: 'waterfall', simple: true })).toBe('Projet simple')
    expect(methodLabelOf({ method: 'waterfall' })).toBe('Par phases')
    expect(methodLabelOf({ method: 'scrum' })).toBe('Scrum')
  })
})

describe('onglets de la fiche projet', () => {
  it('six onglets stables pour un responsable', () => {
    expect(ids(project())).toEqual(['synthese', 'planning', 'travail', 'budget', 'gouvernance', 'echanges'])
  })

  it('le travail suit la méthode', () => {
    expect(projectTabs(project({ method: 'scrum' }))[2]).toMatchObject({ label: 'Travail · Sprints', href: '#/projets/p1/agile' })
    expect(projectTabs(project({ method: 'kanban' }))[2]).toMatchObject({ label: 'Travail · Kanban', href: '#/projets/p1/kanban' })
    expect(projectTabs(project({ method: 'waterfall' }))[2]).toMatchObject({ label: 'Travail · Lots', href: '#/projets/p1/lots' })
  })

  it('prestataire : synthèse, planning, travail et ses fichiers (1.0.4) ; jamais les sprints', () => {
    const vendor = project({ method: 'scrum', access: access({ vendor_view: true }) })
    expect(ids(vendor)).toEqual(['synthese', 'planning', 'travail', 'echanges'])
    expect(projectTabs(vendor).at(-1)?.label).toBe('Fichiers')
    expect(projectTabs(vendor)[2].href).toBe('#/projets/p1/kanban')
  })

  it('sans les montants, pas d’onglet Budget ; un programme a son Budget (0.5.0) mais pas de travail, et son planning est celui de ses projets', () => {
    expect(ids(project({ access: access({ can_see_amounts: false }) }))).not.toContain('budget')
    expect(ids(project({ children: [{} as ProjectDetail['children'][number]] }))).toEqual(['synthese', 'planning', 'budget', 'gouvernance', 'echanges'])
  })

  it('Pilotage seul (lot EA) : la fiche garde synthèse, budget, gouvernance et échanges', () => {
    const hidden = compose(true, false, PRESETS.portefeuille)
    expect(projectTabs(project(), hidden).map((t) => t.id)).toEqual(['synthese', 'budget', 'gouvernance', 'echanges'])
    // Au téléphone, le budget remonte à la place du travail
    expect(splitMobileTabs(projectTabs(project(), hidden)).primary.map((t) => t.id)).toEqual(['synthese', 'budget', 'echanges'])
  })

  it('Paramètres (rc.27) : pour qui modifie le projet ou son équipe, jamais un prestataire', () => {
    expect(ids(project({ access: access({ can_edit: true }) })).at(-1)).toBe('parametres')
    expect(ids(project({ access: access({ can_manage_team: true }) }))).toContain('parametres')
    expect(ids(project())).not.toContain('parametres')
    expect(ids(project({ access: access({ can_edit: true, vendor_view: true }) }))).not.toContain('parametres')
    expect(tabFromHash('parametres')).toBe('parametres')
    expect(tabFromHash('corbeille')).toBe('parametres')
  })

  it('les anciens liens des notifications ouvrent la gouvernance', () => {
    expect(tabFromHash('instances')).toBe('gouvernance')
    expect(tabFromHash('arbitrages')).toBe('gouvernance')
    expect(tabFromHash(null)).toBe('synthese')
  })
})

describe('onglets au téléphone (lot DC, P2.2)', () => {
  const split = (p: ProjectDetail) => {
    const s = splitMobileTabs(projectTabs(p))
    return { primary: s.primary.map((t) => t.id), more: s.more.map((t) => t.id) }
  }

  it('Synthèse · Travail · Échanges, le reste dans « Plus »', () => {
    expect(split(project())).toEqual({ primary: ['synthese', 'travail', 'echanges'], more: ['planning', 'budget', 'gouvernance'] })
  })

  it('un prestataire garde synthèse, travail et ses fichiers (1.0.4) ; le planning dans « Plus »', () => {
    expect(split(project({ access: access({ vendor_view: true }) }))).toEqual({ primary: ['synthese', 'travail', 'echanges'], more: ['planning'] })
  })

  it('un programme (sans travail) remonte son budget ; Planning et gouvernance vont dans « Plus »', () => {
    expect(split(project({ children: [{} as ProjectDetail['children'][number]] }))).toEqual({ primary: ['synthese', 'budget', 'echanges'], more: ['planning', 'gouvernance'] })
  })

  it('Planning d’un programme (0.4.3) : le Gantt de ses projets, mêmes règles que son lien', () => {
    const program = project({ children: [{} as ProjectDetail['children'][number]] })
    expect(projectTabs(program).find((t) => t.id === 'planning')).toMatchObject({ label: 'Planning', href: '#/planning?programme=p1' })
    expect(ids(program).indexOf('planning')).toBe(1)
    expect(projectTabs(program, new Set(['planning_multi'])).map((t) => t.id)).not.toContain('planning')
    expect(projectTabs(program, new Set(), false).map((t) => t.id)).not.toContain('planning')
  })
})
