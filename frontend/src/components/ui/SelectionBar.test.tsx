// @vitest-environment jsdom
import { act } from 'react'
import { createRoot, type Root } from 'react-dom/client'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { RowCheck, SelectionBar } from './SelectionBar'

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true

let root: Root | null = null
let box: HTMLDivElement | null = null
afterEach(() => {
  act(() => root?.unmount())
  box?.remove()
  delete document.documentElement.dataset.selecting
})

function show(node: React.ReactNode) {
  box = document.createElement('div')
  document.body.append(box)
  root = createRoot(box)
  act(() => root!.render(node))
}

/** Barre d'actions d'une sélection (0.8.0, étude `actions-groupees.md` § 3.3) */
describe('SelectionBar', () => {
  it('reste montée sans sélection, vide, pour que la première annonce soit lue', () => {
    show(<SelectionBar count={0} label="0 projet" actions={[]} onClear={() => undefined} />)
    const live = box!.querySelector('[aria-live="polite"]')!
    expect(live.textContent).toBe('')
    expect(box!.querySelector('button')).toBeNull()
  })

  it('deux actions visibles, les autres derrière « … », Échap décoche tout', () => {
    const clear = vi.fn()
    const actions = ['Un', 'Deux', 'Trois'].map((label) => ({ label, onSelect: vi.fn() }))
    show(<SelectionBar count={3} label="3 projets" actions={actions} onClear={clear} />)
    const labels = [...box!.querySelectorAll('button')].map((b) => b.textContent)
    expect(labels).toContain('Un')
    expect(labels).toContain('Deux')
    expect(labels).not.toContain('Trois')
    expect(box!.querySelector('[aria-live="polite"]')!.textContent).toBe('3 projets')
    expect(document.documentElement.dataset.selecting).toBe('')
    act(() => document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' })))
    expect(clear).toHaveBeenCalledOnce()
  })

  it('Échap depuis une case de ligne décoche tout, pas depuis un champ en saisie (panel « après »)', () => {
    const clear = vi.fn()
    show(
      <>
        <RowCheck checked label="Ligne" onToggle={() => undefined} />
        <input aria-label="Recherche" />
        <SelectionBar count={1} label="1 projet" actions={[]} onClear={clear} />
      </>,
    )
    const press = (el: Element) => act(() => el.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true })))
    press(box!.querySelector('input[type="checkbox"]')!)
    expect(clear).toHaveBeenCalledOnce()
    press(box!.querySelector('input[aria-label="Recherche"]')!)
    expect(clear).toHaveBeenCalledOnce()
  })

  it('une action impossible dit pourquoi, en clair à côté du bouton', () => {
    show(<SelectionBar count={1} label="1 projet" actions={[{ label: 'Demander un point', disabled: true, title: 'Vos droits ne le permettent pas' }]} onClear={() => undefined} />)
    expect(box!.textContent).toContain('Vos droits ne le permettent pas')
  })
})
