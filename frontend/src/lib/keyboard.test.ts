// @vitest-environment jsdom
// Champ visible au-dessus du clavier (0.7.3, demande du propriétaire du 04/12). jsdom n'a pas de
// `visualViewport` : il est simulé ici. Le rendu sur un vrai téléphone se vérifie à la main.
import { act, createElement } from 'react'
import { createRoot, type Root } from 'react-dom/client'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { keyboardInset, outOfView, useKeyboardInset } from './keyboard'

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true

describe('keyboardInset', () => {
  it('Safari (iPhone) : innerHeight ne bouge pas, la partie visible rétrécit', () => {
    expect(keyboardInset(800, { height: 460, offsetTop: 0 })).toBe(340)
    expect(keyboardInset(800, { height: 460, offsetTop: 120 })).toBe(220)
  })
  it('Chrome (Android) : la page rétrécit avec le clavier, rien à rattraper', () => {
    expect(keyboardInset(460, { height: 460, offsetTop: 0 })).toBe(0)
  })
  it("une barre du navigateur qui bouge n'est pas un clavier", () => {
    expect(keyboardInset(800, { height: 744, offsetTop: 0 })).toBe(0)
    expect(keyboardInset(800, null)).toBe(0)
  })
})

describe('outOfView', () => {
  const area = { height: 460, offsetTop: 0 }
  it('repère un champ sous le clavier ou au-dessus de la vue', () => {
    expect(outOfView({ top: 500, bottom: 540 }, area)).toBe(true)
    expect(outOfView({ top: -20, bottom: 20 }, area)).toBe(true)
    expect(outOfView({ top: 200, bottom: 240 }, area)).toBe(false)
  })
})

class FakeViewport extends EventTarget {
  height = 800
  offsetTop = 0
}

let root: Root | null = null
let box: HTMLElement | null = null
let vv: FakeViewport

function Probe({ enabled }: { enabled: boolean }) {
  useKeyboardInset(enabled)
  return createElement('textarea', { 'aria-label': 'Votre message' })
}

async function mount(enabled = true) {
  box = document.createElement('div')
  document.body.appendChild(box)
  await act(async () => {
    root = createRoot(box!)
    root.render(createElement(Probe, { enabled }))
  })
}

beforeEach(() => {
  vi.useFakeTimers()
  vv = new FakeViewport()
  Object.defineProperty(window, 'visualViewport', { configurable: true, value: vv })
  Object.defineProperty(window, 'innerHeight', { configurable: true, value: 800 })
  window.matchMedia = (() => ({ matches: false })) as unknown as typeof window.matchMedia
})

afterEach(() => {
  act(() => root?.unmount())
  box?.remove()
  root = null
  box = null
  vi.useRealTimers()
  Reflect.deleteProperty(window, 'visualViewport')
})

const root$ = () => document.documentElement.style

describe('useKeyboardInset', () => {
  it('écrit la hauteur du clavier à la racine, puis la retire', async () => {
    await mount()
    expect(root$().getPropertyValue('--sl-keyboard-inset')).toBe('')
    await act(async () => {
      vv.height = 460
      vv.dispatchEvent(new Event('resize'))
    })
    expect(root$().getPropertyValue('--sl-keyboard-inset')).toBe('340px')
    expect(root$().getPropertyValue('--sl-visual-h')).toBe('460px')
    await act(async () => {
      vv.height = 800
      vv.dispatchEvent(new Event('resize'))
    })
    expect(root$().getPropertyValue('--sl-keyboard-inset')).toBe('')
  })

  it('ramène une seule fois dans la vue le champ caché par le clavier', async () => {
    await mount()
    const field = document.querySelector('textarea') as HTMLTextAreaElement
    const scroll = vi.fn()
    field.scrollIntoView = scroll
    field.getBoundingClientRect = () => ({ top: 600, bottom: 660 }) as DOMRect
    await act(async () => {
      field.focus()
      vv.height = 460
      vv.dispatchEvent(new Event('resize'))
      vi.runAllTimers()
    })
    expect(scroll).toHaveBeenCalledTimes(1)
    expect(scroll).toHaveBeenCalledWith({ block: 'nearest', behavior: 'smooth' })
  })

  it('ne défile pas un champ déjà visible, et sans animation en mouvement réduit', async () => {
    window.matchMedia = (() => ({ matches: true })) as unknown as typeof window.matchMedia
    await mount()
    const field = document.querySelector('textarea') as HTMLTextAreaElement
    const scroll = vi.fn()
    field.scrollIntoView = scroll
    field.getBoundingClientRect = () => ({ top: 100, bottom: 140 }) as DOMRect
    await act(async () => {
      field.focus()
      vi.runAllTimers()
    })
    expect(scroll).not.toHaveBeenCalled()
    field.getBoundingClientRect = () => ({ top: 900, bottom: 960 }) as DOMRect
    field.blur()
    await act(async () => {
      field.focus()
      vi.runAllTimers()
    })
    expect(scroll).toHaveBeenCalledWith({ block: 'nearest', behavior: 'auto' })
  })

  it("ne fait rien à l'ordinateur", async () => {
    await mount(false)
    await act(async () => {
      vv.height = 460
      vv.dispatchEvent(new Event('resize'))
    })
    expect(root$().getPropertyValue('--sl-keyboard-inset')).toBe('')
  })
})
