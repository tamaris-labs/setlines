// Types et appels du domaine « projects » (A3.2, mêmes domaines que le serveur).
import type { ProgrammeTimeline } from '../lib/programmeTimeline'
import { ifMatch, request, send } from './client'
import type { RelatedKind, Relations } from './collaboration'
import type { Access, NamedRef, PortfolioRef, ProjectBatchOut, ThemeRef } from './core'
import type { AccountType } from './identity'
import type { MilestoneKind, Plan } from './planning'
import type { Risk, RiskInput } from './risks'

export type Weather = 'calm' | 'swell' | 'rough'

export type Method = 'waterfall' | 'scrum' | 'kanban'

export type Visibility = 'open' | 'restricted' | 'confidential'

/** Accord du commanditaire au-delà d'un seuil d'écart (0.1.2, #164) ; désactivé par défaut */
export interface SponsorSettings {
  enabled: boolean
  /** Recul de la fin ou d'un jalon, en jours */
  days: number
  /** Hausse du budget prévu, en % */
  budget_pct: number
}

export interface Project {
  id: string
  /** Code lisible (0.8.4) : « P-12 », « T-4 »… ; aucun pour un objet masqué */
  code?: string | null
  parent_id: string | null
  portfolio: PortfolioRef | null
  kind: 'program' | 'project' | 'subproject'
  method: Method
  status: 'draft' | 'active' | 'suspended' | 'stopped' | 'done'
  /** CL (0.1.20) : projet clos rangé aux archives, hors des listes par défaut */
  archived_at?: string | null
  rank: number | null
  name: string
  objective: string | null
  manager: string | null
  /** Vides pour une ligne masquée (projet confidentiel vu d'au-dessus) */
  weather: Weather | null
  /** « better » ou « worse » par rapport à la déclaration précédente (#311) */
  weather_trend?: 'better' | 'worse' | null
  progress: number | null
  /** Vide quand la personne connectée n'a pas à voir les montants */
  budget_planned: number | null
  budget_committed: number | null
  budget_spent?: number | null
  start_date: string | null
  end_date: string | null
  protected_milestone_at_risk: boolean
  type_id: string | null
  type_name: string | null
  has_plan: boolean
  visibility: Visibility
  /** Ligne « Projet confidentiel » : seuls l'état et les montants consolidés restent */
  masked: boolean
  access: Access
  themes: ThemeRef[]
  /** Place dans le plan pluriannuel ; vide = hors plan */
  plan_tier?: PlanTier | null
  /** Saisie des temps obligatoire sur ce projet */
  time_required?: boolean
  /** Temps validés par le responsable (0.4.3) */
  time_validation?: boolean
  /** Icône facultative (Tabler Icons), avant le nom */
  icon?: string | null
  /** Projet client (lot PB, rc.20) : montants vides comme le budget */
  client_name?: string | null
  contract_ref?: string | null
  revenue_planned?: number | null
  revenue_actual?: number | null
  margin_planned?: number | null
  margin_actual?: number | null
  /** Marge (0.5.0, lot 6) : saisie ou calculée (CA − achats − temps valorisés) */
  margin_mode?: 'entered' | 'computed'
  margin_time_cost?: number | null
  /** Jours sans taux d'équipe : non valorisés */
  unrated_days?: number | null
  /** Jours « à valider » (0.5.0) : saisis, pas encore validés, hors de la marge calculée */
  pending_days?: number | null
  /** Jours vendus, et jours facturables consommés */
  sold_days?: number | null
  consumed_days?: number | null
  /** Charge totale (j/h) : elle pondère l'avancement d'un programme (0.5.0, lot 5) */
  effort_total?: number | null
  /** Règle de calcul d'un programme, dite à l'écran */
  programme_rule?: string | null
  /** Sous-projets du programme) quand la personne n'en lit qu'une partie : chiffres partiels (P5) */
  children_total?: number | null
  /** Dernière note du projet en cours (0.5.2) et la précédente ; vides sans notation */
  score?: number | null
  score_previous?: number | null
  children: Project[]
}

export type PlanTier = 'flagship' | 'structural'

export interface Milestone {
  id: string
  /** Code lisible (0.8.4) : « P-12 », « T-4 »… ; aucun pour un objet masqué */
  code?: string | null
  name: string
  /** Date due d'un jalon protégé, date prévue sinon */
  due_date: string
  planned_date: string
  kind: MilestoneKind
  done: boolean
  protected: boolean
  /** Date protégée menacée : planning (ou fin du projet) au-delà de la date due */
  late: boolean
  /** Non atteint, date passée (date du jour de l'organisation) */
  overdue?: boolean
  /** Risques ouverts qui menacent ce jalon (absent pour qui ne voit pas les risques) */
  open_risks?: number | null
}

export interface TrashEntry {
  id: string
  kind: string
  code?: string | null
  label: string
  deleted_by: string
  created_at: string
  count: number
}

export interface MethodChange {
  from_method: Method
  to_method: Method
  counts: Record<string, number>
  effects: string[]
}

export interface WeatherReport {
  id: string
  weather: Weather
  comment: string | null
  author: string | null
  created_at: string
}

export interface Activity {
  id: string
  action: string
  summary: string
  author: string | null
  account_type: AccountType | null
  project_id?: string | null
  project_name?: string | null
  created_at: string
}

export interface ProjectDetail extends Project {
  /** Concurrence (B-17) : renvoyée en If-Match avec une modification de la fiche */
  version?: number
  /** Une fiche n'est jamais masquée : météo et avancement sont toujours là */
  weather: Weather
  progress: number
  /** Parents, avec leur code (1.2.0) */
  breadcrumb: (NamedRef & { code?: string | null })[]
  milestones: Milestone[]
  risks: Risk[]
  weather_history: WeatherReport[]
  /** Mes notifications non lues sur le fil du projet (onglet Échanges) */
  unread_exchange_ids: string[]
  /** Lancement (rc.27, option B) : date, et référence figée (sans budget pour qui ne voit pas les montants) */
  launched_at?: string | null
  reference?: ProjectReference | null
  /** Commanditaire (0.1.2) : reçoit la demande d'accord au-delà du seuil d'écart */
  sponsor_id?: string | null
  sponsor_name?: string | null
  /** Projet par phases en une seule étape (modèle « Projet simple », rejeu du 18/11) */
  simple?: boolean
  /** « À traiter » : contrôles faits dans les droits de la personne (audit A03) */
  attention?: ProjectAttention | null
  /** Programme : ce qui attend dans chacun de ses sous-projets lisibles (0.1.18) */
  children_attention?: ChildAttention[]
  /** Agile à l'échelle (0.6.6) : le programme suit une cadence commune */
  agile_scale?: boolean
  /** Date butoir du programme (0.6.6), et projets enfants lisibles qui finissent après elle */
  deadline?: string | null
  deadline_overrun?: string[]
}

/** Un sous-projet vu depuis la fiche de son programme : de quoi appliquer les règles de sa propre fiche. */
export interface ChildAttention {
  id: string
  code?: string | null
  name: string
  status: Project['status']
  can_see_risks: boolean
  milestones: Milestone[]
  risks: Risk[]
  attention: ProjectAttention
  last_news: string | null
}

export type AttentionCheck = 'risks' | 'milestones' | 'actions' | 'arbitrations'

export interface ProjectAttention {
  /** Date du jour de l'organisation, celle des contrôles */
  today: string
  checked: AttentionCheck[]
  overdue_actions: { id: string; code?: string | null; text: string; owner: string | null; due_date: string; meeting_id: string | null }[]
  pending_arbitrations: { id: string; code?: string | null; question: string; recipient: string; due_date: string; late: boolean }[]
}

export type ProjectPatch = Partial<
  Pick<
    Project,
    | 'name'
    | 'objective'
    | 'manager'
    | 'progress'
    | 'budget_planned'
    | 'budget_committed'
    | 'start_date'
    | 'end_date'
    | 'method'
    | 'status'
    | 'type_id'
    | 'visibility'
    | 'plan_tier'
    | 'time_required'
    | 'time_validation'
    | 'icon'
    | 'client_name'
    | 'contract_ref'
    | 'revenue_planned'
    | 'revenue_actual'
    | 'margin_planned'
    | 'margin_actual'
    | 'margin_mode'
    | 'sold_days'
  >
> & {
  /** Date butoir d'un programme (0.6.6) */
  deadline?: string | null
  /** Motif d'un écart à la référence d'un projet lancé (rc.27, option C) */
  reason?: string
}

export interface Template {
  id: string
  name: string
  method: Method
  description: string
  weeks: number
  detailed: boolean
  outline: { phase: string; steps: string[] }[]
  /** Proposé par le statut NIS 2 de l'organisation (0.5.3) */
  suggested_for?: 'essential' | 'important' | null
}

export interface CreateOptions {
  templates: Template[]
  portfolios: PortfolioRef[]
  parents: NamedRef[]
  teams: NamedRef[]
  types: NamedRef[]
  themes: NamedRef[]
  today: string
}

/** Référence d'un projet, figée à son lancement (rc.27, option B). */
export interface ProjectReference {
  start_date: string | null
  end_date: string | null
  budget_planned?: number
  milestones: Record<string, { name: string; date: string | null }>
  /** Numéro de la référence : 2 et plus quand elle a été reposée (P1) */
  number?: number
}

export interface NewProject {
  name: string
  start_date: string
  end_date?: string | null
  portfolio_id?: string | null
  parent_id?: string | null
  type_id?: string | null
  theme_ids?: string[]
  team_id?: string | null
  objective?: string | null
  manager?: string | null
  budget_planned?: number | null
  visibility?: Visibility
  /** En préparation (rc.27, option B) : monté d'abord, lancé ensuite */
  draft?: boolean
  /** Programme créé directement (0.8.2) : sans planning ni budget propres */
  program?: boolean
}

/** Programme d'arrivée d'un rattachement, ou projet qui le deviendra (0.8.2) */
export interface AttachOption {
  id: string
  name: string
  becomes_programme: boolean
}

export type Delivery = 'yes' | 'partial' | 'no'

export type Adoption = 'yes' | 'partial' | 'no' | 'too_early'

export interface Projection {
  project_id: string
  project_name: string
  as_of: string
  planned_pct: number | null
  earned_pct: number | null
  spi: number | null
  forecast_end: string | null
  planned_end: string | null
  slip_days: number | null
  cpi: number | null
  estimate_at_completion: number | null
  budget_planned: number | null
  hypotheses: string[]
  verdict: string
  /** project : tout le planning ; visible : seulement les tâches visibles par la personne */
  scope?: 'project' | 'visible'
  tasks_counted?: number
  /** Base du coût projeté : facturé, ou engagé (approximation) */
  cost_basis?: 'invoiced' | 'committed' | null
  /** Fin au plan validé : la référence de l'écart montré par la carte (rejeu du 18/11) */
  baseline_end?: string | null
}

export type FindingLevel = 'error' | 'warning' | 'info'

export interface QualityReport {
  projects: {
    id: string
    code?: string | null
    name: string
    score: number
    can_edit: boolean
    findings: { code: string; level: FindingLevel; message: string; fix: string }[]
  }[]
  total: number
  errors: number
  warnings: number
}

export interface RelatedRef {
  link_id?: string | null
  kind: RelatedKind
  id: string
  title: string
  project?: string | null
  project_code?: string | null
  /** Adresse de l'objet dans l'application (E33) */
  url: string
  can_unlink?: boolean
  /** Code lisible (0.8.4) */
  code?: string | null
}

/** Objet retrouvé par son code lisible (0.8.4) : rien si invisible ou inexistant */
export interface CodeHit {
  kind: string
  id: string
  code: string
  title: string
  project?: string | null
  project_code?: string | null
  url: string
}

/** Notation d'un projet en cours (0.5.2, P27) : mêmes critères et même score que les demandes ;
 * chaque notation garde le nom et le poids du critère du jour où elle est donnée. */
export interface ScoreNotation {
  scored_on: string
  author: string | null
  score: number | null
  items: { criterion_id: string | null; name: string; weight: number; value: number }[]
}

export interface ProjectScores {
  criteria: { id: string; name: string; description: string | null; weight: number }[]
  /** De la plus récente à la plus ancienne */
  notations: ScoreNotation[]
  score: number | null
  scored_on: string | null
  previous: number | null
  previous_on: string | null
  can_rate: boolean
}

export const projectsApi = {
  scores: {
    get: (projectId: string) => request<ProjectScores>(`/projects/${projectId}/scores`),
    rate: (projectId: string, scores: Record<string, number>) =>
      request<ProjectScores>(`/projects/${projectId}/scores`, send('POST', { scores })),
  },
  quality: (mine = false) => request<QualityReport>(`/quality${mine ? '?mine=true' : ''}`),
  projection: (projectId: string) => request<Projection>(`/projects/${projectId}/projection`),
  sponsor: {
    settings: () => request<SponsorSettings>('/admin/sponsor'),
    setSettings: (body: SponsorSettings) => request<SponsorSettings>('/admin/sponsor', send('PUT', body)),
    set: (projectId: string, userId: string | null) =>
      request<{ sponsor_id: string | null; sponsor_name: string | null }>(`/projects/${projectId}/sponsor`, send('PUT', { user_id: userId })),
  },
  /** L'objet d'un code lisible (« P-12 », 0.8.4), sous les droits de la personne */
  codes: (q: string) => request<CodeHit[]>(`/codes?q=${encodeURIComponent(q)}`),
  /** Liens entre objets (E32) : « relié à », dans les droits de la personne */
  relations: {
    of: (kind: RelatedKind, id: string) => request<Relations>(`/relations/${kind}/${id}`),
    search: (q: string, kind: RelatedKind, id: string) =>
      request<RelatedRef[]>(`/relations/search?${new URLSearchParams({ q, exclude_kind: kind, exclude_id: id })}`),
    add: (kind: RelatedKind, id: string, toKind: RelatedKind, toId: string) =>
      request<Relations>('/relations', send('POST', { kind, id, to_kind: toKind, to_id: toId })),
    remove: (linkId: string) => request<void>(`/relations/${linkId}`, send('DELETE')),
  },
  create: {
    options: () => request<CreateOptions>('/projects/new/options'),
    project: (body: NewProject & { template_id: string }) =>
      request<ProjectDetail>('/projects', send('POST', body)),
    applyTemplate: (projectId: string, templateId: string) =>
      request<Plan>(`/projects/${projectId}/template`, send('POST', { template_id: templateId })),
  },
  trash: {
    list: (projectId: string) => request<TrashEntry[]>(`/projects/${projectId}/trash`),
    restore: (id: string) => request<TrashEntry>(`/trash/${id}/restore`, send('POST')),
  },
  project: {
    get: (id: string) => request<ProjectDetail>(`/projects/${id}`),
    /** Frise d'un programme : ses sous-projets lisibles (0.1.16, #381) */
    timeline: (id: string) => request<ProgrammeTimeline>(`/projects/${id}/timeline`),
    /** Dossier du projet en PDF, fait par le serveur ; `children` : avec chaque sous-projet lu */
    dossier: (id: string, children = false) => request<Blob>(`/projects/${id}/dossier.pdf${children ? '?children=true' : ''}`, {}, 'blob'),
    /** Demander un point (E15) : le message entre au fil, les responsables sont prévenus */
    point: (id: string, body: string) => request<{ told: number }>(`/projects/${id}/point`, send('POST', { body })),
    /** Demander un point sur plusieurs projets (actions groupées, 0.8.0), projet par projet */
    batch: (ids: string[], body: string) => request<ProjectBatchOut>('/projects/batch', send('POST', { ids, action: 'point', body })),
    methodChange: (id: string, to: Method) =>
      request<MethodChange>(`/projects/${id}/method-change?to=${to}`),
    patch: (id: string, body: ProjectPatch, version?: number) =>
      request<ProjectDetail>(`/projects/${id}`, ifMatch(send('PATCH', body), version)),
    weather: (id: string, weather: Weather, comment?: string) =>
      request<ProjectDetail>(`/projects/${id}/weather`, send('POST', { weather, comment })),
    /** Lancer le projet (rc.27, option B) : il quitte « En préparation », sa référence est figée */
    launch: (id: string, version?: number) => request<ProjectDetail>(`/projects/${id}/launch`, ifMatch(send('POST', {}), version)),
    /** Clôture qui fige (CL, 0.1.20) : rouvrir avec un motif, archiver, désarchiver */
    reopen: (id: string, reason: string) => request<ProjectDetail>(`/projects/${id}/reopen`, send('POST', { reason })),
    archive: (id: string) => request<ProjectDetail>(`/projects/${id}/archive`, send('POST', {})),
    unarchive: (id: string) => request<ProjectDetail>(`/projects/${id}/unarchive`, send('POST', {})),
    /** Rattacher à un programme (0.6.9, § 12.44) : les programmes possibles, puis le rattachement */
    attachOptions: (id: string) => request<AttachOption[]>(`/projects/${id}/attach/options`),
    attach: (id: string, programId: string) => request<ProjectDetail>(`/projects/${id}/attach`, send('POST', { program_id: programId })),
    /** « + » d'un programme (0.8.2) : les projets existants qui peuvent s'y rattacher */
    attachable: (id: string) => request<AttachOption[]>(`/projects/${id}/attachable`),
    /** Transformer un projet en programme (0.8.2) */
    makeProgramme: (id: string) => request<ProjectDetail>(`/projects/${id}/programme`, send('POST', {})),
    /** Poser la référence à tout moment (audit 0.1.18, P1) ; la reposer demande un motif */
    reference: (id: string, reason: string | null, version?: number) => request<ProjectDetail>(`/projects/${id}/reference`, ifMatch(send('POST', { reason }), version)),
    rank: (id: string, rank: number) =>
      request<ProjectDetail>(`/projects/${id}/rank`, send('POST', { rank })),
    activity: (id: string) => request<Activity[]>(`/projects/${id}/activity`),
    addMilestone: (id: string, body: Pick<Milestone, 'name' | 'due_date' | 'kind'>) =>
      request<Milestone>(`/projects/${id}/milestones`, send('POST', body)),
    addRisk: (id: string, body: RiskInput & { label: string }) =>
      request<Risk>(`/projects/${id}/risks`, send('POST', body)),
    riskOwners: (id: string) => request<NamedRef[]>(`/projects/${id}/risk-owners`),
  },
  milestone: {
    patch: (id: string, body: Partial<Omit<Milestone, 'id' | 'protected'>> & { reason?: string }) =>
      request<Milestone>(`/milestones/${id}`, send('PATCH', body)),
    remove: (id: string) => request<string>(`/milestones/${id}`, send('DELETE'), 'text'),
  },
}
