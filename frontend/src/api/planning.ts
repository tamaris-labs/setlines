// Types et appels du domaine « planning » (A3.2, mêmes domaines que le serveur).
import type { SprintKind, SprintStatus } from './agile'
import { OWN_REASON, ifMatch, request, send } from './client'
import type { Access, BatchBefore, BatchOut, NamedRef } from './core'
import type { PlanSettings, Preproject } from './portfolio'
import type { NewProject, Project, Template, Weather } from './projects'

export type PlanConfidence = 'committed' | 'planned' | 'envisaged'

/** Un projet à la date de comparaison (bilan, lot CN) */
export interface PlanThen {
  weather: Weather
  progress: number
  start_date: string | null
  end_date: string | null
  budget_planned: number | null
}

export interface PlanView {
  plan: PlanSettings
  today: string
  projects: Project[]
  details: Record<string, { confidence: PlanConfidence; budget_by_year: Record<string, number> | null; then?: PlanThen | null }>
  preprojects: Preproject[]
  /** Projets confidentiels du plan, non lisibles : comptés dans le total seulement */
  confidential?: { count: number; budget_by_year: Record<string, number>; budget_planned?: number } | null
  can_configure: boolean
  compare_at?: string | null
  compare_dates?: string[]
}

export type MilestoneKind = 'internal' | 'contractual' | 'regulatory'

export type TaskKind = 'phase' | 'task' | 'milestone'

export interface PlanTask {
  id: string
  /** Code lisible (0.8.4) : « P-12 », « T-4 »… ; aucun pour un objet masqué */
  code?: string | null
  /** Concurrence (B-17) : renvoyée avec une modification, 409 si la tâche a changé depuis */
  version?: number
  parent_id: string | null
  kind: TaskKind
  name: string
  start_date: string
  end_date: string
  progress: number
  done: boolean
  milestone_kind: MilestoneKind | null
  due_date: string | null
  vendor: boolean
  /** Intervention exceptionnelle (1.1.8) : jours calendaires, charge hors capacité */
  exceptional?: boolean
  /** Faux : tâche à échéance seule (1.2.0) ; `start_date` vaut alors `end_date` */
  has_start?: boolean
  company_id: string | null
  sort_order: number
  protected: boolean
  owner?: string | null
  team_id?: string | null
  /** Texte libre sous le titre (0.1.14) */
  description?: string | null
  /** Charge prévue en jours/homme (D4) */
  effort?: number | null
  board_column?: string | null
  assignee_id?: string | null
  /** Étiquettes de l'organisation (lot CH) */
  labels?: string[]
  /** Risques ouverts qui menacent l'élément (absent pour qui ne voit pas les risques) */
  open_risks?: number | null
  /** Dates de la référence figée au lancement (N17) : barre fantôme du Gantt */
  ref_start?: string | null
  ref_end?: string | null
  /** Début et fin réels (0.4.0) ; vides tant que non saisis */
  actual_start?: string | null
  actual_end?: string | null
  /** Compétence demandée (0.4.3) */
  skill_id?: string | null
  /** Personnes de la tâche et leur pourcentage (0.4.2), seulement à partir de deux */
  assignments?: AssignmentOut[]
}

/** Une personne de la tâche et la part de son temps qu'elle y passe (0.4.2) */
export interface AssignmentOut {
  user_id: string
  allocation_pct: number
}

export type BoardStage = 'todo' | 'doing' | 'done'

export interface BoardColumn {
  key: string
  label: string
  stage: BoardStage
  /** Limite d'en-cours (Kanban) */
  limit?: number | null
}

/** Types de lien de MS Project (0.4.0) ; l’écran les écrit FD, DD, FF, DF */
export type LinkType = 'FS' | 'SS' | 'FF' | 'SF'

export interface PlanDependency {
  id: string
  predecessor_id: string
  successor_id: string
  /** Décalage en jours ouvrés, négatif pour une avance (0.4.0) */
  lag_days: number
  /** Fin-début (FS, par défaut), début-début (SS), fin-fin (FF), début-fin (SF) */
  link_type: LinkType
}

export interface Plan {
  project_id: string
  project_name: string
  has_plan: boolean
  start_date: string | null
  end_date: string | null
  progress: number
  tasks: PlanTask[]
  dependencies: PlanDependency[]
  access: Access
  board_columns: BoardColumn[]
  sprints: { id: string; kind: SprintKind; code?: string | null; name: string; start_date: string; end_date: string; status: SprintStatus }[]
  teams: NamedRef[]
  companies: NamedRef[]
  /** Personnes affectées aux tâches montrées */
  people?: { id: string; name: string }[]
  /** Équipes que la personne dirige → leurs membres : elle y affecte les tâches (D3) */
  assignable?: Record<string, { id: string; name: string }[]>
  /** Qui peut faire avancer une tâche : à qui un contributeur confie la sienne (0.2.1) */
  colleagues?: { id: string; name: string }[]
  /** Réponse partielle d'un enregistrement (0.1.16) : seuls les éléments changés (`mergePlan`) */
  partial?: boolean
}

export interface PlanChanges {
  updates: { id: string; version?: number; name?: string; description?: string; start_date?: string; end_date?: string; progress?: number; board_column?: string; assignee_id?: string; unassign?: boolean; labels?: string[]; effort?: number; actual_start?: string | null; actual_end?: string | null; assignments?: AssignmentOut[]; skill_id?: string | null; exceptional?: boolean; has_start?: boolean }[]
  add_dependencies: { predecessor_id: string; successor_id: string; link_type?: LinkType; lag_days?: number }[]
  remove_dependencies: string[]
  label?: string
  /** Motif d'un écart à la référence d'un projet lancé (rc.27) */
  reason?: string
}

export interface NewPlanItem {
  name: string
  kind: TaskKind
  parent_id?: string | null
  /** Absente pour une tâche à échéance seule (1.2.0) : `end_date` est alors son échéance */
  start_date?: string
  end_date?: string
  milestone_kind?: MilestoneKind
  /** Colonne du Kanban où créer la carte */
  board_column?: string
}

export type ImportField =
  | 'id'
  | 'level'
  | 'name'
  | 'start'
  | 'end'
  | 'duration'
  | 'progress'
  | 'milestone'
  | 'predecessors'
  | 'team'
  | 'owner'
  | 'actual_start'
  | 'actual_end'

export interface ImportPreview {
  filename: string
  sheet: string | null
  headers: string[]
  rows: string[][]
  row_count: number
  mapping: Partial<Record<ImportField, number>>
  fields: { key: ImportField; label: string; required: boolean }[]
  /** Outil d'origine reconnu à ses en-têtes (export CSV), vide pour un fichier ordinaire */
  source?: 'jira' | 'redmine' | 'openproject' | null
}

export interface ImportTarget {
  project_id?: string
  project?: Omit<NewProject, 'start_date' | 'end_date'>
}

export interface ImportResult {
  /** Absent d'un rapport à blanc : rien n'est écrit */
  project_id?: string | null
  project_name: string
  created: boolean
  /** Rapport à blanc : mêmes comptes que l'import, rien d'écrit */
  dry_run?: boolean
  imported: number
  phases: number
  milestones: number
  rejected: { row: number; reason: string }[]
  corrected: { row: number; note: string }[]
}

/** Calendrier ouvré de l'organisation (0.3.1, P15) : un seul, pour tout le planning */
export interface WorkCalendarOut {
  region: 'metropole' | 'alsace-moselle'
  /** Jours non travaillés réglés par l'organisation (AAAA-MM-JJ), en plus des fériés */
  days_off: string[]
  /** Fériés de la région sur quelques années */
  holidays: string[]
}

/** Modèle de planning de l'organisation (0.3.1, A3) : un projet enregistré comme modèle */
export interface PlanTemplateOut {
  id: string
  name: string
  description: string | null
  method: string
  weeks: number
  tasks: number
  milestones: number
  author: string | null
  created_at: string
  can_delete: boolean
}

/** Gantt multi-projets (0.4.1) : élément d'un projet, tel que la vue le dessine */
export interface MultiItem {
  id: string
  code?: string | null
  project_id: string
  parent_id: string | null
  kind: 'phase' | 'task' | 'milestone'
  name: string
  start_date: string
  end_date: string
  progress: number
  done: boolean
}

export interface MultiProject {
  id: string
  code?: string | null
  name: string
  parent_id: string | null
  kind: 'project' | 'program' | 'subproject'
  method: Project['method']
  weather: Weather | null
  start_date: string | null
  end_date: string | null
  progress: number
  has_plan: boolean
  open: boolean
  can_edit: boolean
}

/** Gantt multi-projets (0.4.1), en lecture : projets lus, phases et jalons, liens fin → début */
export interface MultiPlan {
  start: string
  end: string
  projects: MultiProject[]
  items: MultiItem[]
  links: { predecessor_id: string; successor_id: string }[]
}

export const planningApi = {
  /** Gantt multi-projets (0.4.1) : `open`, les projets dépliés (leurs tâches) */
  multi: (params: { portfolio_id?: string; program_id?: string; start?: string; end?: string; open?: string[] } = {}) => {
    const q = new URLSearchParams()
    for (const [k, v] of Object.entries(params)) for (const one of Array.isArray(v) ? v : v ? [v] : []) q.append(k, one)
    const s = q.toString()
    return request<MultiPlan>(`/planning/multi${s ? `?${s}` : ''}`)
  },
  templates: () => request<Template[]>('/templates'),
  workCalendar: {
    get: () => request<WorkCalendarOut>('/work-calendar'),
    set: (body: { region: WorkCalendarOut['region']; days_off: string[] }) =>
      request<WorkCalendarOut>('/admin/work-calendar', send('PUT', body)),
  },
  planTemplates: {
    list: () => request<PlanTemplateOut[]>('/plan-templates'),
    save: (projectId: string, body: { name: string; description?: string | null }) =>
      request<PlanTemplateOut>(`/projects/${projectId}/plan-template`, send('POST', body)),
    remove: (id: string) => request<void>(`/plan-templates/${id}`, send('DELETE')),
  },
  imports: {
    exampleUrl: '/api/import/example.xlsx',
    preview: (file: File) => {
      const body = new FormData()
      body.append('file', file)
      return request<ImportPreview>('/import/preview', { method: 'POST', body })
    },
    run: (file: File, mapping: ImportPreview['mapping'], target: ImportTarget, dryRun = false) => {
      const body = new FormData()
      body.append('file', file)
      body.append('mapping', JSON.stringify(mapping))
      body.append('target', JSON.stringify(target))
      if (dryRun) body.append('dry_run', 'true')
      return request<ImportResult>('/import', { method: 'POST', body })
    },
  },
  plan: {
    get: (projectId: string) => request<Plan>(`/projects/${projectId}/plan`),
    /** Classeur Excel du planning, produit et tracé par le serveur (lot EF) */
    xlsx: (projectId: string) => request<Blob>(`/projects/${projectId}/plan.xlsx`, {}, 'blob'),
    /** MS Project (XML, 0.4.0) : ce que la personne lit du planning, sans montants */
    xml: (projectId: string) => request<Blob>(`/projects/${projectId}/plan.xml`, {}, 'blob'),
    /** `partial` (Gantt, 0.1.16) : le serveur ne renvoie que les éléments changés, à fusionner (`mergePlan`) */
    apply: (projectId: string, changes: PlanChanges, partial = false) =>
      request<Plan>(`/projects/${projectId}/plan${partial ? '?partial=true' : ''}`, { ...send('POST', changes), headers: { [OWN_REASON]: '1' } }),
    /** Une même action sur plusieurs tâches (actions groupées, 0.8.0), chacune avec ses droits */
    batch: (body: TaskBatch) => request<BatchOut>('/tasks/batch', send('POST', body)),
    add: (projectId: string, item: NewPlanItem) =>
      request<Plan>(`/projects/${projectId}/tasks`, send('POST', item)),
    remove: (taskId: string) => request<Plan>(`/tasks/${taskId}`, send('DELETE')),
    move: (taskId: string, parentId: string | null, beforeId: string | null, version?: number) =>
      request<Plan>(`/tasks/${taskId}/move`, ifMatch(send('POST', { parent_id: parentId, before_id: beforeId }), version)),
    toSubtask: (taskId: string, targetId: string) => request<Plan>(`/tasks/${taskId}/to-subtask`, send('POST', { target_id: targetId })),
    board: (projectId: string, columns: BoardColumn[]) =>
      request<Plan>(`/projects/${projectId}/board`, send('PUT', { columns })),
  },
}

/** Action groupée sur des tâches (0.8.0) ; `restore` rejoue les valeurs d'avant (« Annuler ») */
export type TaskBatch = { ids: string[]; reason?: string } & (
  | { action: 'progress'; progress: number }
  | { action: 'assign'; assignee_id?: string; unassign?: boolean }
  | { action: 'shift'; days: number }
  | { action: 'trash' }
  | { action: 'restore'; values: Record<string, BatchBefore> }
)
