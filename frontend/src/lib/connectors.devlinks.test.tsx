// @vitest-environment jsdom
// #560 : le dépôt de code et Jira ne se montrent sur une tâche ou un projet qu'avec la gestion de
// projets, une fois le profil lu ; « Pilotage seul », choisi ici en démonstration par le visiteur
// ou réglé par l'organisation, les retire.
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { fakeMe, renderScreen, stubApi, stubBrowser, type Rendered } from '../test/renderScreen'
import { useDevLinksShown } from './connectors'
import { setDemoPreset } from './modules'

let shown: Rendered | null = null

function Probe() {
  return <p>{useDevLinksShown() ? 'montrés' : 'retirés'}</p>
}

beforeEach(() => {
  vi.spyOn(console, 'error').mockImplementation(() => undefined)
  stubBrowser()
})

afterEach(() => {
  shown?.unmount()
  shown = null
  setDemoPreset(null)
  vi.restoreAllMocks()
})

const demo = { ...fakeMe, demo_organisation: true, hidden_modules: [] }
const EXECUTION = ['planning', 'planning_multi', 'work', 'sprints', 'agile_scale', 'time', 'teams']

describe('Liens avec les outils de développement', () => {
  it('gestion de projets active : montrés', async () => {
    stubApi({ '/auth/me': demo })
    shown = await renderScreen(<Probe />)
    expect(shown.container.textContent).toBe('montrés')
  })

  it('« Pilotage seul » choisi en démonstration : retirés', async () => {
    setDemoPreset('pilotage')
    stubApi({ '/auth/me': demo })
    shown = await renderScreen(<Probe />)
    expect(shown.container.textContent).toBe('retirés')
  })

  it('gestion de projets coupée par l’organisation : retirés', async () => {
    stubApi({ '/auth/me': { ...fakeMe, hidden_modules: EXECUTION } })
    shown = await renderScreen(<Probe />)
    expect(shown.container.textContent).toBe('retirés')
  })
})
