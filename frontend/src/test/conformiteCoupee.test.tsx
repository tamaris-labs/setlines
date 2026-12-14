// @vitest-environment jsdom
// Module Conformité coupé (1.0.6, propriétaire, 12/12) : aucune trace dans l'interface et aucun
// appel aux routes de conformité, profil par profil (administration, membre, invité).
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { act } from 'react'

import { fakeMe, renderScreen, stubApi, stubBrowser, type Rendered } from './renderScreen'
import { budget, dashboard, plan, project, PROJECT_ID, summary, week } from './fixtures'
import { DashboardPage } from '../domains/portfolio/DashboardPage'
import { ProjectPage } from '../domains/projects/ProjectPage'
import { CommitteesPage } from '../domains/governance/CommitteesPage'
import { SetupPage } from '../domains/organisation/SetupPage'
import { askLaunch, LaunchHost } from '../components/LaunchDialog'

let shown: Rendered | null = null

const compliance = {
  enabled: true,
  can_check: false,
  health: 'blocked',
  missing_required: 1,
  documents: [],
  checklists: [{ template_id: 't1', name: 'NIS 2', gate: 'launch', mode: 'block', done: 0, total: 1, missing_required: 1, summary: '0/1', points: [] }],
}

const data = {
  '/dashboard': dashboard,
  '/portfolio/week': week,
  '/projects': [project],
  [`/projects/${PROJECT_ID}`]: { ...project, status: 'draft' },
  [`/projects/${PROJECT_ID}/budget`]: budget,
  [`/projects/${PROJECT_ID}/plan`]: plan,
  [`/projects/${PROJECT_ID}/compliance`]: compliance,
  '/compliance/portfolio': { enabled: true, active: true, followed: 1, projects: [{ id: PROJECT_ID, name: project.name, health: 'blocked', templates: ['NIS 2'], gate: 'launch' }] },
  '/portfolio/summary': summary,
  '/onboarding': null,
  '/me/time': null,
  [`/context/project/${PROJECT_ID}`]: null,
  [`/projects/${PROJECT_ID}/projection`]: null,
  [`/projects/${PROJECT_ID}/benefits`]: null,
  [`/projects/${PROJECT_ID}/team-demand`]: null,
  [`/projects/${PROJECT_ID}/dependencies`]: null,
}

const off = { hidden_modules: ['compliance'] }
const profiles = [
  ['l’administration', { ...fakeMe, ...off }],
  ['un membre', { ...fakeMe, ...off, is_admin: false, tenant_role: 'member', top_role: 'member', user: { ...fakeMe.user, role: 'member' } }],
  ['un invité', { ...fakeMe, ...off, is_admin: false, is_member: false, account_type: 'guest', tenant_role: 'guest', top_role: 'guest' }],
] as const

beforeEach(() => {
  vi.spyOn(console, 'error').mockImplementation(() => undefined)
  vi.spyOn(console, 'warn').mockImplementation(() => undefined)
  stubBrowser(false)
})

afterEach(() => {
  shown?.unmount()
  shown = null
  vi.restoreAllMocks()
})

const screens = [
  ['le tableau de bord', () => <DashboardPage />, '#/tableau-de-bord'],
  ['la fiche projet', () => <ProjectPage id={PROJECT_ID} />, `#/projets/${PROJECT_ID}`],
  ['les comités', () => <CommitteesPage />, '#/comites'],
] as const

describe('Conformité coupée (1.0.6) : aucune trace ni appel', () => {
  describe.each(profiles)('pour %s', (_, me) => {
    it.each(screens)('%s', async (_name, screen, hash) => {
      const calls = stubApi({ ...data, '/auth/me': me })
      shown = await renderScreen(screen(), hash)
      await act(async () => {})
      expect(calls.filter((u) => u.includes('/compliance'))).toEqual([])
      expect(shown.container.querySelector('#conformite')).toBeNull()
      expect(shown.container.textContent).not.toMatch(/conformité|NIS 2/i)
    })

    it('Réglages : ni onglet ni appel', async () => {
      const calls = stubApi({ ...data, '/auth/me': me })
      shown = await renderScreen(<SetupPage />, '#/reglages?section=conformite')
      await act(async () => {})
      expect(calls.filter((u) => u.includes('/compliance'))).toEqual([])
      expect([...shown.container.querySelectorAll('[role="tab"]')].map((t) => t.textContent)).not.toContain('Conformité')
    })
  })

  it('le lancement demande une simple confirmation, sans appel à la conformité', async () => {
    const calls = stubApi({ ...data, '/auth/me': profiles[0][1] })
    shown = await renderScreen(<LaunchHost />, '#/')
    let asked: Promise<boolean> | undefined
    await act(async () => {
      asked = askLaunch(PROJECT_ID, project.name, false)
    })
    expect(calls.filter((u) => u.includes('/compliance'))).toEqual([])
    expect(document.body.textContent).toContain(`Lancer « ${project.name} »`)
    expect(document.body.textContent).not.toMatch(/conformité|Bloqué/i)
    expect(asked).toBeDefined()
  })
})
