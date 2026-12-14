// @vitest-environment jsdom
// Un seul repli, un seul titre (0.7.1, retour du propriétaire) : au téléphone, « Ma semaine »
// était repliée deux fois au tableau de bord, son propre <details> dans le pli « Ma semaine,
// temps passés ». Dans un pli (BoardFold), la carte ne pose plus le sien.
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { renderScreen, stubApi, stubBrowser, type Rendered } from './renderScreen'
import { BoardFold } from '../domains/portfolio/BoardFold'
import { MyWeek } from '../domains/portfolio/MyWeek'

let shown: Rendered | null = null

const day = (d: Date) => d.toISOString().slice(0, 10)
const days = Array.from({ length: 5 }, (_, i) => day(new Date(Date.now() + i * 86400000)))
const week = {
  days,
  rows: [{ task_id: 't1', task: 'Recette du portail', project_id: 'p1', project: 'Portail citoyen', required: true, cells: {} }],
  missing: [],
  totals: {},
}

beforeEach(() => {
  vi.spyOn(console, 'error').mockImplementation(() => undefined)
  stubBrowser(true)
  stubApi({ '/me/time': week })
})

afterEach(() => {
  shown?.unmount()
  shown = null
  vi.restoreAllMocks()
})

const summaries = () => [...document.querySelectorAll('summary')].map((s) => s.textContent?.replace('›', '').trim())

describe('Ma semaine au téléphone : un seul repli', () => {
  it('seule, elle se replie sous son titre', async () => {
    shown = await renderScreen(<MyWeek fold />, '#/')
    expect(shown.container.querySelectorAll('details')).toHaveLength(1)
    expect(summaries()).toEqual(['Ma semaine · temps passés'])
  })

  it('dans le pli du tableau de bord, elle ne pose pas un second repli ni un second titre', async () => {
    shown = await renderScreen(<BoardFold title="Ma semaine, temps passés"><MyWeek fold /></BoardFold>, '#/')
    expect(shown.container.querySelectorAll('details')).toHaveLength(1)
    expect(shown.container.querySelectorAll('details details')).toHaveLength(0)
    expect(summaries()).toEqual(['Ma semaine, temps passés'])
  })
})
