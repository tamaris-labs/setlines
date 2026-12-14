import { createElement } from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { api, ApiError } from '../api'
import { RateLimited } from '../components/RateLimited'
import { describeError } from './apiError'
import { parseRetryAfter, tooManyRequests } from './rateLimit'

/** Réponse 429 (rc.25, B-04, S-07) : « trop de demandes, réessayez dans N s », pas une panne. */
describe('Retry-After', () => {
  it('lit des secondes ou une date, bornées', () => {
    expect(parseRetryAfter('42')).toBe(42)
    expect(parseRetryAfter(' 7 ')).toBe(7)
    expect(parseRetryAfter('0')).toBe(1)
    expect(parseRetryAfter('999999')).toBe(3600)
    const now = Date.parse('2026-11-06T10:00:00Z')
    expect(parseRetryAfter('Fri, 06 Nov 2026 10:00:30 GMT', now)).toBe(30)
    expect(parseRetryAfter(null)).toBeNull()
    expect(parseRetryAfter('bientôt')).toBeNull()
  })

  it('annonce le délai, ou « un instant » sans délai', () => {
    expect(tooManyRequests(42)).toBe('Trop de demandes : réessayez dans 42 s')
    expect(tooManyRequests(null)).toBe('Trop de demandes : réessayez dans un instant')
  })

  it('garde un refus du serveur tel quel, et message dédié pour un 429 sans texte', () => {
    expect(describeError(429, 'Limite de questions atteinte', 'x', null)).toBe('Limite de questions atteinte')
    // Le délai s'ajoute au texte du serveur quand l'en-tête le donne (0.7.1)
    expect(describeError(429, 'Limite de questions atteinte', 'x', 5)).toMatch(/^Limite de questions atteinte — .*5/)
    expect(describeError(429, null, 'x', 12)).toBe('Trop de demandes : réessayez dans 12 s')
  })
})

describe('429 de l’API', () => {
  afterEach(() => vi.unstubAllGlobals())

  it('porte le délai de l’en-tête Retry-After dans l’erreur', async () => {
    vi.stubGlobal('fetch', async () => new Response('', { status: 429, headers: { 'Retry-After': '42' } }))
    const error = await api.auth.me().then(
      () => null,
      (e: unknown) => e,
    )
    expect(error).toBeInstanceOf(ApiError)
    expect((error as ApiError).status).toBe(429)
    expect((error as ApiError).retryAfter).toBe(42)
    expect((error as ApiError).message).toBe('Trop de demandes : réessayez dans 42 s')
  })
})

describe('écran « trop de demandes »', () => {
  it('affiche le message avec N, distinct de l’écran de panne', () => {
    const html = renderToStaticMarkup(createElement(RateLimited, { seconds: 42, onRetry: () => {} }))
    expect(html).toContain('Trop de demandes : réessayez dans 42 s')
    expect(html).not.toContain('ne répond pas')
    expect(html).toContain('disabled=""')
  })

  it('sans délai connu : « dans un instant », sans compte à rebours', () => {
    const html = renderToStaticMarkup(createElement(RateLimited, { seconds: null, onRetry: () => {} }))
    expect(html).toContain('Trop de demandes : réessayez dans un instant')
    expect(html).not.toContain('disabled=""')
  })
})
