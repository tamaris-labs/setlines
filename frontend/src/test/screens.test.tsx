// @vitest-environment jsdom
// Tests de rendu légers (0.3.1) : chaque écran clé s'affiche sans erreur avec des données factices,
// à l'ordinateur et au téléphone. Ni serveur ni navigateur : l'API est un fetch factice.
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { act } from 'react'

import { fakeMe, renderScreen, stubApi, stubBrowser, type Rendered } from './renderScreen'
import { budget, dashboard, lineupOptions, peak, plan, project, PROJECT_ID, requestRow, summary, week } from './fixtures'
import { DashboardPage } from '../domains/portfolio/DashboardPage'
import { PortfolioPage } from '../domains/portfolio/PortfolioPage'
import { CodeMark } from '../components/ui/CodeMark'
import { LineupPage } from '../domains/requests/LineupPage'
import { PlanningPage } from '../domains/planning/PlanningPage'
import { PeakPage } from '../domains/arbitrage/PeakPage'
import { ProjectPage } from '../domains/projects/ProjectPage'
import { BudgetPanel } from '../domains/projects/BudgetPanel'
import { ScreenHeader } from '../components/ui/ScreenHeader'
import { MobileWeek } from '../domains/portfolio/MobileWeek'
import { CommitteesPage } from '../domains/governance/CommitteesPage'
import { MySessionsPage } from '../domains/organisation/SecurityPanel'
import { ProjectNav } from '../components/SideNav'
import { SetupPage } from '../domains/organisation/SetupPage'
import { RequestForm } from '../domains/requests/RequestForm'
import { ToComplete } from '../components/ToComplete'

let shown: Rendered | null = null

const data = {
  '/dashboard': dashboard,
  '/portfolio/week': week,
  '/projects': [project],
  [`/projects/${PROJECT_ID}`]: project,
  // Notation du projet (0.5.2) : une notation lue, « Noter » ouvert
  [`/projects/${PROJECT_ID}/scores`]: {
    criteria: [{ id: 'c1', name: 'Valeur pour les usagers', description: null, weight: 3 }],
    notations: [{ scored_on: '2026-11-02', author: 'Sophie Garnier', score: 80, items: [{ criterion_id: 'c1', name: 'Valeur pour les usagers', weight: 3, value: 4 }] }],
    score: 80,
    scored_on: '2026-11-02',
    previous: null,
    previous_on: null,
    can_rate: true,
  },
  '/peak': peak,
  '/requests': [requestRow],
  '/requests/options': lineupOptions,
  '/projects/new/options': { portfolios: [], parents: [], types: [], templates: [] },
  '/portfolio/summary': summary,
  [`/projects/${PROJECT_ID}/budget`]: budget,
  [`/projects/${PROJECT_ID}/plan`]: plan,
  '/onboarding': null,
  // Passkeys (0.7.0) : la carte de « Mes sessions »
  '/me/passkeys': { items: [], available: true, fresh: true, maximum: 10 },
  '/me/time': null,
  [`/context/project/${PROJECT_ID}`]: null,
  [`/projects/${PROJECT_ID}/projection`]: null,
  [`/projects/${PROJECT_ID}/benefits`]: null,
  [`/projects/${PROJECT_ID}/team-demand`]: null,
  [`/projects/${PROJECT_ID}/dependencies`]: null,
}

beforeEach(() => {
  vi.spyOn(console, 'error').mockImplementation(() => undefined)
  vi.spyOn(console, 'warn').mockImplementation(() => undefined)
})

afterEach(() => {
  shown?.unmount()
  shown = null
  vi.restoreAllMocks()
})

const screens: [string, () => React.ReactNode, string][] = [
  ['le tableau de bord', () => <DashboardPage />, '#/tableau-de-bord'],
  ['le portefeuille', () => <PortfolioPage />, '#/'],
  ['la fiche projet', () => <ProjectPage id={PROJECT_ID} />, `#/projets/${PROJECT_ID}`],
  ['le budget du projet', () => <BudgetPanel projectId={PROJECT_ID} projectName={project.name} />, `#/projets/${PROJECT_ID}`],
  ['le planning', () => <PlanningPage />, '#/planning'],
  ['les demandes', () => <LineupPage />, '#/demandes'],
  ['l’arbitrage', () => <PeakPage />, '#/peak'],
  ['les comités', () => <CommitteesPage />, '#/comites'],
  ['mes sessions', () => <MySessionsPage />, '#/mes-sessions'],
]

describe('en-tête commun', () => {
  it('porte le titre, la phrase de tête et un seul bouton plein', async () => {
    stubBrowser(false)
    stubApi(data)
    shown = await renderScreen(
      <ScreenHeader title="Écran d’essai" lead="Une phrase d’état." primary={{ label: 'Valider…', onSelect: () => undefined }} secondary={[{ label: 'Réinitialiser', onSelect: () => undefined }]} />,
    )
    expect(shown.errors).toEqual([])
    expect(shown.container.querySelector('h1')?.textContent).toContain('Écran d’essai')
    expect(shown.container.querySelector('.sl-lead')?.textContent).toBe('Une phrase d’état.')
    expect([...shown.container.querySelectorAll('button')].filter((b) => b.textContent === 'Valider…')).toHaveLength(1)
  })

  it('au téléphone, le titre reste pour les lecteurs d’écran et la phrase demeure', async () => {
    stubBrowser(true)
    stubApi(data)
    shown = await renderScreen(<ScreenHeader title="Écran d’essai" lead="Une phrase d’état." />)
    expect(shown.container.querySelector('h1')?.className).toContain('max-lg:sr-only')
    expect(shown.container.querySelector('.sl-lead')).not.toBeNull()
  })
})

describe('Filtre de météo sur un programme (0.9.5)', () => {
  // Retour du 08/12 : « Grosse mer » dépliait le programme sur tous ses sous-projets, calmes compris
  const child = (id: string, name: string, weather: 'calm' | 'swell' | 'rough') => ({ ...project, id, name, code: null, weather, parent_id: 'prog', children: [] })
  const programme = {
    ...project,
    id: 'prog',
    name: 'Programme numérique',
    kind: 'program',
    children: [child('c1', 'Sous-projet orageux', 'rough'), child('c2', 'Sous-projet tranquille', 'calm'), child('c3', 'Sous-projet paisible', 'calm')],
  }

  it.each([false, true])('ne déplie que les sous-projets en cause, le reste sur demande (téléphone : %s)', async (mobile) => {
    stubBrowser(mobile)
    stubApi({ ...data, '/projects': [programme] })
    shown = await renderScreen(<PortfolioPage />, '#/?meteo=rough')
    const text = () => shown!.container.textContent ?? ''
    expect(text()).toContain('Programme numérique')
    expect(text()).toContain('Sous-projet orageux')
    expect(text()).not.toContain('Sous-projet tranquille')
    const more = [...shown.container.querySelectorAll('button')].find((b) => b.textContent === 'Voir la suite : 2 autres')
    expect(more).toBeDefined()
    // Le nom du lien dit de quel programme il parle (RGAA 6.1)
    expect(more!.getAttribute('aria-label')).toBe('Voir les 2 autres sous-projets de Programme numérique, hors filtre')
    await act(async () => more!.click())
    expect(text()).toContain('Sous-projet tranquille')
    expect(text()).toContain('Sous-projet paisible')
    // Le lien disparu, le focus passe au premier sous-projet révélé
    expect(document.activeElement?.closest('[data-row]')?.getAttribute('data-row')).toBe('c2')
  })
})

describe('Portefeuille au téléphone (0.8.4)', () => {
  it('les trois vues tiennent sur une ligne : « Feuille de route » sans l’année, écart resserré (0.9.3)', async () => {
    stubBrowser(true)
    stubApi(data)
    shown = await renderScreen(<PortfolioPage />, '#/')
    const views = shown.container.querySelector<HTMLElement>('[role="group"][aria-label="Vue du portefeuille"]')!
    expect(views.className).toContain('sl-one-line')
    const labels = [...views.querySelectorAll('button')].map((b) => b.textContent)
    expect(labels).toContain('Feuille de route')
    expect(labels).toContain('Priorisation')
  })

  it('le nom d’un projet passe sur deux lignes au plus : le code devant ne le coupe pas', async () => {
    stubBrowser(true)
    stubApi(data)
    shown = await renderScreen(<PortfolioPage />, '#/')
    const name = shown.container.querySelector(`span[title="${project.name}"]`)
    expect(name?.className).toContain('max-lg:line-clamp-2')
    expect(name?.className).toContain('max-lg:whitespace-normal')
  })

  it('le code et le nom se lisent séparés : « P-22 Cuisine centrale », pas « P-22Cuisine… »', async () => {
    stubBrowser(false)
    stubApi(data)
    shown = await renderScreen(<a href="#/"><CodeMark code="P-22" /><span>Cuisine centrale</span></a>)
    expect(shown.container.querySelector('a')?.textContent).toBe('P-22 Cuisine centrale')
  })
})

describe('Ma semaine au téléphone', () => {
  it('montre trois cartes : ce qui a changé, à décider, à faire', async () => {
    stubBrowser(true)
    stubApi(data)
    shown = await renderScreen(<MobileWeek week={week as never} arbitrations={[]} todo={[]} onDecide={() => undefined} />)
    expect(shown.errors).toEqual([])
    expect([...shown.container.querySelectorAll('h2')].map((h) => h.textContent)).toEqual(['Ce qui a changé', 'À décider', 'À faire'])
  })

  it('chaque ligne des trois cartes s’ouvre d’un toucher (retour du 25/11)', async () => {
    stubBrowser(true)
    stubApi(data)
    const arbitration = { id: 'a1', project_id: PROJECT_ID, project: 'Portail', question: 'Tri avec les directions', late: false }
    const todo = [
      { kind: 'task', id: 't1', title: 'Choix de la solution', project_id: PROJECT_ID, project: 'Portail', late: true, link: `#/projets/${PROJECT_ID}/planning?tache=t1` },
      { kind: 'action', id: 'x1', title: 'Export mensuel', project_id: PROJECT_ID, project: 'Portail', late: false, link: `#/projets/${PROJECT_ID}?onglet=instances` },
    ]
    shown = await renderScreen(<MobileWeek week={week as never} arbitrations={[arbitration as never]} todo={todo as never} onDecide={() => undefined} />)
    const rows = [...shown.container.querySelectorAll('li')]
    expect(rows.length).toBeGreaterThanOrEqual(3)
    const dead = rows.filter((li) => !li.querySelector('a[href]')).map((li) => li.textContent)
    expect(dead).toEqual([])
    const hrefs = rows.map((li) => li.querySelector('a')?.getAttribute('href'))
    expect(hrefs).toContain(`#/projets/${PROJECT_ID}/planning?tache=t1`)
    expect(hrefs).toContain(`#/projets/${PROJECT_ID}?onglet=arbitrages&arbitrage=a1`)
  })
})

for (const mobile of [false, true]) {
  describe(mobile ? 'écrans clés au téléphone' : 'écrans clés à l’ordinateur', () => {
    it.each(screens)('%s s’affiche sans erreur', async (_name, screen, hash) => {
      stubBrowser(mobile)
      stubApi(data)
      shown = await renderScreen(screen(), hash)
      expect(shown.errors.map((e) => String(e.stack).split('\n').slice(0, 4).join(' | '))).toEqual([])
      expect(shown.container.textContent?.length).toBeGreaterThan(0)
    })
  })
}

describe('action principale au téléphone (0.3.2, PR 4)', () => {
  const fabs = () => [...document.body.querySelectorAll<HTMLElement>('[data-fab]')]

  it('une seule, flottante, en bas : « + » rond pour une création, nommé en entier', async () => {
    stubBrowser(true)
    stubApi(data)
    shown = await renderScreen(<LineupPage />, '#/demandes')
    expect(fabs()).toHaveLength(1)
    expect(fabs()[0].getAttribute('aria-label')).toBe('Déposer une demande')
    expect(fabs()[0].textContent).toBe('')
  })

  it('sinon un bouton allongé, un verbe court ; la barre « Valider » d’Arbitrage a disparu', async () => {
    stubBrowser(true)
    stubApi(data)
    shown = await renderScreen(<PeakPage />, '#/peak')
    expect(fabs()).toHaveLength(1)
    expect(fabs()[0].textContent).toBe('Valider')
    expect(fabs()[0].getAttribute('aria-label')).toMatch(/^Valider/)
    expect([...document.body.querySelectorAll('button')].filter((b) => b.textContent?.startsWith('Valider'))).toHaveLength(1)
  })

  it('se cache quand le clavier est ouvert', async () => {
    stubBrowser(true)
    stubApi(data)
    shown = await renderScreen(<LineupPage />, '#/demandes')
    const input = document.createElement('input')
    document.body.appendChild(input)
    await act(async () => input.focus())
    expect(fabs()[0].className).toContain('hidden')
    input.remove()
  })

  it('à l’ordinateur, rien ne flotte : l’action reste dans l’en-tête', async () => {
    stubBrowser(false)
    stubApi(data)
    shown = await renderScreen(<LineupPage />, '#/demandes')
    expect(fabs()).toHaveLength(0)
    expect([...shown.container.querySelectorAll('button')].some((b) => b.textContent === 'Déposer une demande')).toBe(true)
  })
})

describe('sections au téléphone (0.3.2, PR 4)', () => {
  it('la feuille « Aller à » propose les vues de Budget et de Gouvernance, la vue ouverte marquée', async () => {
    stubBrowser(true)
    stubApi(data)
    const withBudget = { ...project, access: { ...project.access, can_see_amounts: true } }
    shown = await renderScreen(<ProjectNav project={withBudget as never} route={{ page: 'project', id: PROJECT_ID } as never} sheet />, `#/projets/${PROJECT_ID}?onglet=budget&vue=commandes`)
    expect(shown.errors).toEqual([])
    const links = [...shown.container.querySelectorAll('a')]
    const current = links.filter((a) => a.getAttribute('aria-current') === 'page').map((a) => a.textContent)
    expect(current).toEqual(['Commandes'])
    expect(links.find((a) => a.textContent === 'Instances')?.getAttribute('href')).toBe(`#/projets/${PROJECT_ID}?onglet=gouvernance&vue=instances`)
  })

  it('la gouvernance n’affiche qu’une vue, choisie par l’adresse ; boutons de vue à l’ordinateur', async () => {
    stubBrowser(false)
    stubApi(data)
    shown = await renderScreen(<ProjectPage id={PROJECT_ID} />, `#/projets/${PROJECT_ID}?onglet=gouvernance&vue=equipe`)
    expect(shown.errors).toEqual([])
    const group = shown.container.querySelector('[aria-label="Vue de la gouvernance"]')
    expect(group?.querySelector('[aria-pressed="true"]')?.textContent).toBe('Équipe')
    expect(shown.container.textContent).toContain('Activité récente')
    expect(shown.container.textContent).not.toContain('Météo dans le temps')
  })

  it('Réglages : la section dans un sélecteur, les groupes dans la feuille', async () => {
    stubBrowser(true)
    // Cartes Webhooks et Envois mensuels (Pro) : des listes vides, de la forme que rend le serveur
    stubApi({ ...data, '/admin/webhooks': { events: [], webhooks: [] }, '/scheduled-reports': { reports: [], people: [], org_units: [] } })
    // Les panneaux de chaque section demandent leurs données ; le sélecteur ne dépend que de l'adresse
    shown = await renderScreen(<SetupPage />, '#/parametrage?onglet=canaux')
    // Les panneaux chargés à la demande (cartes Pro) suspendent l'écran le temps de leur import
    const select = await vi.waitFor(
      async () => {
        await act(async () => {})
        const found = shown!.container.querySelector('[data-section-select]')
        if (!found) throw new Error(`sélecteur pas encore affiché ; erreurs : ${shown!.errors.map((e) => e.message).join(' | ') || 'aucune'}`)
        return found
      },
      { timeout: 15000, interval: 50 },
    )
    expect(select.getAttribute('aria-label')).toBe('Section : Outils › Discussions, canaux et courriel. Changer de section')
  }, 20000)  // la couverture de la CI ralentit l'import des cartes chargées à la demande

  it('Réglages : le stockage des fichiers a son onglet, hors des discussions (1.0.7)', async () => {
    stubBrowser(true)
    stubApi({ ...data })
    shown = await renderScreen(<SetupPage />, '#/parametrage?onglet=stockage')
    const select = await vi.waitFor(
      async () => {
        await act(async () => {})
        const found = shown!.container.querySelector('[data-section-select]')
        if (!found) throw new Error('sélecteur pas encore affiché')
        return found
      },
      { timeout: 15000, interval: 50 },
    )
    expect(select.getAttribute('aria-label')).toBe('Section : Outils › Stockage. Changer de section')
  }, 20000)
})

describe('adresse forcée hors des droits (vérification 0.3.2)', () => {
  it('sans droit sur le budget, le sélecteur dit la section montrée, pas celle demandée', async () => {
    const { projectLocation } = await import('../components/SideNav')
    window.location.hash = `#/projets/${PROJECT_ID}?onglet=budget&vue=commandes`
    const noAmounts = { ...project, access: { ...project.access, can_see_amounts: false } }
    const where = projectLocation(noAmounts as never, { page: 'project', id: PROJECT_ID } as never, new Set())
    expect(where.active).toBe('synthese')
    expect(where.viewName).toBeUndefined()
  })
})

describe('Planning d’un programme (0.4.3) : même entrée au téléphone et à l’ordinateur', () => {
  const program = { ...project, children: [{ ...project, id: 'enfant', children: [] }] }
  for (const mobile of [true, false]) {
    it(mobile ? 'au téléphone, dans le menu du projet' : 'à l’ordinateur, dans les onglets', async () => {
      stubBrowser(mobile)
      stubApi(data)
      shown = await renderScreen(<ProjectNav project={program as never} route={{ page: 'project', id: PROJECT_ID } as never} sheet={mobile} />, `#/projets/${PROJECT_ID}`)
      expect(shown.errors).toEqual([])
      const planning = [...shown.container.querySelectorAll('a')].find((a) => a.textContent?.trim() === 'Planning')
      expect(planning?.getAttribute('href')).toBe(`#/planning?programme=${PROJECT_ID}`)
    })
  }
})

describe('règle des panneaux (0.6.5) : la demande en panneau latéral', () => {
  it('l’essentiel en tête, « Détailler » ouvert, listes vides cachées, pied collé', async () => {
    stubBrowser(false)
    stubApi(data)
    const options = { ...lineupOptions, org_units: [{ id: 'u1', name: 'Services techniques' }], my_org_unit_id: 'u1' }
    shown = await renderScreen(<RequestForm open onOpenChange={() => undefined} options={options} />, '#/demandes')
    const panel = document.body.querySelector('[role="dialog"]') as HTMLElement
    expect(panel).not.toBeNull()
    expect(panel.getAttribute('data-form-shell')).toBe('side')
    const labels = [...panel.querySelectorAll('label')].map((l) => l.textContent ?? '')
    // En tête : titre, besoin, bénéfices, urgence, échéance, Direction préremplie
    expect(labels.slice(0, 6).map((l) => l.replace(/\s*\*.*$/, ''))).toEqual(['Titre', 'Le besoin', 'Bénéfices attendus', 'Urgence', 'Échéance souhaitée', 'Direction qui porte le besoin'])
    expect((panel.querySelector('select[id] option[value="u1"]') as HTMLOptionElement | null)?.selected).toBe(true)
    // Astérisque dit « obligatoire » ; le contrôle porte aria-required
    expect(labels[0]).toContain('(obligatoire)')
    expect(panel.querySelector('input[aria-required="true"]')).not.toBeNull()
    // « Détailler » ouvert, relié à son contenu ; type et thème cachés faute de valeurs
    const details = panel.querySelector('details') as HTMLDetailsElement
    expect(details.open).toBe(true)
    const summary = details.querySelector('summary') as HTMLElement
    expect(summary.textContent).toBe('Détailler')
    expect(document.getElementById(summary.getAttribute('aria-controls') ?? '')).not.toBeNull()
    expect(labels).not.toContain('Type de projet')
    expect(labels).not.toContain('Thème')
    expect(labels).not.toContain('Portefeuille visé')
    // Pied hors du corps qui défile
    const footer = panel.querySelector('.sl-dialog-footer') as HTMLElement
    expect(footer).not.toBeNull()
    expect(footer.closest('.overflow-y-auto')).toBeNull()
    expect(footer.textContent).toContain('Déposer la demande')
  })

  it('la pastille « à compléter » nomme les champs manquants, neutre sauf blocage', async () => {
    stubBrowser(false)
    stubApi(data)
    shown = await renderScreen(<><ToComplete missing={['Direction', 'Échéance']} /><ToComplete missing={[]} /><ToComplete missing={['Échéance']} blocked /></>, '#/demandes')
    const badges = [...shown.container.querySelectorAll('.sl-badge')]
    expect(badges).toHaveLength(2)
    expect(badges[0].textContent).toContain('manque Direction, Échéance')
    expect(badges[0].querySelector('[title]')?.getAttribute('title')).toBe('Manque : Direction, Échéance')
    expect(badges[0].className).not.toContain('danger')
    expect(badges[1].className).toContain('bg-danger-soft')
  })
})

describe('Conformité sur la fiche (0.7.4) : sous les bénéfices et les sous-projets d’un programme', () => {
  const compliance = {
    enabled: true,
    can_check: false,
    health: 'missing',
    missing_required: 1,
    documents: [],
    checklists: [{ template_id: 't1', name: 'NIS 2', gate: 'launch', mode: 'block', done: 0, total: 1, missing_required: 1, summary: '0/1', points: [] }],
  }
  const child = { ...project, id: 'enfant', name: 'Portail usagers', children: [], masked: false, progress: 40, budget_planned: 1000 }
  const program = { ...project, children: [child] }
  const anchor = () => shown!.container.querySelector('#conformite')

  it.each([false, true])('programme (téléphone : %s) : le bloc vient après les sous-projets', async (mobile) => {
    stubBrowser(mobile)
    stubApi({ ...data, [`/projects/${PROJECT_ID}`]: program, [`/projects/${PROJECT_ID}/compliance`]: compliance })
    shown = await renderScreen(<ProjectPage id={PROJECT_ID} />, `#/projets/${PROJECT_ID}`)
    await vi.waitFor(() => expect(anchor()).not.toBeNull())
    const children = [...shown.container.querySelectorAll('a')].find((a) => a.textContent?.includes('Portail usagers'))
    expect(children).toBeDefined()
    expect(children!.compareDocumentPosition(anchor()!) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
    // Un manque sans blocage reste neutre
    expect(anchor()!.innerHTML).not.toContain('danger')
  })

  it('un invité ne demande pas la conformité (le serveur la lui refuse : « introuvable »)', async () => {
    stubBrowser(false)
    const calls = stubApi({ ...data, '/auth/me': { ...fakeMe, is_member: false, account_type: 'guest' }, [`/projects/${PROJECT_ID}/compliance`]: compliance })
    shown = await renderScreen(<ProjectPage id={PROJECT_ID} />, `#/projets/${PROJECT_ID}`)
    await act(async () => {})
    expect(calls.some((u) => u.includes('/compliance'))).toBe(false)
    expect(anchor()).toBeNull()
  })

  it("projet simple : le bloc vient après « Fiche complète », comme pour un programme (A3)", async () => {
    stubBrowser(false)
    stubApi({ ...data, [`/projects/${PROJECT_ID}/compliance`]: compliance })
    shown = await renderScreen(<ProjectPage id={PROJECT_ID} />, `#/projets/${PROJECT_ID}`)
    await vi.waitFor(() => expect(anchor()).not.toBeNull())
    const sheet = shown.container.querySelector('[aria-label="Fiche complète"]')
    expect(sheet).not.toBeNull()
    expect(sheet!.compareDocumentPosition(anchor()!) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
    expect(shown.container.querySelectorAll('#conformite')).toHaveLength(1)
  })
})

// A3 (0.8.5, liste champ par champ validée le 06/12) : une information à un seul endroit
describe('Fiche projet sans redite (A3)', () => {
  const q = (sel: string) => shown!.container.querySelector<HTMLElement>(sel)
  const button = (text: string) => [...shown!.container.querySelectorAll('button')].find((b) => b.textContent === text)
  const essentials = () => q('[data-essentials]')!
  const count = (text: string) => shown!.container.textContent!.split(text).length - 1
  // « Fiche complète » au téléphone : son contenu n'est monté qu'à l'ouverture (1.0.3)
  const openSheet = async () => {
    const fold = q('details.sl-detail') as HTMLDetailsElement
    await act(async () => {
      fold.open = true
      fold.dispatchEvent(new Event('toggle'))
    })
  }
  // Le relevé garde son état dans le navigateur : chaque cas part replié
  beforeEach(() => window.localStorage.removeItem('sl-project-figures-open'))

  it('au téléphone : description, responsable, statut et méthode en haut, et pas dans « Détails »', async () => {
    stubBrowser(true)
    stubApi(data)
    shown = await renderScreen(<ProjectPage id={PROJECT_ID} />, `#/projets/${PROJECT_ID}`)
    await vi.waitFor(() => expect(q('[data-mobile-synthesis] [data-essentials]')).not.toBeNull())
    for (const label of ['Responsable', 'Statut', 'Méthode']) expect(essentials().textContent).toContain(label)
    expect(essentials().textContent).toContain('Un portail unique')
    await openSheet()
    const sheet = q('[aria-label="Fiche du projet"]')!
    for (const label of ['Responsable', 'Statut', 'Méthode', 'Un portail unique']) expect(sheet.textContent).not.toContain(label)
    expect(count('Un portail unique')).toBe(1)
  })

  it('au téléphone, le relevé replié s’ouvre pour modifier', async () => {
    stubBrowser(true)
    stubApi(data)
    shown = await renderScreen(<ProjectPage id={PROJECT_ID} />, `#/projets/${PROJECT_ID}`)
    await vi.waitFor(() => expect(q('[data-mobile-synthesis]')).not.toBeNull())
    expect(q('[aria-label="Synthèse"]')).toBeNull()
    await openSheet()
    await act(async () => button('Modifier l’avancement, le budget et les dates')!.click())
    expect(q('[aria-label="Synthèse"]')).not.toBeNull()
  })

  it('en lecture seule, le relevé s’ouvre aussi pour être lu (relecture de la 0.8.2)', async () => {
    stubBrowser(true)
    const reader = { ...project, access: { ...project.access, can_edit: false } }
    stubApi({ ...data, [`/projects/${PROJECT_ID}`]: reader, '/projects': [reader] })
    shown = await renderScreen(<ProjectPage id={PROJECT_ID} />, `#/projets/${PROJECT_ID}`)
    await vi.waitFor(() => expect(q('[data-mobile-synthesis]')).not.toBeNull())
    await openSheet()
    await act(async () => button('Voir l’avancement, le budget et les dates')!.click())
    expect(q('[aria-label="Synthèse"]')).not.toBeNull()
  })

  it('en préparation, le relevé s’ouvre d’office à qui monte le projet ; le bandeau dit le statut', async () => {
    stubBrowser(false)
    const draft = { ...project, status: 'draft' }
    stubApi({ ...data, [`/projects/${PROJECT_ID}`]: draft, '/projects': [draft] })
    shown = await renderScreen(<ProjectPage id={PROJECT_ID} />, `#/projets/${PROJECT_ID}`)
    await vi.waitFor(() => expect(q('[aria-label="Synthèse"]')).not.toBeNull())
    expect(essentials().textContent).not.toContain('Statut')
    // À l'ordinateur, la méthode est dans l'en-tête de la page : les repères ne la redisent pas
    expect(essentials().textContent).not.toContain('Méthode')
  })

  it('un lecteur ne voit pas de description vide', async () => {
    stubBrowser(false)
    const reader = { ...project, objective: null, access: { ...project.access, can_edit: false } }
    stubApi({ ...data, [`/projects/${PROJECT_ID}`]: reader, '/projects': [reader] })
    shown = await renderScreen(<ProjectPage id={PROJECT_ID} />, `#/projets/${PROJECT_ID}`)
    await vi.waitFor(() => expect(q('[data-essentials]')).not.toBeNull())
    expect(shown.container.textContent).not.toContain('Description et objectif')
  })

  it('à l’ordinateur : les repères avant le reste, la fiche ne les redit pas, le relevé se replie', async () => {
    stubBrowser(false)
    stubApi(data)
    shown = await renderScreen(<ProjectPage id={PROJECT_ID} />, `#/projets/${PROJECT_ID}`)
    await vi.waitFor(() => expect(q('[data-essentials]')).not.toBeNull())
    expect(essentials().textContent).toContain('Camille Test')
    // « Fiche complète » : ses repères ne disent plus le responsable
    const fold = q('[aria-label="Fiche complète"]')!
    expect(essentials().compareDocumentPosition(fold) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
    expect(fold.textContent).not.toContain('responsable')
    await act(async () => q('[aria-label="Fiche complète"] button[aria-expanded]')!.click())
    await vi.waitFor(() => expect(q('[aria-label="Fiche du projet"]')).not.toBeNull())
    const sheet = q('[aria-label="Fiche du projet"]')!
    for (const label of ['Responsable', 'Statut', 'Méthode', 'Un portail unique']) expect(sheet.textContent).not.toContain(label)
    // Relevé replié, ouvert par son bouton, refermé par « Réduire » : le focus revient au bouton
    expect(q('[aria-label="Synthèse"]')).toBeNull()
    await act(async () => button('Modifier l’avancement, le budget et les dates')!.click())
    const region = q('[aria-label="Synthèse"]')!
    expect(document.activeElement).toBe(region)
    expect(region.textContent).not.toContain('Prochain jalon')
    await act(async () => q('[aria-label="Réduire le relevé"]')!.click())
    expect(q('[aria-label="Synthèse"]')).toBeNull()
    expect(document.activeElement).toBe(button('Modifier l’avancement, le budget et les dates'))
  })
})

// Retour du propriétaire du 07/12 (« A », 0.9.3) : une seule « synthèse » sur la fiche. Le pli se nomme
// « Fiche complète » partout ; le bouton du relevé dit ce qu'il ouvre, et disparaît au téléphone pour un
// programme, dont la météo consolidée est déjà en haut ; ses sous-projets remontent près des bénéfices.
describe('Fiche projet et programme sans seconde synthèse (0.9.3)', () => {
  const q = (sel: string) => shown!.container.querySelector<HTMLElement>(sel)
  const buttons = () => [...shown!.container.querySelectorAll('button')].map((b) => b.textContent ?? '')
  const child = { ...project, id: 'enfant', name: 'Portail usagers', children: [], masked: false, progress: 40, budget_planned: 1000 }
  const program = { ...project, children: [child] }
  beforeEach(() => window.localStorage.removeItem('sl-project-figures-open'))

  it('au téléphone, le pli se nomme « Fiche complète » et aucun bouton ne parle de synthèse', async () => {
    stubBrowser(true)
    stubApi(data)
    shown = await renderScreen(<ProjectPage id={PROJECT_ID} />, `#/projets/${PROJECT_ID}`)
    await vi.waitFor(() => expect(q('[data-mobile-synthesis]')).not.toBeNull())
    const summaries = [...shown.container.querySelectorAll('summary')].map((x) => x.textContent)
    expect(summaries).toContain('Fiche complète')
    expect(shown.container.textContent).not.toContain('Détails : fiche')
    expect(buttons().filter((b) => /synthèse/i.test(b))).toEqual([])
  })

  it('à l’ordinateur, le pli se nomme aussi « Fiche complète »', async () => {
    stubBrowser(false)
    stubApi(data)
    shown = await renderScreen(<ProjectPage id={PROJECT_ID} />, `#/projets/${PROJECT_ID}`)
    await vi.waitFor(() => expect(q('[aria-label="Fiche complète"]')).not.toBeNull())
    expect(q('[aria-label="Toute la fiche"]')).toBeNull()
    expect(buttons().filter((b) => /synthèse/i.test(b))).toEqual([])
  })

  it('au téléphone, un programme n’a plus le bouton du relevé, et ses sous-projets sont hors du pli', async () => {
    stubBrowser(true)
    stubApi({ ...data, [`/projects/${PROJECT_ID}`]: program, '/projects': [program] })
    shown = await renderScreen(<ProjectPage id={PROJECT_ID} />, `#/projets/${PROJECT_ID}`)
    await vi.waitFor(() => expect(q('[data-mobile-synthesis]')).not.toBeNull())
    expect(buttons().filter((b) => /avancement, le budget/.test(b))).toEqual([])
    const sub = [...shown.container.querySelectorAll('a')].find((a) => a.textContent?.includes('Portail usagers'))
    expect(sub).toBeDefined()
    expect(sub!.closest('details')).toBeNull()
    const fold = [...shown.container.querySelectorAll('summary')].find((x) => x.textContent === 'Fiche complète')!
    expect(sub!.compareDocumentPosition(fold) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
  })

  it('au téléphone, le gestionnaire d’un programme donne sa météo déclarée depuis le haut de la fiche', async () => {
    stubBrowser(true)
    stubApi({ ...data, [`/projects/${PROJECT_ID}`]: program, '/projects': [program] })
    shown = await renderScreen(<ProjectPage id={PROJECT_ID} />, `#/projets/${PROJECT_ID}`)
    await vi.waitFor(() => expect(q('[data-mobile-synthesis]')).not.toBeNull())
    const edit = [...q('[data-mobile-synthesis]')!.querySelectorAll('button')].find((b) => b.textContent === 'Donner la météo')
    expect(edit).toBeDefined()
    await act(async () => edit!.click())
    expect(document.body.querySelector('[role="radiogroup"]')).not.toBeNull()
    // La feuille dit que c'est la météo déclarée, et non la consolidée (0.9.5)
    expect(document.body.textContent).toContain('La météo déclarée par le responsable du programme')
    // Pas de seconde synthèse : le relevé reste fermé ; « Rien à signaler » vaut pour un projet
    expect(q('[aria-label="Synthèse"]')).toBeNull()
    expect(buttons()).not.toContain('Rien à signaler')
  })

  it('au téléphone, un lecteur du programme ne donne pas la météo', async () => {
    stubBrowser(true)
    const reader = { ...program, access: { ...program.access, can_edit: false } }
    stubApi({ ...data, [`/projects/${PROJECT_ID}`]: reader, '/projects': [reader] })
    shown = await renderScreen(<ProjectPage id={PROJECT_ID} />, `#/projets/${PROJECT_ID}`)
    await vi.waitFor(() => expect(q('[data-mobile-synthesis]')).not.toBeNull())
    expect(buttons()).not.toContain('Donner la météo')
  })

  it('à l’ordinateur, un programme garde le relevé à lire, sous un libellé sans « synthèse »', async () => {
    stubBrowser(false)
    stubApi({ ...data, [`/projects/${PROJECT_ID}`]: program, '/projects': [program] })
    shown = await renderScreen(<ProjectPage id={PROJECT_ID} />, `#/projets/${PROJECT_ID}`)
    await vi.waitFor(() => expect(q('[aria-label="Fiche complète"]')).not.toBeNull())
    expect(buttons()).toContain('Voir l’avancement, le budget et les dates')
  })
})

describe('règle des actions par défaut (0.8.3) : un seul bouton plein, ce qui attend d’abord', () => {
  const pleins = () => [...(shown?.container.querySelectorAll<HTMLElement>('button, a') ?? [])].filter((e) => e.className.includes('bg-accent text-accent-ink'))
  const fabs = () => [...document.body.querySelectorAll<HTMLElement>('[data-fab]')]
  const arbitrage = (id: string, projectId: string, due: string) => ({
    id, project_id: projectId, project: 'Projet', requester: 'Lucas Perret', recipient: 'Camille Test', recipient_id: 'u1',
    question: `Question ${id}`, options: [], recommended: null, rationale: null, due_date: due, late: false, status: 'pending',
    chosen: null, answer: null, answered_at: null, decision_id: null, meeting_id: null, created_at: '2026-11-20T09:00:00Z', can_answer: true,
  })

  for (const mobile of [false, true])
    it.each(screens)(`${mobile ? 'au téléphone' : 'à l’ordinateur'}, %s : au plus un bouton plein`, async (_name, screen, hash) => {
      stubBrowser(mobile)
      stubApi(data)
      shown = await renderScreen(screen(), hash)
      if (mobile) expect(fabs().length).toBeLessThanOrEqual(1)
      else expect(pleins().map((e) => e.textContent).length).toBeLessThanOrEqual(1)
    })

  it('tableau de bord : « Décider · n » passe devant, nommé en entier', async () => {
    stubBrowser(false)
    stubApi({ ...data, '/me/arbitrations': [arbitrage('a1', PROJECT_ID, '2026-11-28'), arbitrage('a2', 'autre', '2026-12-10')] })
    shown = await renderScreen(<DashboardPage />, '#/tableau-de-bord')
    expect(pleins().map((e) => e.textContent)).toEqual(['Décider · 2'])
    expect(pleins()[0].getAttribute('aria-label')).toBe('Décider, 2 arbitrages vous attendent')
  })

  it('tableau de bord au téléphone : le bouton flottant porte la décision', async () => {
    stubBrowser(true)
    stubApi({ ...data, '/me/arbitrations': [arbitrage('a1', PROJECT_ID, '2026-11-28')] })
    shown = await renderScreen(<DashboardPage />, '#/tableau-de-bord')
    expect(fabs()).toHaveLength(1)
    expect(fabs()[0].textContent).toBe('Décider · 1')
    expect(fabs()[0].getAttribute('aria-label')).toBe('Décider, 1 arbitrage vous attend')
  })

  it('sans arbitrage à rendre, jamais « Décider · 0 »', async () => {
    stubBrowser(false)
    stubApi({ ...data, '/me/arbitrations': [] })
    shown = await renderScreen(<DashboardPage />, '#/tableau-de-bord')
    expect(shown.container.textContent).not.toContain('Décider · ')
  })

  it('fiche d’un projet : seuls ses arbitrages comptent, et un seul bouton reste plein', async () => {
    stubBrowser(false)
    stubApi({ ...data, '/me/arbitrations': [arbitrage('a1', PROJECT_ID, '2026-11-28'), arbitrage('a2', 'autre', '2026-12-10')] })
    shown = await renderScreen(<ProjectPage id={PROJECT_ID} />, `#/projets/${PROJECT_ID}`)
    expect(pleins().map((e) => e.textContent)).toEqual(['Décider · 1'])
  })

  it('projet en préparation : « Lancer le projet » reste le seul bouton plein, « Décider · 1 » passe en secondaire', async () => {
    stubBrowser(false)
    const draft = { ...project, status: 'draft', access: { ...project.access, can_edit: true } }
    stubApi({ ...data, [`/projects/${PROJECT_ID}`]: draft, '/projects': [draft], '/me/arbitrations': [arbitrage('a1', PROJECT_ID, '2026-11-28')] })
    shown = await renderScreen(<ProjectPage id={PROJECT_ID} />, `#/projets/${PROJECT_ID}`)
    expect(pleins().map((e) => e.textContent)).toEqual(['Lancer le projet'])
    expect(shown.container.textContent).toContain('Décider · 1')
  })

  it('fiche d’un autre projet : pas de « Décider »', async () => {
    stubBrowser(false)
    stubApi({ ...data, '/me/arbitrations': [arbitrage('a2', 'autre', '2026-12-10')] })
    shown = await renderScreen(<ProjectPage id={PROJECT_ID} />, `#/projets/${PROJECT_ID}`)
    expect(shown.container.textContent).not.toContain('Décider · ')
    expect(pleins().length).toBeLessThanOrEqual(1)
  })
})
