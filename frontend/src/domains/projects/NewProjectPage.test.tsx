// Création depuis un document (0.6.4, 4b) et champ « Description et objectif » dès la création (4c)
// @vitest-environment jsdom
import { act } from 'react'
import { afterEach, beforeEach, describe, expect, it } from 'vitest'

import { renderScreen, stubApi, stubBrowser, type Rendered } from '../../test/renderScreen'
import { NewProjectPage } from './NewProjectPage'

const options = {
  templates: [{ id: 'cycle-v', name: 'Cycle en V', method: 'waterfall', description: '', weeks: 10, detailed: true, outline: [] }],
  portfolios: [{ id: 'po1', name: 'Numérique', org_unit: null }],
  parents: [],
  teams: [],
  types: [],
  themes: [],
  today: '2027-01-04',
}
const proposal = {
  name: 'Refonte du portail',
  objective: 'Simplifier les démarches',
  start_date: null,
  end_date: null,
  budget_planned: null,
  manager: null,
  template_id: 'cycle-v',
  type_id: null,
  theme_ids: [],
  milestones: [],
  risks: [],
  notes: null,
  source: 'cadrage.pdf',
}

let view: Rendered
const mount = async () => {
  stubBrowser()
  stubApi({ '/projects/new/options': options, '/ai/status': { enabled: true, provider: 'anthropic' }, '/ai/extract-project': proposal })
  view = await renderScreen(<NewProjectPage />)
  return view.container
}
const choose = async (c: HTMLElement) => {
  const input = c.querySelector<HTMLInputElement>('input[type="file"]')!
  Object.defineProperty(input, 'files', { value: [new File(['x'], 'cadrage.pdf', { type: 'application/pdf' })], configurable: true })
  await act(async () => {
    input.dispatchEvent(new Event('change', { bubbles: true }))
    await new Promise((r) => setTimeout(r, 30))
  })
}
const box = (c: HTMLElement) => [...c.querySelectorAll<HTMLInputElement>('input[type="checkbox"]')].find((i) => i.parentElement?.textContent?.includes('Garder ce document'))

beforeEach(() => {
  document.body.innerHTML = ''
})
afterEach(() => view?.unmount())

describe('nouveau projet', () => {
  it('propose « Description et objectif » dès la création, sans document', async () => {
    const c = await mount()
    expect(c.textContent).toContain('Description et objectif')
    expect(c.querySelector('textarea')).not.toBeNull()
    expect(box(c)).toBeUndefined()
  })

  it('après un document : case « Garder ce document dans le projet » cochée par défaut, décochable', async () => {
    const c = await mount()
    await choose(c)
    const keep = box(c)!
    expect(keep).toBeDefined()
    expect(keep.checked).toBe(true)
    expect(c.querySelector('textarea')!.value).toBe('Simplifier les démarches')
    await act(async () => keep.click())
    expect(box(c)!.checked).toBe(false)
  })

  it('programme créé directement (0.8.2) : ni modèle ni planning, libellés du programme', async () => {
    const c = await mount()
    expect(c.textContent).toContain('Modèle : Cycle en V')
    const pick = [...c.querySelectorAll('button')].find((b) => b.textContent === 'Un programme')!
    await act(async () => pick.click())
    expect(c.textContent).not.toContain('Modèle : Cycle en V')
    expect(c.textContent).toContain('Nom du programme')
    expect(c.textContent).toContain('ses projets font sa synthèse')
    expect([...document.querySelectorAll('button')].some((b) => b.textContent === 'Créer le programme')).toBe(true)
  })
})
