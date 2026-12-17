// @vitest-environment jsdom
// #470 (1.2.0) : le motif d'une action principale désactivée se lit au doigt, pas seulement au survol
import { act, type ReactNode } from 'react'
import { createRoot, type Root } from 'react-dom/client'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { stubBrowser } from '../../test/renderScreen'
import { Fab } from './Fab'
import { toast } from './toast'

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true

let root: Root | null = null

async function mount(node: ReactNode): Promise<HTMLButtonElement> {
  const box = document.createElement('div')
  document.body.appendChild(box)
  await act(async () => {
    root = createRoot(box)
    root.render(node)
  })
  return document.querySelector('[data-fab]') as HTMLButtonElement
}

beforeEach(() => stubBrowser(true))

afterEach(() => {
  act(() => root?.unmount())
  root = null
  document.body.innerHTML = ''
  vi.restoreAllMocks()
})

describe('bouton flottant désactivé', () => {
  it('avec un motif : touchable, annoncé désactivé, le toucher dit le motif sans agir', async () => {
    const info = vi.spyOn(toast, 'info').mockImplementation(() => '')
    const act_ = vi.fn()
    const button = await mount(<Fab action={{ label: 'Valider', disabled: true, title: 'Changez le scénario pour pouvoir le valider', onSelect: act_ }} />)
    expect(button.disabled).toBe(false)
    expect(button.getAttribute('aria-disabled')).toBe('true')
    await act(async () => button.click())
    expect(info).toHaveBeenCalledWith('Changez le scénario pour pouvoir le valider')
    expect(act_).not.toHaveBeenCalled()
  })

  it('sans motif : désactivé comme avant', async () => {
    const button = await mount(<Fab action={{ label: 'Valider', disabled: true, onSelect: () => {} }} />)
    expect(button.disabled).toBe(true)
    expect(button.getAttribute('aria-disabled')).toBeNull()
  })
})
