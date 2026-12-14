// @vitest-environment jsdom
import { act, createElement } from 'react'
import { createRoot } from 'react-dom/client'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { useRoute } from './router'

function Probe() {
  useRoute()
  return null
}

const scrollTo = (top: number) => {
  Object.defineProperty(window, 'scrollY', { value: top, configurable: true })
  window.dispatchEvent(new Event('scroll'))
}

describe('Retour retrouve la position (U03)', () => {
  afterEach(() => vi.restoreAllMocks())

  it('même quand rouvrir la même adresse a effacé le repère de l’entrée', async () => {
    ;(globalThis as Record<string, unknown>).IS_REACT_ACT_ENVIRONMENT = true
    const restored: number[] = []
    vi.spyOn(window, 'scrollTo').mockImplementation(((o: ScrollToOptions) => {
      restored.push(o.top ?? 0)
      Object.defineProperty(window, 'scrollY', { value: o.top ?? 0, configurable: true })
    }) as typeof window.scrollTo)
    vi.spyOn(window, 'requestAnimationFrame').mockImplementation((cb) => {
      cb(0)
      return 0
    })
    window.history.replaceState(null, '', '#/tableau-de-bord')
    const root = createRoot(document.createElement('div'))
    await act(async () => root.render(createElement(Probe)))
    // Ce que fait une navigation vers l'adresse déjà ouverte : l'entrée perd son état
    window.history.replaceState(null, '')
    scrollTo(1003)
    // Un projet, puis Retour
    window.history.pushState(null, '', '#/projets/p1')
    await act(async () => window.dispatchEvent(new HashChangeEvent('hashchange')))
    scrollTo(0)
    window.history.back()
    await new Promise((r) => window.addEventListener('popstate', r, { once: true }))
    await act(async () => window.dispatchEvent(new HashChangeEvent('hashchange')))
    expect(window.location.hash).toBe('#/tableau-de-bord')
    expect(restored.at(-1)).toBe(1003)
    await act(async () => root.unmount())
  })

  it('après un rechargement de la page entre-temps (écran rechargé, cause de U03, 1.0.5)', async () => {
    ;(globalThis as Record<string, unknown>).IS_REACT_ACT_ENVIRONMENT = true
    const restored: number[] = []
    vi.spyOn(window, 'scrollTo').mockImplementation(((o: ScrollToOptions) => {
      restored.push(o.top ?? 0)
      Object.defineProperty(window, 'scrollY', { value: o.top ?? 0, configurable: true })
    }) as typeof window.scrollTo)
    vi.spyOn(window, 'requestAnimationFrame').mockImplementation((cb) => {
      cb(0)
      return 0
    })
    window.history.replaceState(null, '', '#/tableau-de-bord')
    let root = createRoot(document.createElement('div'))
    await act(async () => root.render(createElement(Probe)))
    scrollTo(422)
    window.history.pushState(null, '', '#/projets/p1')
    await act(async () => window.dispatchEvent(new HashChangeEvent('hashchange')))
    // L'écran du projet n'a pas pu se charger : la page se recharge (lazyPage.loadOnce), la
    // mémoire du module repart de zéro
    window.dispatchEvent(new Event('pagehide'))
    await act(async () => root.unmount())
    vi.resetModules()
    const fresh = await import('./router')
    const Again = () => {
      fresh.useRoute()
      return null
    }
    root = createRoot(document.createElement('div'))
    await act(async () => root.render(createElement(Again)))
    window.history.back()
    await new Promise((r) => window.addEventListener('popstate', r, { once: true }))
    await act(async () => window.dispatchEvent(new HashChangeEvent('hashchange')))
    expect(window.location.hash).toBe('#/tableau-de-bord')
    expect(restored.at(-1)).toBe(422)
    await act(async () => root.unmount())
  })
})
