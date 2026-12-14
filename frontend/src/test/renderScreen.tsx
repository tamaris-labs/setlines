// Outil des tests de rendu (0.3.1) : affiche un écran dans jsdom avec des données factices,
// sans serveur ni navigateur. Les appels à l'API (fetch) répondent par des jeux fixes ; un chemin
// inconnu répond par une liste vide.
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { Component, Suspense, act, type ReactNode } from 'react'
import { createRoot, type Root } from 'react-dom/client'

import type { Me } from '../api'
import { PreferencesProvider } from '../lib/preferences'

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true

export const fakeMe = {
  user: { id: 'u1', name: 'Camille Test', email: 'camille@exemple.test', role: 'admin' },
  tenant: 'Organisation test',
  account_type: 'member',
  company: null,
  expires_on: null,
  tenant_role: 'admin',
  top_role: 'admin',
  is_admin: true,
  is_member: true,
  can_arbitrate: true,
  can_read_peak: true,
  can_read_committees: true,
  demo: false,
  platform_admin: false,
  sector: 'private',
  currency: 'EUR',
  hidden_modules: [],
} as unknown as Me

type Fixtures = Record<string, unknown>

/** Remplace fetch : le premier jeu dont la clé est l'adresse (ou y est contenue) répond, sinon `[]`. */
export function stubApi(fixtures: Fixtures = {}) {
  const all: Fixtures = { '/auth/me': fakeMe, '/work-calendar': { region: 'metropole', days_off: [], holidays: [] }, ...fixtures }
  const calls: string[] = []
  globalThis.fetch = (async (input: RequestInfo | URL) => {
    const url = String(input).replace(/^\/api/, '')
    calls.push(url)
    const path = url.split('?')[0]
    const key = Object.keys(all).find((k) => path === k)
    return new Response(JSON.stringify(key ? all[key] : []), { status: 200, headers: { 'Content-Type': 'application/json' } })
  }) as typeof fetch
  return calls
}

/** Environnement du navigateur que jsdom ne fournit pas. */
export function stubBrowser(mobile = false) {
  window.matchMedia = ((query: string) => ({
    matches: mobile && /width < (64|40|48)rem/.test(query),
    media: query,
    addEventListener: () => undefined,
    removeEventListener: () => undefined,
    addListener: () => undefined,
    removeListener: () => undefined,
    onchange: null,
    dispatchEvent: () => false,
  })) as typeof window.matchMedia
  const observer = class {
    observe() {}
    unobserve() {}
    disconnect() {}
    takeRecords() {
      return []
    }
  }
  const g = globalThis as Record<string, unknown>
  g.ResizeObserver ??= observer
  g.IntersectionObserver ??= observer
  window.scrollTo = (() => undefined) as typeof window.scrollTo
  Element.prototype.scrollIntoView ??= () => undefined
}

class Boundary extends Component<{ children: ReactNode; onError: (e: Error) => void }, { failed: boolean }> {
  state = { failed: false }
  static getDerivedStateFromError() {
    return { failed: true }
  }
  componentDidCatch(error: Error) {
    this.props.onError(error)
  }
  render() {
    return this.state.failed ? null : this.props.children
  }
}

export interface Rendered {
  container: HTMLElement
  client: QueryClient
  errors: Error[]
  unmount: () => void
}

/** Monte `screen` avec react-query et attend que les données factices soient arrivées. */
export async function renderScreen(screen: ReactNode, hash = '#/'): Promise<Rendered> {
  window.location.hash = hash
  const client = new QueryClient({ defaultOptions: { queries: { retry: false, gcTime: Infinity } } })
  const container = document.createElement('div')
  document.body.appendChild(container)
  const errors: Error[] = []
  let root!: Root
  await act(async () => {
    root = createRoot(container)
    root.render(
      <QueryClientProvider client={client}>
        <PreferencesProvider>
          <Boundary onError={(e) => errors.push(e)}>
            <Suspense fallback={null}>{screen}</Suspense>
          </Boundary>
        </PreferencesProvider>
      </QueryClientProvider>,
    )
  })
  for (let i = 0; i < 6; i++)
    await act(async () => {
      await new Promise((r) => setTimeout(r, 10))
    })
  return {
    container,
    client,
    errors,
    unmount: () => {
      act(() => root.unmount())
      container.remove()
    },
  }
}
