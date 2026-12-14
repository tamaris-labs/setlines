// @vitest-environment jsdom
// États (0.7.2, lot 2) : enveloppe de requête, vide à deux tailles, squelette.
import { act, type ReactNode } from 'react'
import { createRoot, type Root } from 'react-dom/client'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { ApiError } from '../../api/client'
import { EmptyState } from './EmptyState'
import { QueryState, type QueryLike } from './QueryState'
import { Loading } from './Skeleton'

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true

let root: Root | null = null
let box: HTMLElement | null = null

async function show(node: ReactNode) {
  if (!box) {
    box = document.createElement('div')
    document.body.appendChild(box)
    root = createRoot(box)
  }
  await act(async () => {
    root!.render(node)
  })
  return box
}

afterEach(() => {
  act(() => root?.unmount())
  box?.remove()
  root = null
  box = null
})

const q = <T,>(over: Partial<QueryLike<T>>): QueryLike<T> => ({
  isPending: false,
  isError: false,
  error: null,
  fetchStatus: 'idle',
  refetch: vi.fn(),
  ...over,
})

const list = (data: string[]) => <ul>{data.map((d) => <li key={d}>{d}</li>)}</ul>

describe('QueryState', () => {
  it('montre le squelette pendant un chargement, nommé, sans texte « Chargement » visible', async () => {
    const el = await show(<QueryState query={q<string[]>({ isPending: true, fetchStatus: 'fetching' })} fallback="Panne">{list}</QueryState>)
    const status = el.querySelector('[role="status"]')!
    expect(status.getAttribute('aria-label')).toBe('Chargement')
    expect(status.hasAttribute('data-skeleton')).toBe(true)
    expect(el.textContent).not.toMatch(/Chargement/)
  })

  it('ne boucle pas sur un squelette quand la requête est désactivée', async () => {
    const el = await show(<QueryState query={q<string[]>({ isPending: true, fetchStatus: 'idle' })} fallback="Panne">{list}</QueryState>)
    expect(el.querySelector('[data-skeleton]')).toBeNull()
    expect(el.textContent).toBe('')
  })

  it('rend les données, ou le vide quand la réponse est vide', async () => {
    let el = await show(<QueryState query={q({ data: ['A', 'B'] })} fallback="Panne">{list}</QueryState>)
    expect(el.querySelectorAll('li')).toHaveLength(2)
    el = await show(
      <QueryState query={q<string[]>({ data: [] })} isEmpty={(d) => d.length === 0} empty={<EmptyState size="block">Aucune demande.</EmptyState>} fallback="Panne">
        {list}
      </QueryState>,
    )
    expect(el.textContent).toBe('Aucune demande.')
  })

  it('distingue le refus, l’introuvable et la panne', async () => {
    let el = await show(<QueryState query={q<string[]>({ isError: true, error: new ApiError(403, 'Projet confidentiel') })} contact="Demandez l’accès au responsable du projet." fallback="Panne">{list}</QueryState>)
    expect(el.querySelector('h1')).toBeNull()
    expect(el.textContent).toContain('Projet confidentiel')
    expect(el.textContent).toContain('responsable du projet')
    expect(el.querySelector('[role="status"]')).not.toBeNull()

    el = await show(<QueryState query={q<string[]>({ isError: true, error: new ApiError(404, 'x') })} fallback="Panne">{list}</QueryState>)
    expect(el.textContent).toMatch(/^Introuvable/)

    el = await show(<QueryState query={q<string[]>({ isError: true, error: new ApiError(500, 'Erreur 500') })} fallback="Les demandes ne se sont pas chargées.">{list}</QueryState>)
    expect(el.textContent).toContain('Les demandes ne se sont pas chargées.')
    expect(el.textContent).not.toContain('500')
    expect(el.querySelector('[role="alert"]')).not.toBeNull()
  })

  it('« Réessayer » relance la requête et garde le focus dans l’avis', async () => {
    const refetch = vi.fn()
    const el = await show(<QueryState query={q<string[]>({ isError: true, error: new ApiError(500, 'x'), refetch })} fallback="Panne">{list}</QueryState>)
    const retry = [...el.querySelectorAll('button')].find((b) => b.textContent === 'Réessayer')!
    retry.focus()
    await act(async () => retry.click())
    expect(refetch).toHaveBeenCalledOnce()
    expect(document.activeElement).not.toBe(document.body)
    await show(<QueryState query={q<string[]>({ isError: true, error: new ApiError(500, 'x'), fetchStatus: 'fetching', refetch })} fallback="Panne">{list}</QueryState>)
    expect(el.textContent).toBe('Nouvel essai…')
    expect(el.contains(document.activeElement)).toBe(true)
  })
})

describe('EmptyState et squelette', () => {
  it('le vide de bloc est une ligne sans pictogramme', async () => {
    const el = await show(<EmptyState size="block" action={<a href="#/">Effacer les filtres</a>}>Aucun risque ouvert.</EmptyState>)
    expect(el.querySelector('svg')).toBeNull()
    expect(el.textContent).toBe('Aucun risque ouvert.Effacer les filtres')
  })
  it('le vide d’écran garde la houle', async () => {
    const el = await show(<EmptyState>Aucun projet.</EmptyState>)
    expect(el.querySelector('.sl-empty-icon svg')).not.toBeNull()
  })
  it('le squelette prend le texte comme nom, sans barre de titre, à la forme demandée', async () => {
    const el = await show(<Loading text="Chargement des demandes…" shape="table" lines={3} />)
    const status = el.querySelector('[role="status"]')!
    expect(status.getAttribute('aria-label')).toBe('Chargement des demandes')
    expect(status.getAttribute('data-skeleton')).toBe('table')
    expect(el.querySelectorAll('.sl-skeleton').length).toBeGreaterThan(3)
  })
})
