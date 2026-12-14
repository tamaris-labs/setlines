// @vitest-environment jsdom
// Pli « Ma semaine, temps passés » vide (1.1.1, retour du propriétaire du 13/12 sur Claire Morel) :
// le tableau de bord posait le pli même quand la carte ne rendait rien (aucune tâche à saisir
// cette semaine). Vide, il reste absent ; avec une tâche à saisir, il est là.
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { renderScreen, stubApi, stubBrowser, type Rendered } from './renderScreen'
import { dashboard, week } from './fixtures'
import { DashboardPage } from '../domains/portfolio/DashboardPage'

let shown: Rendered | null = null

const days = ['2026-12-14', '2026-12-15', '2026-12-16', '2026-12-17', '2026-12-18']
const timeWeek = (rows: unknown[]) => ({ days, rows, missing: [], totals: {}, weeks: [] })
const row = { task_id: 't1', task: 'Recette du portail', project_id: 'p1', project: 'Portail citoyen', required: false, cells: {} }

beforeEach(() => {
  vi.spyOn(console, 'error').mockImplementation(() => undefined)
  stubBrowser(false)
})

afterEach(() => {
  shown?.unmount()
  shown = null
  vi.restoreAllMocks()
})

const folds = () => [...document.querySelectorAll('summary')].map((s) => s.textContent?.replace('›', '').trim())

describe('pli « Ma semaine, temps passés » du tableau de bord', () => {
  it('absent quand la semaine n’a aucune tâche à saisir', async () => {
    stubApi({ '/dashboard': dashboard, '/portfolio/week': week, '/onboarding': null, '/me/time': timeWeek([]) })
    shown = await renderScreen(<DashboardPage />, '#/')
    expect(shown.errors).toEqual([])
    expect(folds()).toContain('Tout ce qui est à traiter')
    expect(folds()).not.toContain('Ma semaine, temps passés')
  })

  it('présent quand une tâche attend ses temps', async () => {
    stubApi({ '/dashboard': dashboard, '/portfolio/week': week, '/onboarding': null, '/me/time': timeWeek([row]) })
    shown = await renderScreen(<DashboardPage />, '#/')
    expect(shown.errors.map((e) => String(e.stack).split('\n').slice(0, 5).join(' | '))).toEqual([])
    expect(folds()).toContain('Ma semaine, temps passés')
  })
})
