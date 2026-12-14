// @vitest-environment jsdom
// Réglages ouverts sur un onglet absent de cette organisation (vérification des profils de la
// 1.1.3) : l'adresse #/parametrage?onglet=hebergement, sans hébergement relié, n'affichait que
// l'en-tête. On ouvre alors les Référentiels.
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { act } from 'react'

import { fakeMe, renderScreen, stubApi, stubBrowser, type Rendered } from './renderScreen'
import { SetupPage } from '../domains/organisation/SetupPage'

let shown: Rendered | null = null
// Référentiels vides : l'onglet de repli s'affiche sans données
const setup = { '/admin/setup': { org_units: [], portfolios: [], teams: [], types: [], themes: [] }, '/labels': [] }

beforeEach(() => {
  vi.spyOn(console, 'error').mockImplementation(() => undefined)
  vi.spyOn(console, 'warn').mockImplementation(() => undefined)
  stubBrowser(false)
})

afterEach(() => {
  shown?.unmount()
  shown = null
  vi.restoreAllMocks()
})

// Les panneaux chargés à la demande suspendent l'écran le temps de leur import
const selected = () =>
  vi.waitFor(async () => {
    await act(async () => {})
    const tab = shown!.container.querySelector('[role="tab"][aria-selected="true"]')
    if (!tab) throw new Error(`onglets pas encore affichés ; erreurs : ${shown!.errors.map((e) => e.message).join(' | ') || 'aucune'}`)
    return tab.textContent
  })

describe('Réglages : onglet demandé mais absent', () => {
  it('Hébergement sans hébergement relié : les Référentiels', async () => {
    stubApi({ ...setup, '/admin/hosting': null })
    shown = await renderScreen(<SetupPage />, '#/parametrage?onglet=hebergement')
    expect(await selected()).toBe('Référentiels')
    expect(shown.container.querySelector('[role="tabpanel"]')).not.toBeNull()
  })

  it('Conformité masquée : les Référentiels', async () => {
    stubApi({ ...setup, '/admin/hosting': null, '/auth/me': { ...fakeMe, hidden_modules: ['compliance'] } })
    shown = await renderScreen(<SetupPage />, '#/parametrage?onglet=conformite')
    expect(await selected()).toBe('Référentiels')
    expect(shown.container.querySelector('[role="tabpanel"]')).not.toBeNull()
  })

  it('Hébergement relié : l’onglet s’ouvre', async () => {
    stubApi({ '/admin/hosting': { token: { active: false, created_at: null, created_by: null, last_used_at: null, from_config: false }, scopes: [], journal: [] } })
    shown = await renderScreen(<SetupPage />, '#/parametrage?onglet=hebergement')
    expect(await selected()).toBe('Hébergement')
  })
})
