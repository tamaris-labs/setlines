// @vitest-environment jsdom
// Retours du 30/11 (démo 0.5.4) : #495, le menu reste sur l'entrée ouverte depuis le kanban des
// tâches d'un projet à phases ; #497, seule la section ouverte déplie ses vues.
import { beforeEach, describe, expect, it } from 'vitest'

import type { ProjectDetail } from '../api'
import { projectLocation, unfoldedViews } from './SideNav'

const access = { can_see_amounts: true, vendor_view: false, can_see_risks: true } as ProjectDetail['access']
const project = (over: Partial<ProjectDetail> = {}) =>
  ({ id: 'p1', name: 'Espace SharePoint', method: 'waterfall', children: [], risks: [], access, ...over }) as unknown as ProjectDetail
const where = (route: Parameters<typeof projectLocation>[1], hash = '#/') => {
  window.location.hash = hash
  return projectLocation(project(), route, new Set())
}

beforeEach(() => {
  window.location.hash = '#/'
})

describe('menu du projet à phases (#495)', () => {
  it('depuis le kanban des tâches : les vues du Kanban, pas celles des lots', () => {
    const loc = where({ page: 'project-board', id: 'p1' })
    expect(loc.active).toBe('travail')
    expect(loc.subs?.base).toBe('#/projets/p1/kanban')
    expect(loc.title).toBe('Kanban › Travail')
    // Le lien vers les lots reste proposé
    expect(loc.other).toMatchObject({ href: '#/projets/p1/lots', label: 'Lots' })
  })

  it('depuis les lots : les vues des lots, et le lien vers le Kanban des tâches', () => {
    const loc = where({ page: 'project-lots', id: 'p1' })
    expect(loc.subs?.base).toBe('#/projets/p1/lots')
    expect(loc.title).toBe('Lots › Travail')
    expect(loc.other?.label).toBe('Kanban des tâches')
  })
})

describe('sections dépliées (#497)', () => {
  it('Gouvernance ouverte : Travail · Lots ne déplie rien', () => {
    const loc = where({ page: 'project', id: 'p1' }, '#/projets/p1?onglet=gouvernance')
    expect(loc.active).toBe('gouvernance')
    expect(unfoldedViews('travail', false, loc)).toBeNull()
    expect(unfoldedViews('budget', false, loc)).toBeNull()
  })

  it('Travail ouvert : seul Travail déplie ses vues', () => {
    const loc = where({ page: 'project-lots', id: 'p1' })
    expect(unfoldedViews('travail', false, loc)?.base).toBe('#/projets/p1/lots')
    expect(unfoldedViews('gouvernance', false, loc)).toBeNull()
  })

  it('sur la feuille « Aller à » du téléphone : les vues de chaque section', () => {
    const loc = where({ page: 'project', id: 'p1' }, '#/projets/p1?onglet=gouvernance')
    expect(unfoldedViews('gouvernance', true, loc)?.views.length).toBeGreaterThan(0)
    expect(unfoldedViews('travail', true, loc)?.base).toBe('#/projets/p1/lots')
  })
})
