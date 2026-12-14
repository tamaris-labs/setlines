// @vitest-environment jsdom
// Texte replié à deux lignes (A3, 0.8.5) : « Voir » seulement si le texte dépasse, le pli
// s'ouvre au bouton, et de lui-même quand un champ ou un lien caché prend le focus.
import { act } from 'react'
import { createRoot, type Root } from 'react-dom/client'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { FoldText } from './Fold'

let root: Root | null = null
let host: HTMLDivElement
const height = (scroll: number) => {
  vi.spyOn(HTMLElement.prototype, 'scrollHeight', 'get').mockReturnValue(scroll)
  vi.spyOn(HTMLElement.prototype, 'clientHeight', 'get').mockReturnValue(40)
}
beforeEach(() => {
  ;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true
  host = document.createElement('div')
  document.body.append(host)
})
afterEach(() => {
  act(() => root?.unmount())
  root = null
  host.remove()
  vi.restoreAllMocks()
})

async function show() {
  root = createRoot(host)
  await act(async () => {
    root!.render(
      <FoldText label="Description et objectif">
        <p>Un long texte <a href="#/ailleurs">un lien</a></p>
        <textarea aria-label="Éditer" />
      </FoldText>,
    )
  })
}
const button = () => host.querySelector('button')

describe('FoldText', () => {
  it('un texte court n’a pas de « Voir »', async () => {
    height(30)
    await show()
    expect(button()).toBeNull()
  })

  it('un texte long se déplie et se replie, nommé par ce qu’il replie', async () => {
    height(120)
    await show()
    const b = button()!
    expect(b.textContent).toBe('Voir')
    expect(b.getAttribute('aria-expanded')).toBe('false')
    expect(document.getElementById(b.getAttribute('aria-describedby')!)!.textContent).toBe('Description et objectif')
    expect(document.getElementById(b.getAttribute('aria-controls')!)!.className).toContain('overflow-hidden')
    await act(async () => b.click())
    expect(button()!.textContent).toBe('Réduire')
    expect(button()!.getAttribute('aria-expanded')).toBe('true')
    expect(document.getElementById(b.getAttribute('aria-controls')!)!.className).not.toContain('overflow-hidden')
  })

  it.each([['textarea'], ['a']])('le focus sur un %s caché déplie le texte', async (sel) => {
    height(120)
    await show()
    await act(async () => host.querySelector<HTMLElement>(sel)!.focus())
    expect(button()!.textContent).toBe('Réduire')
  })
})
