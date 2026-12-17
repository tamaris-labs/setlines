// @vitest-environment jsdom
// Onglet Incréments d'un programme Agile à l'échelle (0.6.6), d'après la maquette validée :
// tableau à l'ordinateur, une carte par équipe au téléphone, réglage ou motif selon le serveur.
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import type { ProjectDetail } from '../api'
import type { ScaleOut } from '../api/agile'
import { IncrementsTab } from '../domains/projects/IncrementsTab'
import { renderScreen, stubApi, stubBrowser, type Rendered } from './renderScreen'

const ID = 'prog-1'
const programme = { id: ID, name: 'Services en ligne', kind: 'program', method: 'scrum', agile_scale: true, children: [], access: { can_edit: true } } as unknown as ProjectDetail

// Itération 3 en cours, le jour du test : les dates suivent l'horloge pour que « aujourd'hui » tombe dedans
const iso = (d: Date) => d.toISOString().slice(0, 10)
const shift = (days: number) => iso(new Date(Date.now() + days * 86_400_000))
const iterations = [-30, -16, -2, 12, 26, 40].map((from, i) => ({ number: i + 1, start: shift(from), end: shift(from + 13), ip: i === 5, current: i === 2 }))
const cell = (team: string, n: number, status: string, over = {}) => ({ iteration: n, sprint_id: `${team}-${n}`, name: `Sprint ${n}`, status, start: iterations[n - 1].start, end: iterations[n - 1].end, done_points: status === 'closed' ? 18 : null, aligned: true, ...over })
const scale: ScaleOut = {
  enabled: true,
  available: true,
  reason: null,
  can_edit: true,
  cadence_start: iterations[0].start,
  iteration_count: 5,
  iteration_weeks: 2,
  ip_iteration: true,
  increments: [{ id: 'inc-1', name: '2027-1', start_date: iterations[0].start, end_date: iterations[5].end }],
  increment: { id: 'inc-1', code: 'PI-1', name: '2027-1', start_date: iterations[0].start, end_date: iterations[5].end },
  iterations,
  teams: [
    { id: 't1', name: 'Équipe Démarches', method: 'scrum', manager: 'Claire Martin', off_cadence: false, cells: [cell('t1', 1, 'closed'), cell('t1', 2, 'closed'), cell('t1', 3, 'active'), cell('t1', 4, 'planned'), cell('t1', 5, 'planned')], misaligned: 0 },
    { id: 't2', name: 'Équipe Portail', method: 'scrum', manager: 'Lucie Moreau', off_cadence: false, cells: [cell('t2', 3, 'active'), cell('t2', 4, 'planned'), cell('t2', 5, 'planned', { aligned: false })], misaligned: 1 },
    { id: 't3', name: 'Équipe Support', method: 'kanban', manager: 'Hugo Petit', off_cadence: false, flow_done: 12, flow_doing: 4 },
  ],
  off_cadence: [{ id: 'v1', name: 'Câblage des mairies annexes', method: 'waterfall', manager: null, off_cadence: true, milestone: 'Recette', milestone_date: shift(20) }],
  summary: { current_iteration: 3, iteration_count: 5, stories_done: 41, flow_done: 12, active_sprints: 2, misaligned: 1 },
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

describe('onglet Incréments du programme', () => {
  it('à l’ordinateur : synthèse, colonne de l’itération du jour, itération commune à part, Kanban en bande, hors cadence', async () => {
    stubBrowser(false)
    stubApi({ [`/projects/${ID}/scale`]: scale })
    shown = await renderScreen(<IncrementsTab project={programme} />, `#/projets/${ID}?onglet=increments`)
    expect(shown.errors).toEqual([])
    const text = shown.container.textContent ?? ''
    // Code de l'incrément devant son nom (1.2.1)
    expect(shown.container.querySelector('h2')?.textContent).toBe('PI-1 Incrément 2027-1')
    expect(text).toContain('Itération 3 sur 5 · 41 stories et 12 éléments de flux terminés · 2 sprints en cours · ▲ 1 sprint non aligné')
    const heads = [...shown.container.querySelectorAll('thead th')].map((th) => th.textContent ?? '')
    expect(heads[0]).toBe('Équipe')
    expect(heads[3]).toContain('aujourd’hui')
    expect(heads.at(-1)).toContain('Innovation et planification')
    expect(text).toContain('18 pts livrés')
    expect(text).toContain('non aligné : finit le')
    expect(text).toContain('Flux continu, sans sprint')
    expect(text).toContain('12 éléments terminés depuis le')
    expect(text).toContain('Hors cadence')
    expect(text).toContain('jalon « Recette »')
    expect(text).toContain('Les points restent par équipe : ils ne s’additionnent pas.')
    const buttons = [...shown.container.querySelectorAll('button')].map((b) => b.textContent)
    expect(buttons).toContain('Planifier un incrément')
    // Jamais de nom de méthode commerciale dans l'écran ; « PI-1 » est le code de l'incrément (1.2.1)
    expect(text).not.toMatch(/SAFe|\bPI\b(?!-\d)|\bART\b/)
  })

  it('au téléphone : une carte par équipe, trois itérations, l’alerte gardée visible', async () => {
    stubBrowser(true)
    stubApi({ [`/projects/${ID}/scale`]: scale })
    shown = await renderScreen(<IncrementsTab project={programme} />, `#/projets/${ID}?onglet=increments`)
    expect(shown.errors).toEqual([])
    expect(shown.container.querySelector('table')).toBeNull()
    const cards = [...shown.container.querySelectorAll('section')].filter((s) => s.querySelector('button'))
    expect(cards.map((c) => c.querySelector('button span')?.textContent)).toEqual(['Équipe Démarches', 'Équipe Portail', 'Équipe Support'])
    expect(cards[0].textContent).toContain('Itération 2')
    expect(cards[0].textContent).toContain('Itération 4')
    expect(cards[1].textContent).toContain('Itération 5')
    expect(cards[1].textContent).toContain('non aligné')
    expect(cards[2].textContent).toContain('4 en cours')
  })

  it('sans option possible, le motif du serveur, sans l’action', async () => {
    stubBrowser(false)
    stubApi({ [`/projects/${ID}/scale`]: { ...scale, enabled: false, available: false, can_edit: false, reason: 'Option réservée à un programme sans sous-programme', increment: null, teams: [], summary: null } })
    shown = await renderScreen(<IncrementsTab project={programme} />, `#/projets/${ID}?onglet=increments`)
    expect(shown.container.textContent).toContain('Option réservée à un programme sans sous-programme')
    expect(shown.container.textContent).not.toContain('Régler la cadence')
  })
})
