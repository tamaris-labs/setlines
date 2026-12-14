// Jeux factices des tests de rendu (0.3.1) : de quoi afficher un écran, pas de quoi le valider.
// Les clés sont des adresses exactes de l'API (sans « /api »).
export const PROJECT_ID = '11111111-1111-4111-8111-111111111111'

const access = { can_edit: true, can_see_budget: true, can_see_risks: true, role: 'manager' }

export const project = {
  id: PROJECT_ID,
  parent_id: null,
  portfolio: null,
  kind: 'project',
  method: 'predictive',
  status: 'active',
  rank: 1,
  name: 'Refonte du portail',
  objective: 'Un portail unique',
  manager: 'Camille Test',
  weather: 'swell',
  progress: 42,
  budget_planned: 120000,
  budget_committed: 60000,
  budget_spent: 30000,
  start_date: '2026-01-05',
  end_date: '2026-12-18',
  protected_milestone_at_risk: false,
  type_id: null,
  type_name: null,
  has_plan: true,
  visibility: 'org',
  masked: false,
  access,
  themes: [],
  children: [],
  breadcrumb: [],
  milestones: [{ id: 'm1', name: 'Mise en ligne', due_date: '2026-11-30', planned_date: '2026-11-30', kind: 'milestone', done: false, protected: true, late: false }],
  risks: [],
  weather_history: [],
  unread_exchange_ids: [],
  version: 1,
}

export const dashboard = {
  profile: 'pilot',
  my_projects: [
    { id: PROJECT_ID, name: project.name, weather: 'swell', progress: 42, role: 'manager', next_milestone: { name: 'Mise en ligne', date: '2026-11-30' }, late_tasks: 1, quiet_days: 3, can_declare: true, open_risks: 2 },
  ],
  deadlines: [{ date: '2026-11-30', kind: 'milestone', name: 'Mise en ligne', project_id: PROJECT_ID, project: project.name, protected: true }],
  watch: [{ id: PROJECT_ID, name: project.name, weather: 'swell', reasons: ['late_tasks'] }],
  teams: null,
  counts: { scope: 3, rough: 0, swell: 1, protected_risk: 0, portfolio: 3 },
  top_risks: [],
  arbitrations: null,
}

export const week = {
  scope: 'mine',
  kind: 'perimeter',
  names: ['Direction numérique'],
  organisation: 'Organisation test',
  since: '2026-11-23',
  projects: [{ id: PROJECT_ID, name: project.name, weather: 'swell', before: 'calm', change: 'worse' }],
  weather: { calm: 1, swell: 1, rough: 0 },
  worse: 1,
  better: 0,
  reasons: [],
  preparing: 0,
  closed: 0,
  masked: 0,
  hidden: 0,
  perimeter: 2,
  organisation_total: 3,
  decisions: [],
  decisions_pending: 0,
  decisions_late: 0,
  decisions_taken: 0,
}

export const peak = {
  months: Array.from({ length: 24 }, (_, i) => `${2026 + Math.floor((10 + i) / 12)}-${String(((10 + i) % 12) + 1).padStart(2, '0')}-01`),
  teams: [{ id: 't1', name: 'Équipe plateforme', capacity: 20, gross: 24, reserve_pct: 15, load: Array.from({ length: 24 }, () => 14) }],
  projects: [
    {
      id: PROJECT_ID, rank: 1, name: project.name, masked: false, kind: 'project', children: 0, status: 'active', suspended_until: null,
      planned_start: '2026-11-02', planned_end: '2027-03-31', start: '2026-11-02', end: '2027-03-31', baseline_start: '2026-11-02', baseline_end: '2027-03-31',
      delta_weeks: 0, state: 'planned', protected: false, no_load: false,
    },
  ],
  extras: [],
  conflicts: [],
  summary: { shifted: 0, delay_weeks: 0, gain_weeks: 0, conflicts: 0, unplannable: 0 },
  budget: null,
  baseline: null,
  can_validate: true,
  can_simulate: true,
}

export const requestRow = {
  id: '22222222-2222-4222-8222-222222222222', number: 12, title: 'Application de réservation', requester_name: 'Camille Test', mine: true,
  org_unit: null, portfolio: null, type: null, theme: null, urgency: 'normal', desired_date: null, status: 'submitted', score: null, scored: 0,
  estimate_budget: null, project_id: null, created_at: '2026-11-01T09:00:00Z', updated_at: '2026-11-01T09:00:00Z', can_instruct: true,
}

export const lineupOptions = { org_units: [], portfolios: [], types: [], themes: [], teams: [], criteria: [], instructs: true, can_configure: true }

export const summary = {
  projects: 3, weather: { calm: 1, swell: 1, rough: 1 }, budget_planned: 300000, budget_committed: 150000, budget_spent: 80000,
  progress_weighted: 40, protected_milestones_at_risk: 0,
}

export const budget = {
  project_id: PROJECT_ID, sector: 'private', unit: 'HT', can_edit: true, manual: false,
  labels: { investment: 'Investissement', operating: 'Fonctionnement', unassigned: 'Non affecté' },
  planned: 120000, committed: 60000, spent: 30000,
  rows: [{ fiscal_year: 2026, section: 'investment', planned: 120000, committed: 60000, spent: 30000, available: 60000 }],
  lines: [], orders: [], suppliers: [], contracts: [],
}

const task = { parent_id: null, kind: 'task', milestone_kind: null, due_date: null, vendor: false, company_id: null, protected: false }
export const plan = {
  project_id: PROJECT_ID, project_name: project.name, has_plan: true, start_date: '2026-01-05', end_date: '2026-12-18', progress: 42,
  tasks: [
    { ...task, id: 't1', name: 'Cadrage', start_date: '2026-01-05', end_date: '2026-02-27', progress: 100, done: true, sort_order: 1 },
    { ...task, id: 't2', name: 'Réalisation', start_date: '2026-03-02', end_date: '2026-10-30', progress: 30, done: false, sort_order: 2 },
  ],
  dependencies: [], access, board_columns: [], sprints: [], teams: [], companies: [],
}
