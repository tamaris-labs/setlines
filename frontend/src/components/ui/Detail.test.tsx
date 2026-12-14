// @vitest-environment jsdom
// Pli « Détailler » (0.7.3) : ouvert par défaut, fermé sur demande, rouvert par un champ qui
// refuse sa valeur ; rien sans contenu.
import { act, type ReactNode } from 'react'
import { createRoot, type Root } from 'react-dom/client'
import { afterEach, describe, expect, it } from 'vitest'

import { Detail } from './Detail'

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true

let root: Root | null = null
let box: HTMLElement | null = null

async function show(node: ReactNode) {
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

const fold = () => document.querySelector('details') as HTMLDetailsElement

describe('Detail', () => {
  it('est ouvert par défaut', async () => {
    await show(<Detail>contenu</Detail>)
    expect(fold().open).toBe(true)
    expect(fold().querySelector('summary')?.textContent).toBe('Détailler')
  })

  it('se ferme sur demande et dit ce qu’il replie', async () => {
    await show(
      <Detail defaultOpen={false} label="Détail de la projection">
        contenu
      </Detail>,
    )
    expect(fold().open).toBe(false)
    expect(fold().querySelector('summary')?.textContent).toBe('Détail de la projection')
  })

  it('s’ouvre quand un de ses champs refuse sa valeur', async () => {
    await show(
      <Detail defaultOpen={false}>
        <input required aria-label="Code" />
      </Detail>,
    )
    const input = fold().querySelector('input') as HTMLInputElement
    await act(async () => {
      input.checkValidity()
    })
    expect(fold().open).toBe(true)
  })

  it('ne rend rien sans contenu', async () => {
    await show(<Detail>{null}</Detail>)
    expect(fold()).toBeNull()
  })
})
