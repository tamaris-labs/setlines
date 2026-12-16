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
  it('Retour qui recharge toute la page (page rechargée sur la fiche, nouvelle version vue : CI de nuit, 1.1.4)', async () => {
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
    // La fiche s'est rechargée (nouvelle version) : son document remplace celui du tableau de bord
    window.dispatchEvent(new Event('pagehide'))
    await act(async () => root.unmount())
    window.history.back()
    await new Promise((r) => window.addEventListener('popstate', r, { once: true }))
    await new Promise((r) => setTimeout(r, 0))
    // Retour charge donc un nouveau document, sans hashchange : navigation « back_forward »
    vi.spyOn(performance, 'getEntriesByType').mockReturnValue([{ type: 'back_forward' } as unknown as PerformanceEntry])
    restored.length = 0
    vi.resetModules()
    const fresh = await import('./router')
    const Again = () => {
      fresh.useRoute()
      return null
    }
    root = createRoot(document.createElement('div'))
    await act(async () => root.render(createElement(Again)))
    expect(window.location.hash).toBe('#/tableau-de-bord')
    expect(restored.at(-1)).toBe(422)
    await act(async () => root.unmount())
  })

  it('un chargement ordinaire de la page ne redescend pas à une position gardée', async () => {
    ;(globalThis as Record<string, unknown>).IS_REACT_ACT_ENVIRONMENT = true
    const restored: number[] = []
    vi.spyOn(window, 'scrollTo').mockImplementation(((o: ScrollToOptions) => {
      restored.push(o.top ?? 0)
    }) as typeof window.scrollTo)
    vi.spyOn(performance, 'getEntriesByType').mockReturnValue([{ type: 'navigate' } as unknown as PerformanceEntry])
    vi.resetModules()
    const fresh = await import('./router')
    const Again = () => {
      fresh.useRoute()
      return null
    }
    const root = createRoot(document.createElement('div'))
    await act(async () => root.render(createElement(Again)))
    expect(restored).toEqual([])
    await act(async () => root.unmount())
  })
  it('tient la position pendant que la page finit de se charger (ancrage du défilement, 1.1.4)', async () => {
    ;(globalThis as Record<string, unknown>).IS_REACT_ACT_ENVIRONMENT = true
    const root = document.documentElement
    let height = 1000
    Object.defineProperty(root, 'scrollHeight', { get: () => height, configurable: true })
    vi.spyOn(window, 'scrollTo').mockImplementation(((o: ScrollToOptions) => {
      Object.defineProperty(window, 'scrollY', { value: o.top ?? 0, configurable: true })
    }) as typeof window.scrollTo)
    const frames: FrameRequestCallback[] = []
    vi.spyOn(window, 'requestAnimationFrame').mockImplementation((cb) => {
      frames.push(cb)
      return frames.length
    })
    const frame = () => frames.shift()?.(performance.now())
    window.history.replaceState(null, '', '#/tableau-de-bord')
    const app = createRoot(document.createElement('div'))
    await act(async () => app.render(createElement(Probe)))
    scrollTo(300)
    window.history.pushState(null, '', '#/projets/p1')
    await act(async () => window.dispatchEvent(new HashChangeEvent('hashchange')))
    scrollTo(0)
    window.history.back()
    await new Promise((r) => window.addEventListener('popstate', r, { once: true }))
    await act(async () => window.dispatchEvent(new HashChangeEvent('hashchange')))
    frame()
    expect(window.scrollY).toBe(300)
    // Les cartes finissent de se charger : la page grandit et l'ancrage du navigateur la décale
    height = 1592
    Object.defineProperty(window, 'scrollY', { value: 585, configurable: true })
    for (let i = 0; i < 100 && frames.length; i++) frame()
    expect(window.scrollY).toBe(300)
    expect(frames).toHaveLength(0)
    expect(root.style.overflowAnchor).toBe('')
    await act(async () => app.unmount())
  })
})

describe('Retour retrouve la position sous charge (U03, 1.1.7)', () => {
  afterEach(() => vi.restoreAllMocks())

  // CI de publication de la 1.1.5 (run 49638675145, portable chargé à 12,8) : pas de rechargement,
  // repère d'historique retrouvé, page assez haute, et pourtant 422 → 0 dès 0,5 s. Le navigateur
  // chargé n'avait pas encore livré l'événement « scroll » du défilement quand le lien a été suivi :
  // la position du tableau de bord n'était jamais gardée, et Retour remontait en haut.
  it('garde la position de l’entrée quittée même sans événement « scroll » livré avant le départ', async () => {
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
    // Plusieurs écrans lisent la route : chacun a son écouteur
    await act(async () => root.render(createElement('div', null, createElement(Probe), createElement(Probe))))
    // Défilement fait, événement « scroll » pas encore livré
    Object.defineProperty(window, 'scrollY', { value: 422, configurable: true })
    window.history.pushState(null, '', '#/projets/p1')
    await act(async () => window.dispatchEvent(new HashChangeEvent('hashchange')))
    // L'événement en retard arrive après le départ, puis la fiche s'affiche en haut
    window.dispatchEvent(new Event('scroll'))
    scrollTo(0)
    restored.length = 0
    window.history.back()
    await new Promise((r) => window.addEventListener('popstate', r, { once: true }))
    await act(async () => window.dispatchEvent(new HashChangeEvent('hashchange')))
    expect(window.location.hash).toBe('#/tableau-de-bord')
    expect(restored.at(-1)).toBe(422)
    expect(window.scrollY).toBe(422)
    await act(async () => root.unmount())
  })
})
