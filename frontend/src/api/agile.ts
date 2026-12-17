// Types et appels du domaine « agile » (A3.2, mêmes domaines que le serveur).
import { request, send } from './client'
import type { Method } from './projects'
import type { MonthLoad } from './resources'

export interface SprintPlanning {
  sprint_id: string
  days: number
  points: number
  hours: number
  unestimated: number
  unassigned_hours: number
  capacity: number
  people: { user_id: string; name: string; capacity: number; set: boolean; assigned: number; tasks: number; po: boolean }[]
}

export interface KanbanFlow {
  cumulative_flow: { date: string; todo: number; doing: number; done: number }[]
  throughput: { week: string; done: number }[]
  flow_times: Record<'lead' | 'cycle', { count: number; average: number | null; p85: number | null }>
  aging: { id: string; code?: string | null; name: string; days: number }[]
  forecast: FlowForecast
}

/** Prévision Monte-Carlo et ce qui la fonde (audit A11) */
export interface FlowForecast {
  remaining: number
  p50: string | null
  p85: string | null
  status?: 'done' | 'no_throughput' | 'insufficient' | 'ok'
  observed_weeks?: number
  finished?: number
  runs?: number
  min_weeks?: number
  min_finished?: number
}

export interface VMetrics {
  s_curve: { date: string; planned: number; actual: number | null }[]
  milestones: { id: string; code?: string | null; name: string; protected: boolean; due: string | null; points: { at: string; planned: string }[] }[]
  charge: { planned_days: number; consumed_days: number; earned_days: number } | null
}

/** Tâche d'une story, ou sous-tâche d'une carte ou d'une tâche (lot BB, table work_item) */
export interface TaskLine {
  id: string
  /** Code « T-45 », dans la suite des tâches du planning (1.2.1) */
  code?: string | null
  story_id: string | null
  task_id: string | null
  parent_id: string | null
  title: string
  status: StoryStatus
  assignee_id: string | null
  assignee_name: string | null
  estimate_hours: number | null
  rank: number
}

export interface Epic {
  id: string
  /** Code lisible (0.8.4) : « P-12 », « T-4 »… ; aucun pour un objet masqué */
  code?: string | null
  name: string
  /** Objectif de l'épic (0.1.14) */
  description?: string | null
  rank: number
  done: boolean
  /** Livraison visée : un jalon du planning (lot CD) */
  release_id?: string | null
}

export interface TaskLinePatch {
  title?: string
  status?: StoryStatus
  assignee_id?: string
  unassign?: boolean
  estimate_hours?: number | null
  rank?: number
  parent_id?: string
  outdent?: boolean
}

export interface Criterion {
  id: string
  name: string
  description: string | null
  weight: number
  active: boolean
}

/** Plan de charge d'une personne (0.1.9) */
export interface PersonLoad {
  user_id: string
  name: string
  allocation_pct: number
  tasks: number
  months: MonthLoad[]
}

export interface WorkItem {
  kind: 'task' | 'story' | 'subtask' | 'action' | 'risk'
  id: string
  /** Code lisible (1.2.1) : T-, S-, A-, R- ; vide pour une sous-tâche */
  code?: string | null
  title: string
  project_id: string
  project: string
  project_code?: string | null
  due: string | null
  start: string | null
  progress: number | null
  status: string | null
  late: boolean
  /** Pourquoi c'est à moi : « vous », une équipe, un sprint, « votre entreprise » */
  via: string
  /** Tâche en retard d'un de mes projets (E31) : à qui elle est confiée */
  owner?: string | null
  can_update: boolean
  /** Tâche : décaler ses dates (1.0.0) ; avancer ne suffit pas pour décaler */
  can_plan?: boolean
  link: string
  labels?: string[]
}

export type StoryStatus = 'todo' | 'doing' | 'done'

export type SprintKind = 'sprint' | 'lull' | 'kickoff'

export type SprintStatus = 'planned' | 'active' | 'closed'

export interface AgileCriterion {
  id: string
  text: string
}

export interface StoryItem {
  id: string
  /** Code lisible (0.8.4) : « P-12 », « T-4 »… ; aucun pour un objet masqué */
  code?: string | null
  sprint_id: string | null
  title: string
  description: string | null
  points: number | null
  rank: number
  status: StoryStatus
  owner_id: string | null
  owner: string | null
  dor_checked: string[]
  dod_checked: string[]
  ready: boolean
  created_at: string
  done_at: string | null
  /** Tâche du planning que la story fait avancer (lien déclaré, facultatif) */
  task_id?: string | null
  task?: string | null
  epic_id?: string | null
  /** Feature du programme parent, Agile à l'échelle (0.6.7) */
  feature_id?: string | null
  labels?: string[]
  /** Type d'élément (E27) */
  kind?: StoryKind
  /** Blocage signalé (E25) : la raison */
  blocked_reason?: string | null
  /** Échéance posée par qui porte la story (D1) */
  due_date?: string | null
}

export type StoryKind = 'story' | 'bug' | 'tech'

export interface SprintItem {
  id: string
  /** Code lisible (1.2.1) */
  code?: string | null
  kind: SprintKind
  name: string
  goal: string | null
  notes: string | null
  start_date: string
  end_date: string
  status: SprintStatus
  committed_points: number | null
  done_points: number | null
  points: number
  points_done: number
  /** 0.3.1 (E28) : product owner hors capacité, reste reporté à la clôture, conclusion de la rétrospective */
  product_owner_id: string | null
  carried_count: number | null
  carried_to_id: string | null
  retro_summary: string | null
}

export interface AgileData {
  project_id: string
  project: string
  method: Method
  definitions: { dor: AgileCriterion[]; dod: AgileCriterion[] }
  sprints: SprintItem[]
  stories: StoryItem[]
  current_sprint_id: string | null
  can_edit: boolean
  can_contribute: boolean
  deck: number[]
  /** Tâches du planning auxquelles relier une story */
  tasks?: { id: string; name: string }[]
  /** Features du programme parent (0.6.7) ; vide : pas de champ « Feature » */
  features?: FeatureRef[]
}

export interface FeatureRef {
  id: string
  code?: string | null
  name: string
  enabler: boolean
}

/** Reprise d'un backlog par fichier CSV (0.6.3) : aperçu, puis import (ou rapport à blanc) */
export interface BacklogPreview {
  filename: string
  source?: 'jira' | 'linear' | 'github' | null
  row_count: number
  /** Champ Setlines (title, kind, status, points, labels, epic_name, assignee, description) → en-tête du fichier */
  mapping: Record<string, string>
  fields: Record<string, string>
  rows: { row: number; title: string; kind: string; status: string; points: number | null; epic: string | null; assignee: string | null }[]
  epics: string[]
  rejected: { row: number; reason: string }[]
}

export interface BacklogImportResult {
  dry_run: boolean
  imported: number
  epics_created: number
  epics_reused: number
  assigned: number
  assigned_as_text: number
  rejected: { row: number; reason: string }[]
  corrected: { row: number; note: string }[]
}

export interface SprintMetrics {
  sprint: string
  /** Heures restantes des tâches (vide si aucune tâche n'est estimée) */
  burndown_hours: { date: string; ideal: number; remaining: number | null }[]
  burndown: { date: string; ideal: number; remaining: number | null }[]
  burnup: { date: string; scope: number | null; done: number | null }[]
}

export interface ProjectMetrics {
  velocity: { sprints: { name: string; committed: number; done: number }[]; average: number | null; excluded: string[] }
  cumulative_flow: { date: string; todo: number; doing: number; done: number }[]
  flow_times: Record<'lead' | 'cycle', { count: number; average: number | null; p85: number | null }>
}

export interface RetroEntry {
  id: string
  column: 'keep' | 'stop' | 'start' | 'action'
  text: string
  author: string | null
  votes: number
  voted: boolean
  mine: boolean
}

export interface PokerState {
  id: string
  story_id: string
  story: string
  status: 'open' | 'revealed' | 'closed'
  voters: { name: string; voted: boolean; value: number | null }[]
  my_vote: number | null
  result: number | null
  can_reveal: boolean
}

// --- Lien avec le dépôt de code (0.3.1, E26, Pro) ---

export type CodeKind = 'gitlab' | 'github' | 'gitea'

export interface CodeRepo {
  id: string
  kind: CodeKind
  name: string
  url: string
  allow_private: boolean
  active: boolean
  /** Un jeton est enregistré ; il ne ressort jamais */
  has_token: boolean
  last_error: string | null
  last_sync_at: string | null
  projects: number
}

export interface CodeAdmin {
  enabled: boolean
  kinds: Record<string, string>
  private_possible: boolean
  repos: CodeRepo[]
}

export interface CodeRepoBrief {
  id: string
  kind: CodeKind
  name: string
  url: string
  last_error: string | null
  last_sync_at: string | null
}

export interface CodeRef {
  id: string
  task_id: string
  task_name: string
  task_ref: string
  kind: 'commit' | 'merge_request' | 'issue'
  external_id: string
  title: string
  url: string
  state: string | null
  occurred_at: string | null
}

export interface ProjectCode {
  enabled: boolean
  can_edit: boolean
  repo: CodeRepoBrief | null
  choices: CodeRepoBrief[]
  refs: CodeRef[]
}

export interface TaskCode {
  enabled: boolean
  task_ref: string
  refs: CodeRef[]
}

export type StoryPatch =Partial<Pick<StoryItem, 'title' | 'description' | 'points' | 'sprint_id' | 'status' | 'dor_checked' | 'dod_checked' | 'owner_id' | 'task_id' | 'epic_id' | 'feature_id' | 'labels' | 'kind' | 'blocked_reason' | 'due_date'>>

// --- Agile à l'échelle (0.6.6) : équipes d'un programme sur une cadence commune ---

export interface IncrementOut {
  id: string
  /** Code lisible (1.2.1) */
  code?: string | null
  name: string
  start_date: string
  end_date: string
  /** Clôture (0.6.8) : la vue « Bilan » n'apparaît qu'une fois l'incrément clos */
  closed_at?: string | null
}

export interface IterationOut {
  number: number
  start: string
  end: string
  /** Itération « innovation et planification », commune à toutes les équipes */
  ip: boolean
  current: boolean
}

/** Sprint d'une équipe placé sur une itération ; ses points ne s'additionnent jamais entre équipes */
export interface CellOut {
  iteration: number
  sprint_id: string
  name: string
  status: string
  start: string
  end: string
  done_points?: number | null
  aligned: boolean
}

export interface TeamOut {
  id: string
  code?: string | null
  name: string
  method: string
  manager: string | null
  /** Retiré de la cadence, ou cycle en V : hors cadence */
  off_cadence: boolean
  cells?: CellOut[]
  misaligned?: number
  /** Kanban : éléments terminés depuis le début de l'incrément, et en cours */
  flow_done?: number | null
  flow_doing?: number | null
  /** Hors cadence : prochain jalon */
  milestone?: string | null
  milestone_date?: string | null
}

export interface SummaryOut {
  current_iteration: number | null
  iteration_count: number
  stories_done: number
  flow_done: number
  active_sprints: number
  misaligned: number
}

export interface ScaleOut {
  enabled: boolean
  /** L'option peut s'activer ici ; sinon `reason` dit pourquoi */
  available: boolean
  reason: string | null
  can_edit: boolean
  cadence_start: string | null
  iteration_count: number | null
  iteration_weeks: number | null
  ip_iteration: boolean | null
  increments: IncrementOut[]
  increment?: IncrementOut | null
  iterations?: IterationOut[]
  teams?: TeamOut[]
  off_cadence?: TeamOut[]
  summary?: SummaryOut | null
}

export interface ScaleIn {
  enabled: boolean
  cadence_start?: string | null
  iteration_count?: number
  iteration_weeks?: number
  ip_iteration?: boolean
  /** Enfants directs retirés de la cadence */
  excluded?: string[] | null
}

export interface LoadRow {
  iteration: number
  sprint_id: string | null
  planned: number | null
  capacity_days: number
  capacity_points: number | null
  over: boolean
}

export interface Proposal {
  sprint_id: string
  name: string
  start: string
  end: string
  iteration: number
  to_start: string
  to_end: string
}

export interface TeamLoadOut {
  id: string
  name: string
  method: string
  manager: string | null
  off_cadence: boolean
  velocity: number | null
  rows: LoadRow[]
  proposals: Proposal[]
  can_edit_team: boolean
}

// --- Agile à l'échelle, contenu (0.6.7) : features, objectifs, clôture, démonstration ---

export type FeatureState = 'upcoming' | 'ongoing' | 'late' | 'done'

export interface FeatureOut {
  id: string
  /** Code lisible (0.8.4) : « P-12 », « T-4 »… ; aucun pour un objet masqué */
  code?: string | null
  name: string
  benefit: string | null
  enabler: boolean
  reason: string | null
  iteration: number | null
  owner_id: string | null
  owner: string | null
  description: string | null
  /** Équipes visibles qui ont une story de la feature */
  teams: string[]
  stories_done: number
  stories_total: number
  state: FeatureState
  state_label: string
  /** Notes de priorité (0.6.8, Pro) ; vides sans la licence */
  value?: number | null
  urgency?: number | null
  risk_reduction?: number | null
  size?: number | null
  priority?: number | null
}

export interface FeatureStoryOut {
  id: string
  code?: string | null
  title: string
  team: string
  team_id: string
  status: StoryStatus
}

export interface FeatureDetailOut extends FeatureOut {
  stories: FeatureStoryOut[]
}

export interface FeatureIn {
  name: string
  benefit?: string | null
  enabler?: boolean
  reason?: string | null
  iteration?: number | null
  owner_id?: string | null
  description?: string | null
  increment_id?: string | null
}

export type PriorityNotes = { value?: number | null; urgency?: number | null; risk_reduction?: number | null; size?: number | null }

export type FeaturePatch = Partial<Omit<FeatureIn, 'increment_id'>> & PriorityNotes

export interface ObjectiveOut {
  id: string
  text: string
  committed: boolean
  planned_value: number | null
  actual_value: number | null
}

export interface TeamObjectivesOut {
  id: string
  name: string
  /** Valeur obtenue ÷ valeur prévue ; vide = « non calculée » */
  predictability: number | null
  objectives: ObjectiveOut[]
  can_write: boolean
}

export interface ContentOut {
  increment_id: string
  increment: string
  start_date: string
  end_date: string
  closed_at: string | null
  demo: { task_id: string; name: string; day: string } | null
  iterations: { number: number; end: string }[]
  can_edit: boolean
  features: FeatureOut[]
  enablers: number
  teams: TeamObjectivesOut[]
}

export interface ObjectiveIn {
  team_id: string
  text: string
  committed?: boolean
  planned_value?: number | null
}

export type ObjectivePatch = Partial<Pick<ObjectiveOut, 'text' | 'committed' | 'planned_value' | 'actual_value'>>

// --- Pilotage du programme (0.6.8) : risques classés, priorité, bilan, rétrospective ---

export type RiskClass = 'open' | 'resolved' | 'owned' | 'accepted' | 'mitigated'

export interface RiskItemOut {
  id: string
  project_id: string
  label: string
  project: string
  owner: string | null
  occurred: boolean
}

export interface RiskClassOut {
  key: RiskClass
  label: string
  rule: string
  items: RiskItemOut[]
}

export interface ProgramRisksOut {
  classes: RiskClassOut[]
}

export interface PriorityRowOut {
  id: string
  name: string
  enabler: boolean
  value: number | null
  urgency: number | null
  risk_reduction: number | null
  size: number | null
  /** Vide sans les quatre notes : la feature n'est pas classée */
  priority: number | null
}

export interface PriorityOut {
  increment_id: string
  can_edit: boolean
  features: PriorityRowOut[]
}

export type DependencyState = 'delivered' | 'delivered_late' | 'conflict' | 'on_time' | 'unplanned'

export interface ReviewTeamOut {
  id: string
  name: string
  committed_met: number
  committed_total: number
  planned: number | null
  actual: number | null
  predictability: number | null
  features_done: number
  features_total: number
}

export interface ReviewDependencyOut {
  waiting: string
  provider: string
  needed_iteration: number | null
  planned_iteration: number | null
  state: DependencyState
  state_label: string
}

export type RetroColumn = 'keep' | 'stop' | 'start'

export interface IncrementRetroItemOut {
  id: string
  column: RetroColumn
  text: string
  author: string | null
  can_delete: boolean
}

export interface ReviewOut {
  increment_id: string
  increment: string
  closed_at: string
  closed_by: string | null
  demo_day: string | null
  frozen: boolean
  teams: ReviewTeamOut[]
  carried: { id: string; name: string }[]
  risks: { key: RiskClass; label: string; count: number; occurred: number }[]
  dependencies: ReviewDependencyOut[] | null
  retro: IncrementRetroItemOut[]
  conclusion: string | null
  can_edit: boolean
  can_add_retro: boolean
}

const incQuery = (incrementId?: string | null) => (incrementId ? `?increment_id=${encodeURIComponent(incrementId)}` : '')

export const agileApi = {
  scale: {
    get: (projectId: string, incrementId?: string | null) => request<ScaleOut>(`/projects/${projectId}/scale${incQuery(incrementId)}`),
    set: (projectId: string, body: ScaleIn) => request<ScaleOut>(`/projects/${projectId}/scale`, send('PUT', body)),
    planIncrement: (projectId: string) => request<ScaleOut>(`/projects/${projectId}/scale/increments`, send('POST')),
    team: (projectId: string, childId: string, incrementId?: string | null) =>
      request<TeamLoadOut>(`/projects/${projectId}/scale/teams/${childId}${incQuery(incrementId)}`),
    setCadence: (projectId: string, childId: string, excluded: boolean) =>
      request<ScaleOut>(`/projects/${projectId}/scale/teams/${childId}`, send('PUT', { excluded })),
    realign: (projectId: string, childId: string, sprintIds: string[], incrementId?: string | null) =>
      request<TeamLoadOut>(`/projects/${projectId}/scale/teams/${childId}/realign${incQuery(incrementId)}`, send('POST', { sprint_ids: sprintIds })),
    content: (projectId: string, incrementId?: string | null) => request<ContentOut>(`/projects/${projectId}/scale/content${incQuery(incrementId)}`),
    createFeature: (projectId: string, body: FeatureIn) => request<ContentOut>(`/projects/${projectId}/scale/features`, send('POST', body)),
    feature: (featureId: string) => request<FeatureDetailOut>(`/features/${featureId}`),
    patchFeature: (featureId: string, body: FeaturePatch) => request<ContentOut>(`/features/${featureId}`, send('PATCH', body)),
    deleteFeature: (featureId: string) => request<ContentOut>(`/features/${featureId}`, send('DELETE')),
    addObjective: (projectId: string, incrementId: string, body: ObjectiveIn) =>
      request<ContentOut>(`/projects/${projectId}/scale/increments/${incrementId}/objectives`, send('POST', body)),
    patchObjective: (objectiveId: string, body: ObjectivePatch) => request<ContentOut>(`/objectives/${objectiveId}`, send('PATCH', body)),
    deleteObjective: (objectiveId: string) => request<ContentOut>(`/objectives/${objectiveId}`, send('DELETE')),
    close: (projectId: string, incrementId: string) => request<ContentOut>(`/projects/${projectId}/scale/increments/${incrementId}/close`, send('POST')),
    demo: (projectId: string, incrementId: string, day: string | null) =>
      request<ContentOut>(`/projects/${projectId}/scale/increments/${incrementId}/demo`, send('PUT', { day })),
    risks: (projectId: string) => request<ProgramRisksOut>(`/projects/${projectId}/scale/risks`),
    priority: (projectId: string, incrementId?: string | null) => request<PriorityOut>(`/projects/${projectId}/scale/priority${incQuery(incrementId)}`),
    review: (projectId: string, incrementId: string) => request<ReviewOut>(`/projects/${projectId}/scale/increments/${incrementId}/review`),
    conclude: (projectId: string, incrementId: string, conclusion: string | null) =>
      request<ReviewOut>(`/projects/${projectId}/scale/increments/${incrementId}/review`, send('PUT', { conclusion })),
    addRetro: (projectId: string, incrementId: string, body: { column: RetroColumn; text: string }) =>
      request<ReviewOut>(`/projects/${projectId}/scale/increments/${incrementId}/retro`, send('POST', body)),
    deleteRetro: (itemId: string) => request<ReviewOut>(`/increment-retro/${itemId}`, send('DELETE')),
  },
  agile: {
    get: (projectId: string) => request<AgileData>(`/projects/${projectId}/agile`),
    definitions: (projectId: string, body: { dor: AgileCriterion[]; dod: AgileCriterion[] }) =>
      request<AgileData>(`/projects/${projectId}/agile/definitions`, send('PUT', body)),
    addSprint: (projectId: string, body: { kind: SprintKind; name?: string; goal?: string; notes?: string; start_date: string; end_date: string }) =>
      request<AgileData>(`/projects/${projectId}/sprints`, send('POST', body)),
    patchSprint: (id: string, body: Partial<Pick<SprintItem, 'name' | 'goal' | 'notes' | 'start_date' | 'end_date' | 'status' | 'retro_summary'>> & { carry_to?: string | null }) =>
      request<AgileData>(`/sprints/${id}`, send('PATCH', body)),
    deleteSprint: (id: string) => request<AgileData>(`/sprints/${id}`, send('DELETE')),
    addStory: (projectId: string, body: { title: string; points?: number | null; description?: string; kind?: StoryKind; due_date?: string | null }) =>
      request<AgileData>(`/projects/${projectId}/stories`, send('POST', body)),
    patchStory: (id: string, body: StoryPatch) => request<AgileData>(`/stories/${id}`, send('PATCH', body)),
    deleteStory: (id: string) => request<AgileData>(`/stories/${id}`, send('DELETE')),
    backlogImportPreview: (projectId: string, file: File) => {
      const body = new FormData()
      body.append('file', file)
      return request<BacklogPreview>(`/projects/${projectId}/backlog/import/preview`, { method: 'POST', body })
    },
    backlogImport: (projectId: string, file: File, dryRun = false) => {
      const body = new FormData()
      body.append('file', file)
      if (dryRun) body.append('dry_run', 'true')
      return request<BacklogImportResult>(`/projects/${projectId}/backlog/import`, { method: 'POST', body })
    },
    order: (projectId: string, ids: string[]) => request<AgileData>(`/projects/${projectId}/backlog/order`, send('PUT', { ids })),
    sprintMetrics: (id: string) => request<SprintMetrics>(`/sprints/${id}/metrics`),
    planning: (sprintId: string) => request<SprintPlanning>(`/sprints/${sprintId}/planning`),
    setProductOwner: (sprintId: string, userId: string | null) =>
      request<SprintPlanning>(`/sprints/${sprintId}/product-owner`, send('PUT', { user_id: userId })),
    setCapacity: (sprintId: string, userId: string, hours: number | null) =>
      request<SprintPlanning>(`/sprints/${sprintId}/capacity`, send('PUT', { user_id: userId, hours })),
    metrics: (projectId: string) => request<ProjectMetrics>(`/projects/${projectId}/agile/metrics`),
    retro: (sprintId: string) => request<RetroEntry[]>(`/sprints/${sprintId}/retro`),
    addRetro: (sprintId: string, column: RetroEntry['column'], text: string) =>
      request<RetroEntry[]>(`/sprints/${sprintId}/retro`, send('POST', { column, text })),
    voteRetro: (id: string) => request<RetroEntry[]>(`/retro/${id}/vote`, send('POST')),
    deleteRetro: (id: string) => request<RetroEntry[]>(`/retro/${id}`, send('DELETE')),
    poker: (projectId: string) => request<PokerState | null>(`/projects/${projectId}/poker`),
    startPoker: (storyId: string) => request<PokerState>(`/stories/${storyId}/poker`, send('POST')),
    vote: (roundId: string, value: number) => request<PokerState>(`/poker/${roundId}/vote`, send('POST', { value })),
    reveal: (roundId: string) => request<PokerState>(`/poker/${roundId}/reveal`, send('POST')),
    restart: (roundId: string) => request<PokerState>(`/poker/${roundId}/restart`, send('POST')),
    accept: (roundId: string, value: number) => request<AgileData>(`/poker/${roundId}/accept`, send('POST', { value })),
  },
  code: {
    admin: () => request<CodeAdmin>('/admin/code-link'),
    setEnabled: (enabled: boolean) => request<CodeAdmin>('/admin/code-link', send('PUT', { enabled })),
    addRepo: (body: { kind: CodeKind; name?: string; url: string; token?: string; allow_private?: boolean }) => request<CodeAdmin>('/admin/code-repos', send('POST', body)),
    updateRepo: (id: string, body: { name?: string; url?: string; token?: string; allow_private?: boolean; active?: boolean }) => request<CodeAdmin>(`/admin/code-repos/${id}`, send('PATCH', body)),
    removeRepo: (id: string) => request<CodeAdmin>(`/admin/code-repos/${id}`, send('DELETE')),
    testRepo: (id: string) => request<{ ok: boolean; message: string }>(`/admin/code-repos/${id}/test`, send('POST')),
    project: (projectId: string) => request<ProjectCode>(`/projects/${projectId}/code`),
    link: (projectId: string, repoId: string | null) => request<ProjectCode>(`/projects/${projectId}/code`, send('PUT', { repo_id: repoId })),
    sync: (projectId: string) => request<ProjectCode>(`/projects/${projectId}/code/sync`, send('POST')),
    task: (taskId: string) => request<TaskCode>(`/tasks/${taskId}/code`),
  },
  analysis: {
    flow: (projectId: string) => request<KanbanFlow>(`/projects/${projectId}/flow`),
    v: (projectId: string) => request<VMetrics>(`/projects/${projectId}/v-metrics`),
  },
  items: {
    list: (projectId: string, holder: { story_id?: string; task_id?: string; sprint_id?: string }) =>
      request<TaskLine[]>(`/projects/${projectId}/work-items?${new URLSearchParams(holder as Record<string, string>)}`),
    create: (projectId: string, body: { story_id?: string; task_id?: string; parent_id?: string; lines: { title: string; depth?: number }[] }) =>
      request<TaskLine[]>(`/projects/${projectId}/work-items`, send('POST', body)),
    patch: (id: string, body: TaskLinePatch) => request<TaskLine[]>(`/work-items/${id}`, send('PATCH', body)),
    remove: (id: string) => request<TaskLine[]>(`/work-items/${id}`, send('DELETE')),
    epics: (projectId: string) => request<Epic[]>(`/projects/${projectId}/epics`),
    addEpic: (projectId: string, name: string) => request<Epic[]>(`/projects/${projectId}/epics`, send('POST', { name })),
    patchEpic: (id: string, body: Partial<Pick<Epic, 'name' | 'description' | 'done' | 'rank' | 'release_id'>>) => request<Epic[]>(`/epics/${id}`, send('PATCH', body)),
    removeEpic: (id: string) => request<Epic[]>(`/epics/${id}`, send('DELETE')),
  },
}
