/** Vues Scrum rangées (§ 12.37, 0.6.5) : on planifie dans « Planification », pas dans « Rapports ». */
import { describe, expect, it } from 'vitest'

import { AGILE_VIEWS, LEGACY, viewOf } from './views'

describe('vues Scrum (§ 12.37)', () => {
  it('l’ancienne adresse des sprints mène à la Planification', () => {
    expect(LEGACY.sprints).toBe('planning')
    expect(viewOf('sprints')).toBe('planning')
  })

  it('les métriques restent dans les Rapports, prêt et fini dans le backlog', () => {
    expect(viewOf('metrics')).toBe('reports')
    expect(viewOf('definitions')).toBe('backlog')
  })

  it('six vues, Planification avant Rapports ; une vue inconnue ouvre le sprint en cours', () => {
    const ids = AGILE_VIEWS.map(([v]) => v)
    expect(ids).toEqual(['sprint', 'backlog', 'planning', 'roadmap', 'reports', 'rituals'])
    expect(viewOf('inconnue')).toBe('sprint')
    expect(viewOf(null)).toBe('sprint')
  })
})
