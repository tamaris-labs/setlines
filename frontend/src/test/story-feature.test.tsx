// @vitest-environment jsdom
// Champ « Feature » de la fiche d'une story (0.6.7) : la valeur choisie part au serveur, même
// quand l'appel est différé (vérification par profils de la 0.6.7 : le champ revenait à
// « Sans feature », la valeur étant relue après que le champ contrôlé avait repris l'ancienne).
import { act } from 'react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { api, type AgileData, type StoryItem } from '../api'
import { FeatureSelect } from '../domains/agile/StoryDialog'
import { renderScreen, stubApi, stubBrowser, type Rendered } from './renderScreen'

const data = { features: [{ id: 'f1', name: 'Compte usager unique', enabler: false }, { id: 'f2', name: 'Supervision', enabler: true }] } as unknown as AgileData
const story = { id: 's1', feature_id: null } as unknown as StoryItem

let shown: Rendered | null = null
beforeEach(() => {
  vi.spyOn(console, 'error').mockImplementation(() => undefined)
})
afterEach(() => {
  shown?.unmount()
  shown = null
  vi.restoreAllMocks()
})

describe('champ « Feature » de la fiche d’une story', () => {
  it('envoie la feature choisie, même si l’appel part après le rendu', async () => {
    stubBrowser(false)
    stubApi({})
    const patch = vi.spyOn(api.agile, 'patchStory').mockResolvedValue({} as AgileData)
    const deferred: (() => Promise<AgileData>)[] = []
    shown = await renderScreen(<FeatureSelect data={data} story={story} edit run={(fn) => (deferred.push(fn), Promise.resolve(true))} />, '#/')
    const select = shown.container.querySelector('select') as HTMLSelectElement
    expect(select.textContent).toContain('Supervision (catalyseur)')
    await act(async () => {
      select.value = 'f2'
      select.dispatchEvent(new Event('change', { bubbles: true }))
    })
    expect(deferred).toHaveLength(1)
    await act(async () => {
      await deferred[0]()
    })
    expect(patch).toHaveBeenCalledWith('s1', { feature_id: 'f2' })
  })
})
