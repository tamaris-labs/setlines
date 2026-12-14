// @vitest-environment jsdom
// Visite guidée au clavier (RGAA 7.3 et 12.8, audit 0.1.5 RGAA-05, 0.9.1) : la bulle prend le
// focus quand elle s'ouvre, Échap la ferme, et le focus revient où il était.
import { act } from 'react'
import { afterEach, beforeEach, describe, expect, it } from 'vitest'

import { renderScreen, stubApi, stubBrowser, type Rendered } from '../test/renderScreen'
import { Tour, startTour } from './Tour'

let screen: Rendered | null = null

beforeEach(() => {
  stubBrowser(false)
  stubApi({ '/onboarding': { tour_seen: true, dismissed: false }, '/ai/status': { enabled: false } })
})

afterEach(() => {
  screen?.unmount()
  screen = null
})

const bubble = () => document.querySelector<HTMLElement>('[role="dialog"]')

describe('visite guidée au clavier', () => {
  it('prend le focus, se ferme par Échap et rend le focus', async () => {
    const before = document.createElement('button')
    before.textContent = 'Aide'
    document.body.appendChild(before)
    before.focus()
    screen = await renderScreen(<Tour />)
    await act(async () => startTour())
    expect(bubble()).not.toBeNull()
    expect(document.activeElement).toBe(bubble())
    await act(async () => {
      document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }))
    })
    expect(bubble()).toBeNull()
    expect(document.activeElement).toBe(before)
    before.remove()
  })

  it('Échap dans une autre fenêtre (palette) ne finit pas la visite', async () => {
    screen = await renderScreen(<Tour />)
    await act(async () => startTour())
    const palette = document.createElement('div')
    palette.setAttribute('role', 'dialog')
    const field = document.createElement('input')
    palette.appendChild(field)
    document.body.appendChild(palette)
    field.focus()
    await act(async () => {
      field.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }))
    })
    expect(document.querySelector('[aria-label^="Visite guidée"]')).not.toBeNull()
    palette.remove()
  })
})
