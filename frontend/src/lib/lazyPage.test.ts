// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from 'vitest'

import app from '../App.tsx?raw'
import { loadOnce } from './lazyPage'

// Chaque écran chargé à la demande (A3.5) est relu dans App.tsx : un nom mal écrit ou un écran
// renommé ferait un écran blanc à son ouverture, que la compilation ne voit pas toujours.
const screens = [...app.matchAll(/page\(\(\) => import\('\.\/domains\/(\w+\/\w+)'\), '(\w+)'\)/g)].map((m) => [m[1], m[2]] as const)

describe('écrans chargés à la demande', () => {
  it('App.tsx en déclare', () => {
    expect(screens.length).toBeGreaterThan(30)
  })

  it.each(screens)('%s exporte %s', async (file, name) => {
    const module = (await import(/* @vite-ignore */ `../domains/${file}.tsx`)) as Record<string, unknown>
    expect(typeof module[name]).toBe('function')
  }, 30_000)
})

describe('loadOnce', () => {
  afterEach(() => {
    sessionStorage.clear()
    vi.restoreAllMocks()
  })

  it('rend le module chargé', async () => {
    await expect(loadOnce(() => Promise.resolve({ ok: 1 }))).resolves.toEqual({ ok: 1 })
  })

  it('recharge la page une fois quand un morceau a disparu, puis laisse remonter l’erreur', async () => {
    const reload = vi.fn()
    vi.spyOn(window, 'location', 'get').mockReturnValue({ ...window.location, reload })
    const echec = () => Promise.reject(new Error('morceau introuvable'))
    void loadOnce(echec)
    await vi.waitFor(() => expect(reload).toHaveBeenCalledTimes(1))
    await expect(loadOnce(echec)).rejects.toThrow('morceau introuvable')
    expect(reload).toHaveBeenCalledTimes(1)
  })
})
