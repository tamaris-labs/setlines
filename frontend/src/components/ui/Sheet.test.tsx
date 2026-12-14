// @vitest-environment jsdom
// Feuille du bas (0.7.3, demande du propriétaire du 04/12) : elle s'ouvre d'emblée à sa taille
// finale et n'en change plus au défilement ; la poignée ne sert qu'au geste ; la croix et Échap
// ferment ; le contenu court (`fit`) garde sa hauteur au plus juste.
import { act, type ReactNode } from 'react'
import { createRoot, type Root } from 'react-dom/client'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { stubBrowser } from '../../test/renderScreen'
import { BottomSheet, shouldClose } from './Sheet'

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true

let root: Root | null = null
let box: HTMLElement | null = null

async function show(node: ReactNode) {
  stubBrowser(true)
  box = document.createElement('div')
  document.body.appendChild(box)
  await act(async () => {
    root = createRoot(box!)
    root.render(node)
  })
}

afterEach(() => {
  act(() => root?.unmount())
  box?.remove()
  root = null
  box = null
})

const sheet = () => document.querySelector('[role="dialog"]') as HTMLElement

describe('BottomSheet', () => {
  it("s'ouvre d'emblée à la grande taille, qui ne change pas au défilement", async () => {
    await show(
      <BottomSheet open onClose={() => undefined} title="Rédiger la note">
        <p style={{ height: 2000 }}>Contenu</p>
      </BottomSheet>,
    )
    expect(sheet().dataset.sheet).toBe('large')
    expect(sheet().className).toContain('h-[var(--sl-sheet-h)]')
    expect(sheet().className).not.toContain('transition-[height]')
    const scroller = sheet().querySelector('.overflow-y-auto') as HTMLElement
    await act(async () => {
      scroller.scrollTop = 400
      scroller.dispatchEvent(new Event('scroll'))
    })
    expect(sheet().dataset.sheet).toBe('large')
  })

  it('monte du bas et se pose au-dessus du clavier', async () => {
    await show(
      <BottomSheet open onClose={() => undefined} title="Fiche">
        x
      </BottomSheet>,
    )
    expect(sheet().className).toContain('sl-sheet')
    expect(sheet().className).toContain('bottom-[var(--sl-keyboard-inset,0px)]')
  })

  it("n'a qu'un bouton pour fermer : la poignée est hors du clavier et des lecteurs d'écran", async () => {
    await show(
      <BottomSheet open onClose={() => undefined} title="Fiche">
        x
      </BottomSheet>,
    )
    const handle = sheet().querySelector('[data-sheet-handle]') as HTMLElement
    expect(handle.tagName).toBe('DIV')
    expect(handle.getAttribute('aria-hidden')).toBe('true')
    const closers = [...sheet().querySelectorAll('button')].filter((b) => b.getAttribute('aria-label') === 'Fermer')
    expect(closers).toHaveLength(1)
    expect(sheet().querySelector('[aria-expanded]')).toBeNull()
  })

  it('se ferme par la croix et par Échap', async () => {
    const onClose = vi.fn()
    await show(
      <BottomSheet open onClose={onClose} title="Fiche">
        x
      </BottomSheet>,
    )
    const close = sheet().querySelector('button[aria-label="Fermer"]') as HTMLButtonElement
    await act(async () => close.click())
    expect(onClose).toHaveBeenCalledTimes(1)
    await act(async () => {
      sheet().dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }))
    })
    expect(onClose).toHaveBeenCalledTimes(2)
  })

  it('garde la hauteur de son contenu quand elle est courte (fit)', async () => {
    await show(
      <BottomSheet open fit onClose={() => undefined} title="Autres actions">
        x
      </BottomSheet>,
    )
    expect(sheet().dataset.sheet).toBe('fit')
    expect(sheet().className).toContain('max-h-[var(--sl-sheet-h)]')
  })
})

describe('shouldClose', () => {
  it('ferme au-delà de 30 % de la hauteur ou sur un geste rapide', () => {
    expect(shouldClose(5, 50, 600)).toBe(false)
    expect(shouldClose(100, 800, 600)).toBe(false)
    expect(shouldClose(200, 800, 600)).toBe(true)
    expect(shouldClose(80, 100, 600)).toBe(true)
  })
})
