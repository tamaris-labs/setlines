// @vitest-environment jsdom
// Boutons (0.7.1, lot 2) : en cours, bloqué avec sa raison, bouton icône.
import { act, type ReactNode } from 'react'
import { createRoot, type Root } from 'react-dom/client'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { Button, IconButton } from './Button'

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

const button = () => document.querySelector('button') as HTMLButtonElement

afterEach(() => {
  act(() => root?.unmount())
  box?.remove()
})

describe('bouton', () => {
  it('en cours : garde son libellé, montre qu’il travaille, ignore un second clic', async () => {
    const onClick = vi.fn()
    await show(<Button variant="primary" busy onClick={onClick}>Créer le risque</Button>)
    expect(button().textContent).toBe('Créer le risque')
    expect(button().getAttribute('aria-busy')).toBe('true')
    expect(button().getAttribute('aria-disabled')).toBe('true')
    expect(button().disabled).toBe(false)
    expect(button().querySelector('.sl-busy')?.getAttribute('aria-hidden')).toBe('true')
    act(() => button().click())
    expect(onClick).not.toHaveBeenCalled()
  })

  it('en cours avec un libellé qui change', async () => {
    await show(<Button busy busyLabel="Import en cours…">Importer</Button>)
    expect(button().textContent).toBe('Import en cours…')
  })

  it('bloqué : focalisable, la raison visible et reliée, le clic ignoré', async () => {
    const onClick = vi.fn()
    await show(<Button variant="primary" blocked="Le sprint est clos" onClick={onClick}>Ajouter la story</Button>)
    expect(button().disabled).toBe(false)
    expect(button().getAttribute('aria-disabled')).toBe('true')
    const reason = document.getElementById(button().getAttribute('aria-describedby')!)
    expect(reason?.textContent).toBe('Le sprint est clos')
    act(() => button().click())
    expect(onClick).not.toHaveBeenCalled()
  })

  it('actif : le clic passe', async () => {
    const onClick = vi.fn()
    await show(<Button onClick={onClick}>Exporter le registre</Button>)
    act(() => button().click())
    expect(onClick).toHaveBeenCalledOnce()
    expect(button().hasAttribute('aria-disabled')).toBe(false)
  })

  it('bouton icône : nommé par le geste entier', async () => {
    await show(<IconButton label="Supprimer le risque" icon={<svg />} />)
    expect(button().getAttribute('aria-label')).toBe('Supprimer le risque')
    expect(button().title).toBe('Supprimer le risque')
  })
})
