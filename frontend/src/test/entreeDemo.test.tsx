// @vitest-environment jsdom
// Démonstration en deux temps (1.1.1) : l'entrée simple mène au bon jeu et au bon profil, la petite
// équipe s'ouvre en mode « Petite équipe » et passe au mode complet sans rien ressaisir ; « Tous les
// profils » garde l'entrée d'avant.
import { act } from 'react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { fakeMe, renderScreen, stubApi, stubBrowser, type Rendered } from './renderScreen'
import { LoginPage } from '../domains/identity/LoginPage'
import { DemoPathCard } from '../domains/portfolio/DemoPathCard'
import { demoPreset, setDemoPreset } from '../lib/modules'
import { setDemoPath } from '../lib/demoPaths'

let shown: Rendered | null = null

const persona = (name: string, organisation: string, recommended: string | null = null) => ({
  user: { id: `id-${name}`, name, email: `${name}@x`, title: null },
  account_type: 'member',
  company: null,
  summary: 'Administratrice',
  organisation,
  recommended,
  lang: 'fr',
})
const personas = [
  persona('Sophie Garnier', 'Commune', 'Direction et administration'),
  persona('Claire Morel', 'Service numérique (démonstration)', 'Petite équipe'),
  persona('Camille Morel', 'Atelier', 'Petite entreprise'),
  persona('Olivier Marchand', 'Orvane', 'Entreprise'),
]

beforeEach(() => {
  vi.spyOn(console, 'error').mockImplementation(() => undefined)
  stubBrowser()
  localStorage.clear()
})

afterEach(() => {
  shown?.unmount()
  shown = null
  vi.restoreAllMocks()
})

const button = (text: string) => [...document.querySelectorAll('button')].find((b) => b.textContent?.trim() === text)
const settle = async () => {
  for (let i = 0; i < 4; i++) await act(async () => void (await new Promise((r) => setTimeout(r, 10))))
}

describe('entrée de la démonstration en deux temps', () => {
  it('collectivité et petite équipe par défaut ; entreprise et petite équipe : l’artisan', async () => {
    stubApi({ '/auth/personas': personas })
    shown = await renderScreen(<LoginPage />, '#/connexion')
    expect(shown.container.textContent).toContain('Dix minutes pour voir l’essentiel')
    expect(button('Entrer comme Claire Morel')).toBeTruthy()
    await act(async () => button('Entreprise')!.click())
    expect(button('Entrer comme Camille Morel')).toBeTruthy()
    await act(async () => button('Toute l’organisation')!.click())
    expect(button('Entrer comme Olivier Marchand')).toBeTruthy()
    // « Tous les profils » garde l'entrée d'avant, replié
    expect(shown.container.textContent).toContain('Tous les profils')
  })

  it('entrer en petite équipe ouvre le mode « Petite équipe » et son parcours', async () => {
    const calls = stubApi({ '/auth/personas': personas, '/auth/demo': { ...fakeMe, demo: true, demo_organisation: true } })
    shown = await renderScreen(<LoginPage />, '#/connexion')
    await act(async () => button('Entrer comme Claire Morel')!.click())
    await settle()
    expect(calls).toContain('/auth/demo')
    expect(demoPreset()).toBe('petite')
    expect(localStorage.getItem('setlines.demo-path')).toBe('public-team')
  })

  it('le parcours passe au mode complet, sur les mêmes données', async () => {
    setDemoPath('public-team')
    setDemoPreset('petite')
    stubApi({ '/auth/me': { ...fakeMe, demo: true, demo_organisation: true } })
    shown = await renderScreen(<DemoPathCard />, '#/tableau-de-bord')
    expect(shown.container.textContent).toContain('Parcours de dix minutes')
    await act(async () => button('Passer au mode complet')!.click())
    expect(demoPreset()).toBe('portefeuille')
    expect(button('Revenir à la petite équipe')).toBeTruthy()
  })
})
