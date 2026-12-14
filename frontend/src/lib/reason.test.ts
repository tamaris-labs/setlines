import { afterEach, describe, expect, it, vi } from 'vitest'

import { api, ApiError, isStale, needsReason, onReasonNeeded } from '../api'
import { isDeclined, withReason } from './reason'

const refusal = () => new ApiError(422, 'Indiquez le motif', null, false, true)

describe('motif demandé par le serveur', () => {
  it('ne demande rien quand l’enregistrement passe', async () => {
    const ask = vi.fn()
    const run = vi.fn().mockResolvedValue('ok')
    await expect(withReason(run, ask)).resolves.toBe('ok')
    expect(ask).not.toHaveBeenCalled()
    expect(run).toHaveBeenCalledTimes(1)
  })

  it('demande le motif une fois et renvoie la même requête avec lui', async () => {
    const run = vi.fn().mockRejectedValueOnce(refusal()).mockResolvedValueOnce('ok')
    const ask = vi.fn().mockResolvedValue('Livraison du lot charpente')
    await expect(withReason(run, ask)).resolves.toBe('ok')
    expect(ask).toHaveBeenCalledTimes(1)
    expect(run.mock.calls).toEqual([[undefined], ['Livraison du lot charpente']])
  })

  it('renoncer au motif annule le geste, sans message', async () => {
    const run = vi.fn().mockRejectedValue(refusal())
    const error = await withReason(run, async () => null).catch((e: unknown) => e)
    expect(isDeclined(error)).toBe(true)
    expect((error as Error).message).not.toBe('')
    expect(run).toHaveBeenCalledTimes(1)
  })

  it('un motif déjà donné (annulation) part tout de suite, sans nouvelle question', async () => {
    const ask = vi.fn()
    const run = vi.fn().mockResolvedValue('ok')
    await withReason(run, ask, 'Devis révisé')
    expect(run).toHaveBeenCalledWith('Devis révisé')
    expect(ask).not.toHaveBeenCalled()
  })

  it('laisse passer les autres refus', async () => {
    const stale = new ApiError(409, 'Modifié par quelqu’un d’autre', null, true)
    const ask = vi.fn()
    await expect(withReason(() => Promise.reject(stale), ask)).rejects.toBe(stale)
    expect(ask).not.toHaveBeenCalled()
  })
})

describe('refus du serveur lus par le client', () => {
  afterEach(() => vi.unstubAllGlobals())
  const answer = (status: number, headers: Record<string, string>, detail: string) =>
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(JSON.stringify({ detail }), { status, headers })))

  it('409 avec X-Setline-Stale : fiche changée depuis la lecture', async () => {
    answer(409, { 'X-Setline-Stale': '1' }, 'Ce projet a été modifié')
    const error = await api.project.patch('p1', { objective: 'x' }, 3).catch((e) => e)
    expect(isStale(error)).toBe(true)
    expect(needsReason(error)).toBe(false)
  })

  it('422 avec X-Setline-Reason : le motif manque', async () => {
    answer(422, { 'X-Setline-Reason': '1' }, 'Indiquez le motif')
    const error = await api.plan.apply('p1', { updates: [], add_dependencies: [], remove_dependencies: [] }).catch((e) => e)
    expect(needsReason(error)).toBe(true)
    expect(isStale(error)).toBe(false)
  })

  const refused = () => new Response(JSON.stringify({ detail: 'Indiquez le motif' }), { status: 422, headers: { 'X-Setline-Reason': '1' } })
  const body = (n: number) => JSON.parse(((fetch as ReturnType<typeof vi.fn>).mock.calls[n][1] as RequestInit).body as string)

  it('toute écriture refusée sans motif est renvoyée avec lui, une seule question', async () => {
    const fetchMock = vi.fn().mockResolvedValueOnce(refused()).mockResolvedValueOnce(new Response('{}', { status: 200 }))
    vi.stubGlobal('fetch', fetchMock)
    const ask = vi.fn().mockResolvedValue('Lot repris')
    onReasonNeeded(ask)
    await api.plan.add('p1', { name: 'Essai', kind: 'task', start_date: '2027-01-04' })
    expect(ask).toHaveBeenCalledTimes(1)
    expect(fetchMock).toHaveBeenCalledTimes(2)
    expect(body(1)).toMatchObject({ name: 'Essai', reason: 'Lot repris' })
    onReasonNeeded(null)
  })

  it('une suppression sans corps part avec le motif seul', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValueOnce(refused()).mockResolvedValueOnce(new Response('{}', { status: 200 })))
    onReasonNeeded(async () => 'Devis révisé')
    await api.plan.remove('t1')
    expect(body(1)).toEqual({ reason: 'Devis révisé' })
    onReasonNeeded(null)
  })

  it('renoncer au motif annule l’écriture sans la renvoyer', async () => {
    const fetchMock = vi.fn().mockResolvedValue(refused())
    vi.stubGlobal('fetch', fetchMock)
    onReasonNeeded(async () => null)
    const error = await api.plan.remove('t1').catch((e: unknown) => e)
    expect(isDeclined(error)).toBe(true)
    expect(fetchMock).toHaveBeenCalledTimes(1)
    onReasonNeeded(null)
  })

  it('le Gantt garde la main : plan.apply n’est pas rejoué par api.ts', async () => {
    const ask = vi.fn()
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(refused()))
    onReasonNeeded(ask)
    const error = await api.plan.apply('p1', { updates: [], add_dependencies: [], remove_dependencies: [] }).catch((e: unknown) => e)
    expect(needsReason(error)).toBe(true)
    expect(ask).not.toHaveBeenCalled()
    onReasonNeeded(null)
  })

  it('la fiche envoie la version lue en If-Match', async () => {
    answer(200, {}, 'ok')
    await api.project.patch('p1', { objective: 'x' }, 3).catch(() => undefined)
    const init = (fetch as ReturnType<typeof vi.fn>).mock.calls[0][1] as RequestInit
    expect((init.headers as Record<string, string>)['If-Match']).toBe('3')
  })
})
