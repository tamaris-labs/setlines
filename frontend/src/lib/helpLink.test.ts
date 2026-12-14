import { describe, expect, it } from 'vitest'

import { helpHref } from './helpLink'

describe('lien d’aide de chaque écran', () => {
  it('mène à l’article de l’écran', () => {
    expect(helpHref('peak')).toBe('#/aide?article=peak')
    expect(helpHref('teams')).toBe('#/aide?article=equipes')
    expect(helpHref('project-board')).toBe('#/aide?article=kanban')
  })

  it('couvre tous les onglets d’un projet', () => {
    for (const page of ['project', 'project-lots', 'project-plan', 'project-board', 'project-agile'] as const) {
      expect(helpHref(page)).not.toBeNull()
    }
  })

  it('n’en propose pas sur l’aide elle-même ni sur un écran sans article', () => {
    expect(helpHref('help')).toBeNull()
    expect(helpHref('platform')).toBeNull()
  })
})
