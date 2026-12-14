// @vitest-environment jsdom
// #484 : restaurer une suppression (notification ou corbeille) remet l'élément à l'écran sans
// quitter la page, sur le planning, le Kanban et les Lots.
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { act } from 'react'

import { renderScreen, stubApi, stubBrowser, type Rendered } from './renderScreen'
import { plan, project, PROJECT_ID } from './fixtures'
import { ProjectPlanPage } from '../domains/planning/PlanningPage'
import { BoardPage } from '../domains/planning/BoardPage'
import { LotsPage } from '../domains/planning/LotsPage'
import { restoreDeleted } from '../lib/restore'

let shown: Rendered | null = null

const base = {
  '/projects': [project],
  [`/projects/${PROJECT_ID}`]: project,
  [`/projects/${PROJECT_ID}/plan`]: plan,
  '/labels': { labels: [], can_manage: false },
}
const restoredTask = { ...plan.tasks[1], id: 't3', name: 'Recette restaurée', sort_order: 3 }
const afterRestore = {
  ...base,
  [`/projects/${PROJECT_ID}/plan`]: { ...plan, tasks: [...plan.tasks, restoredTask] },
  '/trash/x1/restore': { id: 'x1' },
}

beforeEach(() => {
  vi.spyOn(console, 'error').mockImplementation(() => undefined)
  vi.spyOn(console, 'warn').mockImplementation(() => undefined)
  stubBrowser()
})

afterEach(() => {
  shown?.unmount()
  shown = null
  vi.restoreAllMocks()
})

const screens: [string, () => React.ReactNode, string][] = [
  ['le planning du projet', () => <ProjectPlanPage id={PROJECT_ID} />, `#/projets/${PROJECT_ID}/planning`],
  ['le Kanban', () => <BoardPage id={PROJECT_ID} />, `#/projets/${PROJECT_ID}/kanban`],
  ['les Lots', () => <LotsPage id={PROJECT_ID} />, `#/projets/${PROJECT_ID}/lots`],
]

describe('Restaurer une suppression remet l’élément à l’écran (#484)', () => {
  it.each(screens)('%s', async (_name, screen, hash) => {
    stubApi(base)
    shown = await renderScreen(screen(), hash)
    expect(shown.errors.map((e) => e.stack)).toEqual([])
    expect(shown.container.textContent).toContain('Réalisation')
    expect(shown.container.textContent).not.toContain('Recette restaurée')

    stubApi(afterRestore)
    const client = shown.client
    await act(async () => {
      await restoreDeleted(client, 'x1')
    })
    for (let i = 0; i < 4; i++)
      await act(async () => {
        await new Promise((r) => setTimeout(r, 10))
      })
    expect(shown.container.textContent).toContain('Recette restaurée')
  })
})
