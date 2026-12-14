// @vitest-environment jsdom
// En-tête des écrans de détail (0.7.2, option A du propriétaire) : le fil « Demandes › titre ».
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { act } from 'react'
import { createRoot } from 'react-dom/client'
import { afterEach, describe, expect, it } from 'vitest'

import { PageTitle } from './PageTitle'

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true

const roots: (() => void)[] = []
afterEach(() => {
  roots.splice(0).forEach((f) => f())
  window.location.hash = ''
})

async function show(hash: string, title: string) {
  window.location.hash = hash
  const box = document.createElement('div')
  document.body.appendChild(box)
  const root = createRoot(box)
  await act(async () => root.render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { enabled: false } } })}><PageTitle title={title} /></QueryClientProvider>))
  roots.push(() => {
    act(() => root.unmount())
    box.remove()
  })
  return box
}

describe('PageTitle', () => {
  it('un écran de détail porte le fil vers son parent, le titre en page courante', async () => {
    const el = await show('#/demandes/0b0f6f62-1d55-4c8e-9a8e-3e5f5a2b7c11', 'Climatisation de la salle serveurs')
    const nav = el.querySelector('nav')!
    expect(nav.getAttribute('aria-label')).toBe('Fil d\'Ariane')
    expect(nav.querySelector('a')!.getAttribute('href')).toBe('#/demandes')
    expect(nav.querySelector('[aria-current="page"] h1')!.textContent).toBe('Climatisation de la salle serveurs')
    expect(el.querySelectorAll('h1')).toHaveLength(1)
  })
  it('un écran du menu n\'a pas de fil', async () => {
    const el = await show('#/demandes', 'Demandes')
    expect(el.querySelector('nav')).toBeNull()
    expect(el.querySelector('h1')!.textContent).toBe('Demandes')
  })
})
