// @vitest-environment jsdom
// Marque d'enregistrement (0.7.2, cahier § 8) : attente, « Enregistré » quelques secondes, erreur
// qui reste ; seuls les enregistrements faits depuis l'ouverture comptent.
import { QueryClient, QueryClientProvider, useMutation } from '@tanstack/react-query'
import { act } from 'react'
import { createRoot } from 'react-dom/client'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { SAVED_FOR, SavedMark, SavedMarkView } from './SavedMark'

;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true

afterEach(() => vi.useRealTimers())

// React Query prévient ses abonnés au tour suivant (setTimeout 0), qu'`act` n'attend pas : sous
// la charge de la suite complète, la marque n'avait pas encore lu la mutation
const settle = () => act(async () => { await new Promise((r) => setTimeout(r, 20)) })

describe('SavedMarkView', () => {
  it('dit l’attente, puis « Enregistré », qui s’efface', async () => {
    vi.useFakeTimers()
    const box = document.createElement('div')
    const root = createRoot(box)
    await act(async () => root.render(<SavedMarkView state={{ status: 'pending' }} />))
    expect(box.querySelector('[aria-live="polite"]')?.textContent).toBe('Enregistrement…')
    await act(async () => root.render(<SavedMarkView state={{ status: 'success', at: 1 }} />))
    expect(box.querySelector('[data-saved]')?.textContent).toBe('Enregistré')
    await act(async () => vi.advanceTimersByTime(SAVED_FOR + 10))
    expect(box.querySelector('[data-saved]')).toBeNull()
  })

  it('garde l’erreur, en alerte', async () => {
    const box = document.createElement('div')
    const root = createRoot(box)
    await act(async () => root.render(<SavedMarkView state={{ status: 'error', error: new Error('Refusé') }} />))
    const alert = box.querySelector('[role="alert"]')
    expect(alert?.textContent).toBe('Non enregistré : Refusé')
  })
})

describe('SavedMark', () => {
  it('suit la dernière mutation de la clé, pas celles d’avant l’ouverture', async () => {
    const qc = new QueryClient()
    let fail = false
    let save: () => Promise<unknown> = async () => undefined
    function Saver() {
      const m = useMutation({ mutationKey: ['fiche', 't1'], mutationFn: async () => { if (fail) throw new Error('Refusé') } })
      save = () => m.mutateAsync().catch(() => undefined)
      return null
    }
    const box = document.createElement('div')
    const root = createRoot(box)
    // Une erreur avant l'ouverture de la marque : elle ne s'affiche pas
    fail = true
    await act(async () => root.render(<QueryClientProvider client={qc}><Saver /></QueryClientProvider>))
    await act(async () => void (await save()))
    await settle()
    await act(async () => root.render(<QueryClientProvider client={qc}><Saver /><SavedMark mutationKey={['fiche', 't1']} /></QueryClientProvider>))
    expect(box.querySelector('[role="alert"]')).toBeNull()
    // Un enregistrement réussi depuis l'ouverture : « Enregistré »
    fail = false
    await act(async () => void (await save()))
    await settle()
    expect(box.querySelector('[data-saved]')?.textContent).toBe('Enregistré')
    // Une erreur ensuite, mais l'écran la notifie déjà : rien
    fail = true
    await act(async () => root.render(<QueryClientProvider client={qc}><Saver /><SavedMark mutationKey={['fiche', 't1']} errors={false} /></QueryClientProvider>))
    await act(async () => void (await save()))
    await settle()
    expect(box.querySelector('[role="alert"]')).toBeNull()
  })
})
