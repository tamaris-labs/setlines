// Barre du bas au téléphone (0.7.4, essais de la 0.7.3) : un écran de détail allume l'onglet de
// sa liste ; un écran ouvert depuis « Plus » laisse « Plus » allumé, jamais aucun onglet.
// @vitest-environment jsdom
import { createRef } from 'react'
import { afterEach, describe, expect, it } from 'vitest'

import type { Nav } from '../lib/nav'
import type { Route } from '../lib/router'
import { renderScreen, stubBrowser, type Rendered } from '../test/renderScreen'
import { BottomBar } from './ShellParts'

const nav = (third: 'lineup' | 'agenda'): Nav =>
  ({
    profile: 'manager',
    main: [{ id: third, label: third === 'lineup' ? 'Demandes' : 'Agenda' }, { id: 'lineup', label: 'Demandes' }],
    explore: [],
    admin: [],
    home: 'dashboard',
    more: [],
    openRequests: third === 'lineup',
  }) as unknown as Nav

let shown: Rendered | null = null
afterEach(() => {
  shown?.unmount()
  shown = null
})

const show = async (n: Nav, route: Route) => {
  stubBrowser(true)
  shown = await renderScreen(<BottomBar nav={n} route={route} unread={0} menuOpen={false} menuButton={createRef<HTMLButtonElement>() as never} onMenu={() => undefined} />)
  const current = [...shown.container.querySelectorAll('[aria-current="page"]')].map((a) => a.getAttribute('data-mobile-tab'))
  const plus = shown.container.querySelector('[data-mobile-tab="plus"]')!
  return { current, plusLit: plus.hasAttribute('data-here') }
}

describe('barre du bas : onglet de l’écran courant', () => {
  it('une demande ouverte allume « Demandes »', async () => {
    const { current, plusLit } = await show(nav('lineup'), { page: 'request', id: 'x' } as Route)
    expect(current).toEqual(['lineup'])
    expect(plusLit).toBe(false)
  })

  it('Demandes hors des onglets : « Plus » reste allumé', async () => {
    const { current, plusLit } = await show(nav('agenda'), { page: 'lineup' } as Route)
    expect(current).toEqual([])
    expect(plusLit).toBe(true)
  })

  it('un écran ouvert d’ailleurs (la cloche du haut) n’allume pas « Plus »', async () => {
    const { current, plusLit } = await show(nav('agenda'), { page: 'notifications' } as Route)
    expect(current).toEqual([])
    expect(plusLit).toBe(false)
  })

  it('le tableau de bord allume son onglet, pas « Plus »', async () => {
    const { current, plusLit } = await show(nav('agenda'), { page: 'dashboard' } as Route)
    expect(current).toEqual(['home'])
    expect(plusLit).toBe(false)
  })
})
