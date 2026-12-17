// Types et appels du domaine « portfolio » (A3.2, mêmes domaines que le serveur).
import { request, send } from './client'
import type { NamedRef } from './core'
import type { Role } from './identity'
import type { PlanView } from './planning'
import type { Adoption, Delivery, Project, Weather } from './projects'
import type { CrossRiskScope, CrossRiskTarget, RiskCategory, RiskState, RiskZone } from './risks'

export interface PlanSettings {
  name: string
  start: string
  end: string
  default: boolean
  sector: 'public' | 'private'
  /** Jalons du mandat (lot CN) ; le mi-mandat est calculé (computed) */
  milestones?: TermMilestone[]
}

export interface TermMilestone {
  date: string
  label: string
  computed?: boolean
}

export interface Preproject {
  id: string
  number: number
  title: string
  theme: NamedRef | null
  portfolio: NamedRef | null
  status: string
  urgency: string
  start: string | null
  months: number | null
  estimate_budget: number | null
  score: number | null
}

/** Un risque ouvert d'un projet lisible, dans une consolidation du portefeuille ; un risque
 * transverse n'a pas de projet (`scope` direction ou portefeuille, `target` son nom). */
export interface PortfolioRisk {
  id: string
  /** Code lisible (0.8.4) */
  code?: string | null
  label: string
  project_id: string | null
  project: string | null
  project_code?: string | null
  scope?: 'project' | CrossRiskScope
  target?: string | null
  owner: string | null
  action: string | null
  due_date: string | null
  probability: number
  impact: number
  criticality: number
  zone: RiskZone
  category: RiskCategory | null
  state: RiskState
}

export interface RiskCell {
  probability: number
  impact: number
  criticality: number
  zone: RiskZone
  count: number
  /** Comptés mais jamais listés : projet confidentiel vu d'en haut */
  hidden: number
}

export interface RiskMatrix {
  scale: number
  cells: RiskCell[]
  risks: PortfolioRisk[]
  total: number
  hidden: number
  projects: number
  /** Risques transverses comptés */
  cross?: number
  /** Directions et portefeuilles où la personne peut poser un risque transverse */
  cross_targets?: CrossRiskTarget[]
}

export interface LinkedProject {
  id: string
  project_id: string | null
  code?: string | null
  name: string
  start_date: string | null
  end_date: string | null
  note: string | null
}

export interface ProjectDependencies {
  waits_for: LinkedProject[]
  blocks: LinkedProject[]
  can_edit: boolean
}

export interface PortfolioSummary {
  /** Projets en cours, confidentiels compris (règle unique D-22) */
  projects: number
  masked?: number
  /** Projets que ne lit pas qui lit toute l'organisation : total partiel (P5) */
  hidden?: number
  preparing?: number
  closed?: number
  weather: Record<Weather, number>
  budget_planned: number | null
  budget_committed: number | null
  budget_spent?: number | null
  /** Projets dont les montants sont totalisés (USA-06) */
  amounts_projects?: number
  progress_weighted: number
  protected_milestones_at_risk: number
  /** Projets clients (lot PB) : CA et marge consolidés, vides sans les montants */
  client_projects?: number
  revenue_planned?: number | null
  revenue_actual?: number | null
  margin_planned?: number | null
  margin_actual?: number | null
}

export interface MapProject {
  id: string
  code?: string | null
  name: string
  masked: boolean
  kind: string
  parent_id: string | null
  top_id: string
  rank: number | null
  portfolio_id: string | null
  org_unit_id: string | null
  type_id: string | null
  theme_ids: string[]
  status: 'draft' | 'active' | 'suspended' | 'stopped' | 'done'
  /** CL (0.1.20) : projet clos rangé aux archives, masqué sauf filtre « Archivés » */
  archived?: boolean
  /** Vides pour une ligne masquée */
  weather: Weather | null
  progress: number | null
  budget_planned: number | null
  budget_committed: number | null
  budget_spent?: number | null
  effort_total: number
  effort_left: number
  delta_weeks: number | null
  protected_risk: boolean
  /** Pire criticité ouverte (0 sans risque ouvert) ; vide si les risques ne sont pas visibles */
  risk_max?: number | null
  stale_days: number | null
  start_date: string | null
  end_date: string | null
  has_plan: boolean
  /** Lentilles de Spot : vides pour une ligne masquée */
  method?: 'waterfall' | 'scrum' | 'kanban' | null
  team_id?: string | null
  fiscal_year?: number | null
  /** Projection à une date future (lot EJ) ; vide aujourd'hui, dans le passé, ligne masquée */
  outlook?: MapOutlook | null
}

/** État projeté d'un projet (rc.12, lot EJ) : déterministe, d'après son planning */
export interface MapOutlook {
  phase: 'not_started' | 'running' | 'done' | 'frozen'
  /** pace : rythme constaté ; plan : planning supposé tenu ; stalled : rien d'avancé ; none : sans dates */
  basis: 'pace' | 'plan' | 'stalled' | 'none' | 'frozen'
  planned_pct: number | null
  forecast_end: string | null
  slip_days: number | null
}

/** Projets d'un signal relus par le serveur : un projet devenu invisible n'est que compté. */
export interface DecisionContextProjects {
  projects: { id: string; name: string; top_id: string | null; protected_risk: boolean }[]
  missing: number
  today: string
}

export interface MapData {
  tenant: string
  org_units: { id: string; name: string; parent_id: string | null }[]
  portfolios: { id: string; code?: string | null; name: string; org_unit_id: string | null }[]
  themes: { id: string; name: string }[]
  types: { id: string; name: string }[]
  teams?: { id: string; name: string }[]
  projects: MapProject[]
  /** Projets en cours que ne lit pas qui lit toute l'organisation : total partiel (P5) */
  hidden?: number
  today: string
  /** Date de la photo ou de la projection affichée ; vide : aujourd'hui */
  at?: string | null
  /** Date future : projection au rythme constaté (lot EJ), et ses hypothèses */
  projection?: boolean
  hypotheses?: string[]
}

export type DashboardProfile = 'direction' | 'pilot' | 'manager' | 'contributor' | 'reader' | 'guest' | 'vendor'

export interface Dashboard {
  profile: DashboardProfile
  my_projects: {
    id: string
    /** Code lisible (0.8.4) */
    code?: string | null
    name: string
    weather: Weather
    progress: number
    role: Role | null
    next_milestone: { code?: string | null; name: string; date: string } | null
    late_tasks: number
    /** Jours depuis la dernière météo, ou le lancement ; aucun si ni l'une ni l'autre */
    quiet_days: number | null
    /** Peut redonner la météo (« Rien à signaler ») : le même droit que pour la déclarer */
    can_declare: boolean
    open_risks: number | null
  }[]
  deadlines: { date: string; kind: 'milestone' | 'task'; code?: string | null; name: string; project_id: string; project: string; project_code?: string | null; protected: boolean; link?: string }[]
  watch: { id: string; code?: string | null; name: string; weather: Weather; reasons: string[] }[]
  teams: { id: string; name: string; months: { month: string; load: number; capacity: number | null }[] }[] | null
  counts: { scope: number; rough: number; swell: number; protected_risk: number; portfolio?: number; masked?: number; hidden?: number; preparing?: number; closed?: number }
  /** Projets du périmètre à date protégée menacée : identifiants seulement (lien vers l'atelier) */
  protected_risk_ids?: string[]
  /** « Risques les plus critiques » (direction et pilotes) */
  top_risks?: PortfolioRisk[] | null
  /** Arbitrages en attente du périmètre (direction et pilotes, lot ED) */
  arbitrations?: PendingArbitrations | null
}

/** Un projet et sa météo comparée à la semaine dernière (passe de design 0.3.0, § 4) */
export interface WeekProject {
  id: string
  code?: string | null
  name: string
  weather: Weather
  /** Dernière météo déclarée avant lundi ; vide : le projet est « inchangé » */
  before: Weather | null
  change: 'worse' | 'better' | 'same'
  /** Premier jour de la grosse mer en cours */
  rough_since?: string | null
  portfolio?: string | null
  protected_milestone_at_risk?: boolean
}

export interface WeekReason {
  label: string
  count: number
}

export interface WeekDecision {
  id: string
  /** Codes de la demande d'arbitrage (DA-3) et du projet (1.2.1) */
  code?: string | null
  project_id: string
  project: string
  project_code?: string | null
  question: string
  recipient: string
  /** Attendue de la personne elle-même */
  mine: boolean
  due_date: string
  late: boolean
}

/** La semaine d'un décideur : son périmètre (A1, scope=mine) ou tout ce qu'il lit (B2, scope=all) */
export interface WeekOut {
  scope: 'mine' | 'all'
  kind: 'delegation' | 'perimeter' | 'organisation'
  /** Directions et portefeuilles qui nomment le périmètre */
  names: string[]
  organisation: string
  /** Lundi de la semaine en cours */
  since: string
  projects: WeekProject[]
  weather: Record<Weather, number>
  worse: number
  better: number
  reasons: WeekReason[]
  preparing: number
  closed: number
  masked: number
  hidden: number
  perimeter: number
  organisation_total: number
  decisions: WeekDecision[]
  decisions_pending: number
  decisions_late: number
  decisions_taken: number
}

export interface DashboardLayoutOut {
  order: string[]
  hidden: string[]
  /** Faux : la disposition par défaut du profil */
  custom: boolean
}

export interface PendingArbitrations {
  pending: number
  late: number
  /** Les douze premiers, les plus en retard d'abord */
  items: { id: string; code?: string | null; project_id: string; project: string; project_code?: string | null; question: string; recipient: string; due_date: string; late: boolean }[]
}

export interface PriorityItem {
  kind: 'project' | 'request'
  id: string
  name: string
  /** Numéro de la demande (D-12) */
  number: number | null
  /** Score de valeur sur 100 ; null : valeur non notée */
  value: number | null
  /** Jours-homme restants (projet) ou estimés (demande) ; null : non estimé */
  effort: number | null
  /** Pire criticité ouverte (0 : aucun risque ouvert) ; null : non évalué */
  risk: number | null
  /** Budget prévu ou estimé ; null si l'on ne voit pas les montants */
  budget: number | null
  weather: Weather | null
  status: string
}

export interface Priorities {
  items: PriorityItem[]
  /** Projets confidentiels comptés, jamais nommés ni placés */
  masked: number
}

export interface Benefit {
  id: string
  /** Code lisible (1.2.1) */
  code?: string | null
  label: string
  indicator: string | null
  unit: string | null
  baseline: number | null
  target: number | null
  target_date: string | null
  actual: number | null
  measured_on: string | null
  comment: string | null
  /** Atteint, non atteint, ou vide : pas encore mesuré ou sans cible */
  reached: boolean | null
  /** Bénéfice en euros, valeurs retirées : la personne ne voit pas les montants */
  amounts_hidden: boolean
  /** Nature (lot RB, rc.21) : choisie, ou financier si l'unité est un montant ; vide : non précisée */
  nature?: BenefitNature | null
  /** Gain financier par an, prévu et mesuré, et durée du gain (5 ans à défaut) */
  annual_value?: number | null
  annual_value_actual?: number | null
  value_years?: number | null
  request_id: string | null
  project_id: string | null
}

export type BenefitNature = 'financial' | 'functional' | 'quality' | 'compliance' | 'risk' | 'satisfaction' | 'other'

/** Retour sur investissement d'un projet (lot RB, rc.21) */
export interface ProjectRoi {
  project_id: string
  amounts_hidden: boolean
  financial_benefits: number
  cost_planned: number | null
  cost_actual: number | null
  time_cost: number | null
  unrated_days: number | null
  annual_gain: number | null
  gain_over_period: number | null
  roi_planned: number | null
  payback_years_planned: number | null
  annual_gain_actual: number | null
  roi_actual: number | null
  payback_years_actual: number | null
  /** rc.21.1 (SH) : fonctionnement après le projet, VAN et TRI */
  running_maintenance: number | null
  running_licences: number | null
  running_cost: number | null
  net_annual_gain: number | null
  npv_enabled: boolean
  discount_rate: number | null
  cash_flows: number[] | null
  npv: number | null
  irr: number | null
  non_financial: Benefit[]
}

export interface RoiSettings {
  npv_enabled: boolean
  discount_rate: number
  sector: string
  recommended: boolean
}

export interface RoiSummary {
  projects: { id: string; code?: string | null; name: string; cost_planned: number; annual_gain: number; roi_planned: number | null; payback_years_planned: number | null; roi_actual: number | null }[]
  non_financial_only: number
  amounts_hidden: number
}

export interface BenefitInput {
  label: string
  indicator?: string | null
  unit?: string | null
  baseline?: number | null
  target?: number | null
  target_date?: string | null
  nature?: BenefitNature | null
  annual_value?: number | null
  value_years?: number | null
}

export type BenefitPatch = Partial<BenefitInput> & {
  annual_value_actual?: number | null
  actual?: number | null
  measured_on?: string | null
  comment?: string | null
}

export interface Outcome {
  delivered: Delivery | null
  adopted: Adoption | null
  note: string | null
  on: string | null
}

export interface ProjectBenefits {
  benefits: Benefit[]
  outcome: Outcome
  closed: boolean
  can_edit: boolean
}

/** Bénéfices consolidés d'un programme (0.6.6) : les siens et ceux de ses projets lisibles, en lecture */
export interface ProgrammeBenefits {
  rows: { project: { id: string; code?: string | null; name: string }; benefit: Benefit }[]
  /** Bénéfices mesurés (une valeur relevée), et atteints */
  measured: number
  reached: number
}

export interface RequestBenefits {
  benefits: Benefit[]
  can_edit: boolean
  project_id: string | null
}

export interface BenefitsSummary {
  closed: number
  with_benefits: number
  measured_projects: number
  benefits: number
  benefits_measured: number
  benefits_reached: number
  to_measure: { id: string; code?: string | null; name: string }[]
}

export type ExportKind = 'gantt-pdf' | 'gantt-png' | 'map-csv' | 'requests-csv' | 'projects-csv' | 'support-pdf' | 'support-pptx' | 'decisions-csv' | 'budget-csv' | 'plan-pdf' | 'plan-pptx' | 'committee-pdf'

export interface SiteProject {
  id: string
  code?: string | null
  name: string
  weather: Weather
  progress: number
  status: string
  icon?: string | null
}

export interface Site {
  id: string
  name: string
  address: string | null
  latitude: number
  longitude: number
  icon: string | null
  projects: SiteProject[]
}

export interface Sites {
  sites: Site[]
  can_manage: boolean
  tiles: string
  attribution: string
}

export interface SiteInput {
  name?: string
  address?: string | null
  latitude?: number
  longitude?: number
  icon?: string | null
}

export interface ViewConfig {
  columns: string[]
  sort?: { key: string; dir: string } | null
  filters: Record<string, string | boolean | null>
}

/** Vue enregistrée de la grille des projets (0.4.3) */
export interface SavedView {
  id: string
  name: string
  shared: boolean
  editable: boolean
  config: ViewConfig
  created_by?: string | null
}
export interface SavedViews {
  views: SavedView[]
  can_share: boolean
}

export const portfolioApi = {
  views: {
    list: () => request<SavedViews>('/views'),
    add: (body: { name: string; config: ViewConfig; shared?: boolean }) => request<SavedViews>('/views', send('POST', body)),
    edit: (id: string, body: { name?: string; config?: ViewConfig }) => request<SavedViews>(`/views/${id}`, send('PATCH', body)),
    remove: (id: string) => request<SavedViews>(`/views/${id}`, send('DELETE')),
    copy: (id: string) => request<SavedViews>(`/views/${id}/copy`, send('POST')),
    /** Classeur Excel du tableau affiché ; le serveur ne relit rien */
    xlsx: (body: { title: string; columns: string[]; rows: (string | number | null)[][] }) => request<Blob>('/views/export', send('POST', body), 'blob'),
  },
  sites: {
    list: () => request<Sites>('/sites'),
    create: (body: SiteInput) => request<Sites>('/sites', send('POST', body)),
    update: (id: string, body: SiteInput) => request<Sites>(`/sites/${id}`, send('PATCH', body)),
    remove: (id: string) => request<Sites>(`/sites/${id}`, send('DELETE')),
    ofProject: (projectId: string) => request<string[]>(`/projects/${projectId}/sites`),
    setForProject: (projectId: string, ids: string[]) => request<string[]>(`/projects/${projectId}/sites`, send('PUT', { ids })),
  },
  map: (at?: string | null) => request<MapData>(at ? `/map?at=${at}` : '/map'),
  mapDates: () => request<string[]>('/map/dates'),
  roadmap: {
    get: (compare?: string | null) => request<PlanView>(compare ? `/plan?compare=${compare}` : '/plan'),
    set: (body: { name?: string | null; start?: string | null; end?: string | null; milestones?: TermMilestone[] }) => request<PlanSettings>('/admin/plan', send('PUT', body)),
  },
  dependencies: {
    get: (projectId: string) => request<ProjectDependencies>(`/projects/${projectId}/dependencies`),
    add: (projectId: string, predecessor_id: string, note?: string | null) =>
      request<ProjectDependencies>(`/projects/${projectId}/dependencies`, send('POST', { predecessor_id, note: note ?? null })),
    remove: (projectId: string, dependencyId: string) =>
      request<ProjectDependencies>(`/projects/${projectId}/dependencies/${dependencyId}`, send('DELETE')),
  },
  dashboard: () => request<Dashboard>('/dashboard'),
  /** Alertes ciblées (P32) : prévenu quand un projet d'une direction passe en houle ou grosse mer */
  alerts: {
    list: () => request<WeatherAlert[]>('/alerts'),
    set: (body: { org_unit_id: string | null; level: 'rough' | 'swell' }) => request<WeatherAlert>('/alerts', send('POST', body)),
    remove: (id: string) => request<void>(`/alerts/${id}`, send('DELETE')),
  },
  /** « Depuis la semaine dernière » : périmètre (A1) ou toute l'organisation (B2) */
  week: (scope: 'mine' | 'all' = 'mine') => request<WeekOut>(`/portfolio/week?scope=${scope}`),
  projects: () => request<Project[]>('/projects'),
  /** Tableau de bord du portefeuille sur une page PDF, fait par le serveur (P13) */
  dashboardPdf: (orgUnitId?: string) => request<Blob>(`/portfolio/dashboard.pdf${orgUnitId ? `?org_unit_id=${orgUnitId}` : ''}`, {}, 'blob'),
  summary: (f: { orgUnitId?: string; themeId?: string; typeId?: string } = {}) => {
    const q = new URLSearchParams()
    if (f.orgUnitId) q.set('org_unit_id', f.orgUnitId)
    if (f.themeId) q.set('theme_id', f.themeId)
    if (f.typeId) q.set('type_id', f.typeId)
    return request<PortfolioSummary>(`/portfolio/summary${q.size ? `?${q}` : ''}`)
  },
  /** Matrice de priorisation (lot EB) : valeur, effort, risque par projet et demande notée */
  priorities: () => request<Priorities>('/portfolio/priorities'),
  // Bénéfices attendus et bilan de clôture (lot EC, rc.12)
  benefits: {
    ofProject: (projectId: string) => request<ProjectBenefits>(`/projects/${projectId}/benefits`),
    ofProgramme: (projectId: string) => request<ProgrammeBenefits>(`/projects/${projectId}/benefits/programme`),
    addToProject: (projectId: string, body: BenefitInput) =>
      request<Benefit>(`/projects/${projectId}/benefits`, send('POST', body)),
    ofRequest: (requestId: string) => request<RequestBenefits>(`/requests/${requestId}/benefits`),
    addToRequest: (requestId: string, body: BenefitInput) =>
      request<Benefit>(`/requests/${requestId}/benefits`, send('POST', body)),
    patch: (id: string, body: BenefitPatch) => request<Benefit>(`/benefits/${id}`, send('PATCH', body)),
    remove: (id: string) => request<string>(`/benefits/${id}`, send('DELETE'), 'text'),
    outcome: (projectId: string, body: Outcome) =>
      request<Outcome>(`/projects/${projectId}/outcome`, send('PUT', body)),
    summary: () => request<BenefitsSummary>('/benefits/summary'),
    roi: (projectId: string) => request<ProjectRoi>(`/projects/${projectId}/roi`),
    setRunning: (projectId: string, body: { maintenance: number | null; licences: number | null }) =>
      request<ProjectRoi>(`/projects/${projectId}/roi/running`, send('PUT', body)),
    settings: () => request<RoiSettings>('/admin/roi-settings'),
    saveSettings: (body: { npv_enabled: boolean; discount_rate: number | null }) => request<RoiSettings>('/admin/roi-settings', send('PUT', body)),
    roiSummary: () => request<RoiSummary>('/roi/summary'),
  },
}

/** Alerte ciblée (P32, 0.3.0) : vide `org_unit_id` = tout ce que la personne lit */
export interface WeatherAlert {
  id: string
  org_unit_id: string | null
  org_unit: string | null
  level: 'rough' | 'swell'
  created_at: string
}
