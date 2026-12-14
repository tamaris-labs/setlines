// @vitest-environment jsdom
// Retour du téléphone A2 (0.8.5) : « je clique sur select les taches ou autre se décalent mais rien
// de selectionnable », puis « la case était cachée dans les taches non affichées ». En mode
// « Sélectionner », au téléphone : les tâches cochables repliées se déplient, toucher la ligne la
// coche, les lignes sans case ne se décalent plus, et les plis reviennent à la sortie.
import { act } from 'react'
import { afterEach, describe, expect, it } from 'vitest'

import type { WorkItem } from '../api'
import { DashboardPage } from '../domains/portfolio/DashboardPage'
import { dashboard, project, week } from './fixtures'
import { renderScreen, stubApi, stubBrowser, type Rendered } from './renderScreen'

let shown: Rendered | null = null
afterEach(() => {
  shown?.unmount()
  shown = null
})

const item = (id: string, over: Partial<WorkItem>): WorkItem => ({
  kind: 'task',
  id,
  title: `Élément ${id}`,
  project_id: project.id,
  project: project.name,
  due: '2026-01-05',
  start: null,
  progress: 10,
  status: null,
  late: true,
  via: 'vous',
  owner: null,
  can_update: true,
  link: `#/projets/${project.id}`,
  labels: [],
  ...over,
})

// « En retard » : trois lignes sans case d'abord, puis deux tâches cochables, au-delà du pli de
// trois lignes du téléphone ; « Plus tard » : une tâche cochable dans un pli fermé
const work: WorkItem[] = [
  item('s1', { kind: 'story', status: 'todo' }),
  item('a1', { kind: 'action', progress: null }),
  item('s2', { kind: 'story', status: 'doing' }),
  item('t1', {}),
  item('t2', {}),
  item('t3', { late: false, due: '2099-01-05' }),
]

const card = () => document.getElementById('carte-my_work')!
const toggle = () => [...card().querySelectorAll('button')].find((b) => b.textContent === 'Sélectionner')!
const boxes = () => [...card().querySelectorAll<HTMLInputElement>('input[type="checkbox"]')].filter((b) => b.getAttribute('aria-label')?.startsWith('Sélectionner : '))
const row = (id: string) => [...card().querySelectorAll<HTMLElement>('[data-work-row]')].find((r) => r.textContent?.includes(`Élément ${id}`))
const later = () => [...card().querySelectorAll('details')].find((d) => d.querySelector('summary')?.textContent?.startsWith('Plus tard'))!

async function click(el: HTMLElement) {
  await act(async () => {
    el.click()
  })
}

async function phone() {
  stubBrowser(true)
  stubApi({ '/dashboard': dashboard, '/portfolio/week': week, '/projects': [project], '/onboarding': null, '/me/time': null, '/labels': { labels: [] }, '/me/load': { allocation_pct: 0, reserve_pct: 0, tasks: 0, months: [] }, '/me/work': work })
  shown = await renderScreen(<DashboardPage />, '#/tableau-de-bord')
}

describe('Mon travail au téléphone : « Sélectionner » (A2)', () => {
  it('déplie les tâches cochables repliées, puis rend les plis à la sortie', async () => {
    await phone()
    expect(row('t1')).toBeUndefined()
    expect(later().open).toBe(false)
    await click(toggle())
    expect(row('t1')).toBeDefined()
    expect(row('t2')).toBeDefined()
    expect(later().open).toBe(true)
    expect(boxes()).toHaveLength(3)
    await click(toggle())
    expect(later().open).toBe(false)
    expect(row('t1')).toBeUndefined()
  })

  it('toucher la ligne d’une tâche la coche', async () => {
    await phone()
    await click(toggle())
    await click(row('t1')!.querySelector<HTMLButtonElement>('button[type="button"]')!)
    expect(boxes().find((b) => b.getAttribute('aria-label') === 'Sélectionner : Élément t1')!.checked).toBe(true)
    expect(card().textContent).toContain('1 tâche sélectionnée')
  })

  it('une ligne sans case ne reçoit pas de cale qui la décale', async () => {
    await phone()
    const before = row('s1')!.querySelector('.min-h-14')!.firstElementChild!.className
    await click(toggle())
    const first = row('s1')!.querySelector('.min-h-14')!.firstElementChild!
    expect(first.className).not.toContain('w-12')
    // La cale éventuelle n'existe qu'à l'ordinateur (masquée au téléphone)
    if (first.tagName === 'SPAN') expect(first.className).toMatch(/\bhidden\b/)
    else expect(first.className).toBe(before)
  })
})
