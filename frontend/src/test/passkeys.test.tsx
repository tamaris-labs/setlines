// @vitest-environment jsdom
// Passkeys (0.7.0) : la carte de « Mes sessions » montre les passkeys de la personne, demande de
// se reconnecter quand la session n'a pas passé le second facteur, et se tait en démonstration.
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { renderScreen, stubApi, stubBrowser, type Rendered } from './renderScreen'
import { PasskeysCard } from '../components/PasskeysCard'

let shown: Rendered | null = null

const item = { id: 'k1', name: 'Téléphone de Chloé', created_at: '2026-12-01T09:00:00Z', last_used_at: null, algorithm: -7 }
const view = (over: Record<string, unknown>) => ({ '/me/passkeys': { items: [item], available: true, fresh: true, maximum: 10, ...over } })

beforeEach(() => {
  vi.spyOn(console, 'error').mockImplementation(() => undefined)
  vi.spyOn(console, 'warn').mockImplementation(() => undefined)
  stubBrowser()
})

afterEach(() => {
  shown?.unmount()
  shown = null
  vi.restoreAllMocks()
})

describe('Carte des passkeys', () => {
  it('liste les passkeys, avec un « Retirer » nommé', async () => {
    stubApi(view({}))
    shown = await renderScreen(<PasskeysCard />, '#/mes-sessions')
    expect(shown.errors).toEqual([])
    const text = shown.container.textContent ?? ''
    expect(text).toContain('Téléphone de Chloé')
    expect(text).toContain('jamais utilisée')
    const remove = shown.container.querySelector('button[aria-label="Retirer la passkey Téléphone de Chloé"]')
    expect(remove).not.toBeNull()
    expect((remove as HTMLButtonElement).disabled).toBe(false)
  })

  it('demande de se reconnecter quand la session n’a pas passé le second facteur', async () => {
    stubApi(view({ fresh: false }))
    shown = await renderScreen(<PasskeysCard />, '#/mes-sessions')
    expect(shown.container.textContent).toContain('reconnectez-vous')
    expect(shown.container.querySelector('[role="alert"]')).not.toBeNull()
    const remove = shown.container.querySelector('button[aria-label^="Retirer la passkey"]') as HTMLButtonElement
    // Bloqué avec son motif (0.7.1, cahier § 3.3) : inerte, et la raison est reliée au bouton
    expect(remove.getAttribute('aria-disabled')).toBe('true')
    const reason = remove.getAttribute('aria-describedby')?.split(' ').map((id) => document.getElementById(id)?.textContent ?? '').join(' ')
    expect(reason).toContain('Reconnectez-vous')
  })

  it('ne propose rien en démonstration', async () => {
    stubApi(view({ items: [], available: false }))
    shown = await renderScreen(<PasskeysCard />, '#/mes-sessions')
    const text = shown.container.textContent ?? ''
    expect(text).toContain('ne s’appliquent pas à la démonstration')
    expect(text).not.toContain('Ajouter une passkey')
  })
})
