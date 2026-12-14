// @vitest-environment jsdom
// Lien avec le dépôt de code coupé : la première fiche de tâche le demande, les suivantes non
// (plus de 404 ou de réponse vide à chaque ouverture, bruit de console du balayage 0.7.1).
import { useEffect, useState } from 'react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { renderScreen, stubApi, stubBrowser, type Rendered } from '../test/renderScreen'
import { TaskCodeRefs } from './TaskCodeRefs'

let shown: Rendered | null = null

beforeEach(() => {
  vi.spyOn(console, 'error').mockImplementation(() => undefined)
  stubBrowser()
})

afterEach(() => {
  shown?.unmount()
  shown = null
  vi.restoreAllMocks()
})

// Deuxième fiche, montée une fois la première lue
function Later() {
  const [ready, setReady] = useState(false)
  useEffect(() => {
    const t = setTimeout(() => setReady(true), 30)
    return () => clearTimeout(t)
  }, [])
  return ready ? <TaskCodeRefs taskId="t2" /> : null
}

const codeCalls = (calls: string[]) => calls.filter((c) => /^\/tasks\/[^/]+\/code$/.test(c.split('?')[0]))

describe('Dépôt de code d’une tâche', () => {
  it('lien coupé : une seule demande pour toutes les fiches ouvertes ensuite', async () => {
    const calls = stubApi({ '/tasks/t1/code': { enabled: false, task_ref: 'T1', refs: [] }, '/tasks/t2/code': { enabled: false, task_ref: 'T2', refs: [] } })
    shown = await renderScreen(
      <>
        <TaskCodeRefs taskId="t1" />
        <Later />
      </>,
    )
    expect(codeCalls(calls)).toEqual(['/tasks/t1/code'])
  })
})
