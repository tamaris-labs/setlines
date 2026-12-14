// @vitest-environment jsdom
// Planning global sans aucun projet planifié (balayages 0.6.7 à 0.8.5) : un état vide qui dit
// pourquoi et renvoie vers un projet ou un import, au lieu d'un sélecteur vide sans explication.
import { afterEach, describe, expect, it } from 'vitest'

import { PlanningPage } from '../domains/planning/PlanningPage'
import { PROJECT_ID, plan, project } from './fixtures'
import { renderScreen, stubApi, stubBrowser, type Rendered } from './renderScreen'

let shown: Rendered | null = null
afterEach(() => {
  shown?.unmount()
  shown = null
})

describe('Planning sans projet planifié', () => {
  it('dit pourquoi l’écran est vide et propose un import', async () => {
    stubBrowser(false)
    stubApi({ '/projects': [{ ...project, id: PROJECT_ID, has_plan: false, children: [] }] })
    shown = await renderScreen(<PlanningPage />, '#/planning')
    const text = shown.container.textContent ?? ''
    expect(text).toContain('Aucun projet que vous lisez n’a encore de planning détaillé')
    expect(shown.container.querySelector('a[href="#/import"]')).not.toBeNull()
    expect(shown.container.querySelector('select')).toBeNull()
  })

  it('avec un projet planifié, le sélecteur reste et aucun état vide ne s’affiche', async () => {
    stubBrowser(false)
    stubApi({
      '/projects': [{ ...project, id: PROJECT_ID, has_plan: true, children: [] }],
      [`/projects/${PROJECT_ID}`]: project,
      [`/projects/${PROJECT_ID}/plan`]: plan,
      [`/context/project/${PROJECT_ID}`]: null,
      [`/projects/${PROJECT_ID}/dependencies`]: null,
      '/onboarding': null,
    })
    shown = await renderScreen(<PlanningPage />, '#/planning')
    expect(shown.container.textContent).not.toContain('Aucun projet que vous lisez')
    expect(shown.container.querySelector('select')).not.toBeNull()
  })
})
