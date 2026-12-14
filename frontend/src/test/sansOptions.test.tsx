// @vitest-environment jsdom
// Simple et cohérent sans les options (0.4.1, plan § 7) : en taille Équipe ou module coupé, aucun
// Gantt multi-projets ni lien vers lui, le Planning inchangé ; le « + » de saisie rapide ne dépend
// que du droit de créer une tâche.
import { afterEach, describe, expect, it } from 'vitest'

import { MyLoadStrip } from '../components/PersonLoad'
import { PageTitle } from '../components/ui/PageTitle'
import { PlanningPage } from '../domains/planning/PlanningPage'
import { TeamsPage } from '../domains/resources/TeamsPage'
import { PRESETS } from '../lib/modules'
import { PROJECT_ID, plan, project } from './fixtures'
import { fakeMe, renderScreen, stubApi, stubBrowser, type Rendered } from './renderScreen'

let shown: Rendered | null = null
afterEach(() => {
  shown?.unmount()
  shown = null
})

const three = [PROJECT_ID, 'p2', 'p3'].map((id, k) => ({ ...project, id, name: `Projet ${k + 1}` }))
const single = {
  [`/projects/${PROJECT_ID}`]: project,
  [`/projects/${PROJECT_ID}/plan`]: plan,
  [`/context/project/${PROJECT_ID}`]: null,
  [`/projects/${PROJECT_ID}/dependencies`]: null,
  '/onboarding': null,
}
const multi = {
  start: '2026-06-01',
  end: '2027-05-31',
  projects: three.map((p) => ({ id: p.id, name: p.name, parent_id: null, kind: 'project', method: 'predictive', weather: 'calm', start_date: p.start_date, end_date: p.end_date, progress: 10, has_plan: true, open: false, can_edit: true })),
  items: [],
  links: [{ predecessor_id: PROJECT_ID, successor_id: 'p2' }],
}

async function planning(me: object) {
  stubBrowser(false)
  const calls = stubApi({ '/auth/me': { ...fakeMe, ...me }, '/projects': three, ...single, '/planning/multi': multi })
  shown = await renderScreen(<PlanningPage />, '#/planning')
  const switcher = shown.container.querySelector('[aria-label="Vue du planning"]')
  return { calls, switcher }
}

describe('Gantt multi-projets selon les options (plan § 7)', () => {
  it('proposé dès trois projets planifiés, liés ou non (0.4.2)', async () => {
    const { switcher } = await planning({})
    expect(shown?.errors).toEqual([])
    expect(switcher?.textContent).toContain('Plusieurs projets')
    shown?.unmount()
    stubBrowser(false)
    stubApi({ '/projects': three, ...single, '/planning/multi': { ...multi, links: [] } })
    shown = await renderScreen(<PlanningPage />, '#/planning')
    expect(shown.container.querySelector('[aria-label="Vue du planning"]')?.textContent).toContain('Plusieurs projets')
  })

  it('Onglet Planning d’un programme : la vue s’ouvre filtrée sur le programme (0.4.2, lot 7)', async () => {
    stubBrowser(false)
    const calls = stubApi({ '/projects': three, ...single, '/planning/multi': multi })
    shown = await renderScreen(<PlanningPage />, `#/planning?programme=${PROJECT_ID}`)
    expect(shown.errors).toEqual([])
    expect(calls.some((c) => c.startsWith('/planning/multi') && c.includes(`program_id=${PROJECT_ID}`))).toBe(true)
  })

  it('taille Équipe : le module est masqué, rien n’est demandé ni proposé', async () => {
    expect(PRESETS.equipe).toContain('planning_multi')
    const { calls, switcher } = await planning({ hidden_modules: PRESETS.equipe })
    expect(switcher).toBeNull()
    expect(calls.some((c) => c.startsWith('/planning/multi'))).toBe(false)
    expect(shown?.container.textContent).not.toContain('Plusieurs projets')
  })

  it('module coupé seul : le Planning reste celui d’un projet', async () => {
    const { calls, switcher } = await planning({ hidden_modules: ['planning_multi'] })
    expect(switcher).toBeNull()
    expect(calls.some((c) => c.startsWith('/planning/multi'))).toBe(false)
  })

  it('invité ou prestataire : rien de nouveau', async () => {
    const { calls, switcher } = await planning({ is_member: false, account_type: 'guest' })
    expect(switcher).toBeNull()
    expect(calls.some((c) => c.startsWith('/planning/multi'))).toBe(false)
  })
})

describe('« + Nouvelle tâche » selon le seul droit de créer (plan § 7)', () => {
  const plus = () => [...(shown?.container.querySelectorAll('button') ?? [])].filter((b) => b.getAttribute('aria-label') === 'Nouvelle tâche (saisie rapide)')

  it('à l’ordinateur, dans l’en-tête d’un écran sans action, pour qui peut créer', async () => {
    stubBrowser(false)
    stubApi({ '/projects': [project], '/auth/me': { ...fakeMe, hidden_modules: PRESETS.equipe } })
    shown = await renderScreen(<PageTitle title="Projets" />, '#/projets')
    expect(plus()).toHaveLength(1)
  })

  it('lecteur sans projet modifiable : aucun « + »', async () => {
    stubBrowser(false)
    stubApi({ '/projects': [{ ...project, access: { ...project.access, can_edit: false, role: 'reader' } }] })
    shown = await renderScreen(<PageTitle title="Projets" />, '#/projets')
    expect(plus()).toHaveLength(0)
  })

  it('écran de réglages : pas de « + » de repli', async () => {
    stubBrowser(false)
    stubApi({ '/projects': [project] })
    shown = await renderScreen(<PageTitle title="Réglages" />, '#/parametrage')
    expect(plus()).toHaveLength(0)
  })
})

describe('« + Nouvelle tâche » : membres seulement (vérification 0.4.1)', () => {
  it('un invité responsable d’un projet n’a pas de « + », ni à l’ordinateur ni au téléphone', async () => {
    stubBrowser(false)
    stubApi({ '/projects': [project], '/auth/me': { ...fakeMe, is_member: false, account_type: 'guest' } })
    shown = await renderScreen(<PageTitle title="Agenda" />, '#/agenda')
    expect([...(shown.container.querySelectorAll('button') ?? [])].filter((b) => b.getAttribute('aria-label') === 'Nouvelle tâche (saisie rapide)')).toHaveLength(0)
  })
})

// Charge par personne (0.4.2, plan § 8) : l'alerte et les trois chiffres ne viennent qu'avec
// l'Arbitrage (taille Portefeuille) ; en taille Équipe, « Ma charge » tient en un chiffre, et
// seulement pour qui a des tâches.
describe('Charge par personne selon les options (0.4.2, plan § 8)', () => {
  const team = (id: string, name: string) => ({ id, name, org_unit: null, members: 4, is_member: true, is_lead: false, load: 10, capacity: 20, late: 0, due_soon: 0 })
  const week = (load: number) => ({ week: '2026-11-30', load, capacity: 5 })
  const over = { user_id: 'u1', name: 'Céline Marquet', work_pct: 100, work_days: null, weeks: [week(7), week(7)], peak_pct: 140, over_weeks: 2, teams: [] }
  const fixtures = { '/teams': [team('t1', 'Infrastructure'), team('t2', 'Études')], '/load/people': { threshold: 100, people: [over], teams: [], scope: 'all' }, '/load/teams': [], '/teams/demand': { start: '2026-11-01', months: 6, units: [], teams: [] } }

  async function teams(me: object) {
    stubBrowser(false)
    const calls = stubApi({ '/auth/me': { ...fakeMe, ...me }, ...fixtures })
    shown = await renderScreen(<TeamsPage />, '#/equipes?liste')
    return calls
  }

  it('taille Portefeuille : alerte de surcharge et trois chiffres', async () => {
    const calls = await teams({})
    expect(shown?.errors).toEqual([])
    expect(shown?.container.textContent).toContain('Une personne au-delà de 100 %')
    expect(calls).toContain('/load/teams')
    expect(shown?.container.textContent).toContain('Par personne')
  })

  it('taille Structure, sans Arbitrage : ni alerte ni chiffres, la vue par personne reste', async () => {
    const calls = await teams({ hidden_modules: PRESETS.structure })
    expect(calls.some((c) => c.startsWith('/load/'))).toBe(false)
    expect(shown?.errors).toEqual([])
    expect(shown?.container.textContent).not.toContain('au-delà de 100 %')
    expect(shown?.container.textContent).toContain('Par personne')
  })

  it('taille Équipe : « Ma charge » en un seul chiffre, absente sans tâche', async () => {
    expect(PRESETS.equipe).toContain('teams')
    stubBrowser(false)
    stubApi({ '/load/me': { ...over, weeks: [week(4), week(5)], peak_pct: 100, over_weeks: 0 } })
    shown = await renderScreen(<MyLoadStrip compact />, '#/')
    expect(shown.errors).toEqual([])
    expect(shown.container.textContent).toContain('Ma charge100 %de ma capacité en pointe')
    shown.unmount()
    stubApi({ '/load/me': { ...over, weeks: [week(0), week(0)] } })
    shown = await renderScreen(<MyLoadStrip compact />, '#/')
    expect(shown.container.textContent).not.toContain('Ma charge')
  })
})
