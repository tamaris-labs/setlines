import { QueryClient } from '@tanstack/react-query'
import { describe, expect, it } from 'vitest'
import type { Plan } from '../api'
import { storePlan } from './planCache'

describe('écriture du planning (#302, USA-18)', () => {
  it('fait relire l’avancement du projet, la liste et la synthèse du portefeuille', async () => {
    const qc = new QueryClient()
    for (const key of [['project', 'p1'], ['projects'], ['summary'], ['map', null], ['project', 'p2']]) qc.setQueryData(key, { stale: false })
    await storePlan(qc, 'p1', { tasks: [] } as unknown as Plan)
    const stale = (key: unknown[]) => qc.getQueryCache().find({ queryKey: key })?.state.isInvalidated
    expect([stale(['project', 'p1']), stale(['projects']), stale(['summary']), stale(['map', null])]).toEqual([true, true, true, true])
    expect(stale(['project', 'p2'])).toBe(false)
    expect(qc.getQueryData(['plan', 'p1'])).toEqual({ tasks: [] })
  })
})
