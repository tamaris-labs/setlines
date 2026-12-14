// @vitest-environment jsdom
// « Features et objectifs » d'un incrément (0.6.7), d'après la maquette validée : tableau des
// features (état en texte, « En retard » en gras), objectifs par équipe, clôture ; au téléphone,
// features en liste et objectifs repliés, sans la répartition de la capacité.
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import type { ProjectDetail } from '../api'
import type { ContentOut } from '../api/agile'
import { IncrementContent } from '../domains/projects/IncrementContent'
import { renderScreen, stubApi, stubBrowser, type Rendered } from './renderScreen'
import { proPresente } from './socle'

const ID = 'prog-1'
const programme = { id: ID, name: 'Services en ligne', kind: 'program', children: [], access: { can_edit: true } } as unknown as ProjectDetail
const feature = (id: string, name: string, state: 'upcoming' | 'ongoing' | 'late' | 'done', done: number, total: number, over = {}) => ({
  id,
  name,
  benefit: null,
  enabler: false,
  reason: null,
  iteration: 3,
  owner_id: null,
  owner: null,
  description: null,
  teams: ['Équipe Démarches', 'Équipe Portail'],
  stories_done: done,
  stories_total: total,
  state,
  state_label: '',
  ...over,
})
const content: ContentOut = {
  increment_id: 'inc-1',
  increment: '2027-1',
  start_date: '2027-01-04',
  end_date: '2027-03-28',
  closed_at: null,
  demo: { task_id: 'm1', name: 'Démonstration de l’incrément', day: '2027-03-12' },
  iterations: [1, 2, 3, 4, 5].map((n) => ({ number: n, end: `2027-0${Math.ceil(n / 2) + 1}-1${n}` })),
  can_edit: true,
  features: [
    feature('f1', 'Demande de service en ligne', 'ongoing', 9, 14),
    feature('f2', 'Compte client unique', 'late', 2, 9),
    feature('f3', 'Supervision des services en ligne', 'done', 2, 2, { enabler: true, reason: 'exploitation', teams: ['Équipe Support'] }),
  ],
  enablers: 1,
  teams: [
    { id: 't1', name: 'Équipe Démarches', predictability: null, can_write: true, objectives: [{ id: 'o1', text: 'Demande ouverte aux clients', committed: true, planned_value: 8, actual_value: null }] },
    { id: 't2', name: 'Équipe Portail', predictability: null, can_write: true, objectives: [] },
  ],
}

let shown: Rendered | null = null
beforeEach(() => {
  vi.spyOn(console, 'error').mockImplementation(() => undefined)
  vi.spyOn(console, 'warn').mockImplementation(() => undefined)
})
afterEach(() => {
  shown?.unmount()
  shown = null
  vi.restoreAllMocks()
})

describe('features et objectifs d’un incrément', () => {
  it('à l’ordinateur : tableau des features, état en texte, objectifs par équipe, clôture', async () => {
    stubBrowser(false)
    stubApi({ [`/projects/${ID}/scale/content`]: content })
    shown = await renderScreen(<IncrementContent project={programme} incrementId="inc-1" mobile={false} />, `#/projets/${ID}?onglet=increments`)
    expect(shown.errors).toEqual([])
    const text = shown.container.textContent ?? ''
    expect(text).toContain('3 dans cet incrément, dont 1 catalyseur')
    expect(text).toContain('9 sur 14')
    expect(text).toContain('catalyseur · exploitation')
    const late = [...shown.container.querySelectorAll('td')].find((td) => td.textContent === 'En retard')
    expect(late?.className).toContain('font-semibold')
    expect(text).toContain('Démonstration le')
    expect(text).toContain('Prévisibilité non calculée')
    expect(text).toContain('aucune moyenne entre équipes')
    const buttons = [...shown.container.querySelectorAll('button')].map((b) => b.textContent)
    expect(buttons).toContain('Nouvelle feature')
    expect(buttons).toContain('Clôturer l’incrément…')
    expect(buttons).toContain('Ajouter un objectif')
    // Jamais de nom de méthode commerciale dans l'écran
    expect(text).not.toMatch(/SAFe|\bPI\b|\bART\b/)
  })

  it('au téléphone : features en liste, objectifs repliés, sans la répartition de la capacité', async () => {
    stubBrowser(true)
    stubApi({ [`/projects/${ID}/scale/content`]: content })
    shown = await renderScreen(<IncrementContent project={programme} incrementId="inc-1" mobile />, `#/projets/${ID}?onglet=increments`)
    expect(shown.errors).toEqual([])
    expect(shown.container.querySelector('table')).toBeNull()
    expect(shown.container.querySelectorAll('details').length).toBe(2)
    const text = shown.container.textContent ?? ''
    expect(text).toContain('En retard · 2 sur 9 stories')
    // La répartition de la capacité vient de la version Pro : sans elle, rien à renvoyer à l'ordinateur
    if (proPresente) expect(text).toContain('La répartition de la capacité reste sur ordinateur et tablette.')
    else expect(text).not.toContain('répartition de la capacité')
    expect(text).not.toContain('Modifier la répartition')
  })
})
