import { QueryClient } from '@tanstack/react-query'
import { describe, expect, it } from 'vitest'

import { replaceQueryData } from './queries'

/** #160 : la liste demandée à l'ouverture de l'écran revenait après l'ajout et l'écrasait. */
describe('réponse d’une écriture contre une lecture en vol', () => {
  const slowList = (qc: QueryClient, key: string[], old: string[]) => {
    let resolve!: (v: string[]) => void
    const pending = qc.fetchQuery({ queryKey: key, queryFn: () => new Promise<string[]>((r) => (resolve = r)) }).catch(() => undefined)
    return { finish: () => resolve(old), pending }
  }

  it('sans précaution, la lecture en vol écrase la liste à jour (le défaut)', async () => {
    const qc = new QueryClient()
    const key = ['admin', 'people']
    const slow = slowList(qc, key, ['Sophie'])
    qc.setQueryData(key, ['Sophie', 'Paul'])
    slow.finish()
    await slow.pending
    expect(qc.getQueryData(key)).toEqual(['Sophie'])
  })

  it('replaceQueryData annule la lecture en vol : la liste à jour reste', async () => {
    const qc = new QueryClient()
    const key = ['admin', 'people']
    const slow = slowList(qc, key, ['Sophie'])
    await replaceQueryData(qc, key, ['Sophie', 'Paul'])
    slow.finish()
    await slow.pending
    expect(qc.getQueryData(key)).toEqual(['Sophie', 'Paul'])
  })
})
