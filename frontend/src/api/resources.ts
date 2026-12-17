// Types et appels du domaine « resources » (A3.2, mêmes domaines que le serveur).
import type { PersonLoad } from './agile'
import { request, send } from './client'
import type { Weather } from './projects'

/** Équipes (0.1.8) : une ligne de la liste */
export interface TeamRow {
  id: string
  name: string
  org_unit: string | null
  members: number
  is_member: boolean
  is_lead: boolean
  load: number | null
  capacity: number | null
  late: number
  due_soon: number
}

export interface TeamAbsence {
  id: string
  user_id: string
  name: string
  start_date: string
  end_date: string
  half_day: boolean
}

export interface TeamTask {
  id: string
  title: string
  project_id: string
  project: string
  start: string
  due: string
  progress: number
  late: boolean
  /** Personne qui porte la tâche, pour les membres de l'équipe seulement */
  person: string | null
  to_team: boolean
  remaining: number | null
  labels: string[]
  stage: string | null
  can_update: boolean
  link: string
}

/** Qui sollicite les équipes (0.1.8) : plan d'arbitrage sur 6 mois, projets lisibles seulement */
export interface DemandProject {
  id: string
  code?: string | null
  name: string
  days: number
  cost: number | null
}

export interface TeamDemand {
  start: string
  months: number
  /** Directions qui portent les projets, la plus demandeuse d'abord ; id null : sans direction */
  units: { id: string | null; name: string }[]
  teams: {
    id: string
    name: string
    org_unit: string | null
    /** Équipe de la personne : membre, ou rattachée à une direction où elle a un rôle */
    mine: boolean
    days: number
    cost: number | null
    cells: { unit_id: string | null; days: number; cost: number | null; projects: DemandProject[] }[]
  }[]
  show_amounts: boolean
}

export interface ProjectTeamDemand {
  start: string
  months: number
  teams: { team_id: string; name: string; org_unit: string | null; days: number; cost: number | null }[]
  days: number
  cost: number | null
  /** Coût interne réalisé (temps saisis valorisés) ; null sans montants */
  spent: number | null
}

export interface MonthLoad {
  month: string
  load: number
  capacity: number
  /** Ce qui compose le mois (E10), au plan de charge par personne : « tâche · projet » */
  items?: { label: string; days: number }[]
}

export interface TeamDetail {
  id: string
  name: string
  org_unit: string | null
  is_member: boolean
  is_lead: boolean
  can_manage: boolean
  can_see_people: boolean
  can_export_people: boolean
  can_set_lead: boolean
  can_arbitrate: boolean
  members: { user_id: string; name: string; lead: boolean; allocation_pct?: number }[]
  absences: TeamAbsence[]
  tasks: TeamTask[]
  months: { month: string; load: number; capacity: number }[]
  weeks: { week: string; count: number }[]
  time_half_days: number | null
  projects: { id: string; name: string; weather: Weather }[]
  /** Toute l'équipe pour son responsable, sa ligne pour un membre, vide pour un pilote */
  people: PersonLoad[]
  /** Tâches confiées à l'équipe sans personne (D5) : leur charge, à répartir ; responsable seul */
  pool?: MonthLoad[]
  /** Stories des sprints de l'équipe sans porteur (N19), à répartir aussi ; responsable seul */
  pool_stories?: MonthLoad[]
  can_set_allocation: boolean
}

/** Type d'un temps (1.1.8) : un jour non travaillé en exige un autre que `normal` */
export type TimeKind = 'normal' | 'on_call' | 'overtime' | 'intervention'
export type ExceptionalKind = Exclude<TimeKind, 'normal'>

export interface TaskTime {
  task_id: string
  spent_days: number
  my_days: number
  planned_days: number | null
  progress: number
  required: boolean
  can_log: boolean
  mine: { day: string; half_days: number; remaining_half_days: number | null; comment: string | null; billable?: boolean; kind?: TimeKind }[]
  people: { name: string; days: number }[] | null
  /** Projet client (lot PB) : le temps est proposé facturable */
  client_project?: boolean
  /** Temps validés (0.4.3) : lundis de mes semaines envoyées ou validées sur ce projet */
  locked_weeks?: string[]
  /** Jours non travaillés des deux dernières semaines : la saisie exige un type (1.1.8) */
  off_days?: string[]
  kinds?: ExceptionalKind[]
}

export interface TimeWeekRow {
  task_id: string
  task: string
  task_code?: string | null
  project_id: string
  project: string
  project_code?: string | null
  required: boolean
  cells: Record<string, number>
  /** Projet à temps validés et semaine envoyée ou validée : la ligne ne change plus (0.4.3) */
  validation?: boolean
  locked?: boolean
  /** Ce que mes affectations prévoient (préremplissage, 0.4.3) */
  planned?: Record<string, number>
  /** Type des temps exceptionnels (1.1.8), date → type */
  kinds?: Record<string, ExceptionalKind>
}

/** État de ma semaine sur un projet à temps validés (0.4.3) */
export type WeekStatus = 'draft' | 'submitted' | 'approved' | 'returned'
export interface WeekState {
  project_id: string
  project: string
  project_code?: string | null
  status: WeekStatus
  reason?: string | null
}

export interface TimeWeek {
  days: string[]
  rows: TimeWeekRow[]
  missing: string[]
  totals: Record<string, number>
  weeks?: WeekState[]
  /** Jours repliés sous « Week-end » (1.1.8) */
  weekend?: string[]
  /** Jours non travaillés de l'organisation : leur saisie exige un type (1.1.8) */
  off_days?: string[]
  /** Types permis un jour non travaillé : l'intervention seule pour un prestataire */
  kinds?: ExceptionalKind[]
}

/** Semaine envoyée, à valider par le responsable du projet (0.4.3) */
export interface Approval {
  id: string
  project_id: string
  project: string
  project_code?: string | null
  person: string
  week: string
  days: number
  lines: { task: string; task_code?: string | null; cells: Record<string, number> }[]
  submitted_at?: string | null
  /** Semaine du valideur lui-même (0.5.0) : permise, signalée */
  own?: boolean
}

/** Semaine passée non envoyée sur un projet que l'on peut modifier (0.6.1) : les noms, seulement ici */
export interface MissingWeek {
  project_id: string
  project: string
  project_code?: string | null
  week: string
  people: string[]
}

export interface Approvals {
  items: Approval[]
  missing?: MissingWeek[]
}

/** Compétences (0.4.3) */
export interface SkillRow {
  id: string
  name: string
  domain?: string | null
  people: number
  tasks: number
}
export interface Skills {
  skills: SkillRow[]
  domains: string[]
  can_manage: boolean
  can_read_capacity: boolean
}
export interface StarterList {
  sector: 'public' | 'private'
  domains: { domain: string; skills: { name: string; exists: boolean }[] }[]
}
export interface PersonSkills {
  user_id: string
  name: string
  items: { skill_id: string; name: string; domain?: string | null; level?: number | null }[]
  can_edit: boolean
}
export interface SkillMonths {
  skill_id: string
  name: string
  domain?: string | null
  /** Vide sous trois personnes : comptée au domaine seulement (0.5.0) */
  capacity: number[] | null
  need: number[]
  people: number
}
export interface SkillCapacity {
  months: string[]
  domains: { domain?: string | null; capacity: number[] | null; need: number[]; skills: SkillMonths[] }[]
  tasks_with_skill: number
}

/** Import des absences (0.4.3, Pro) */
/** Flux iCal des absences, relu chaque nuit */
export interface AbsenceFeed {
  url?: string | null
  read_at?: string | null
  status?: string | null
}
export type ImportStatus = 'new' | 'update' | 'same' | 'unknown' | 'manual' | 'invalid' | 'removed' | 'cancelled' | 'taken'
export interface AbsenceImport {
  rows: { line: number; email?: string | null; name?: string | null; start?: string | null; end?: string | null; half_day: boolean; status: ImportStatus }[]
  added: number
  updated: number
  skipped: number
  applied: boolean
  removed?: number
}

export interface ProjectTime {
  rows: { task_id: string; task: string; task_code?: string | null; planned_days: number | null; spent_days: number; progress: number; cost: number | null; exceptional_days?: number }[]
  spent_days: number
  by_team: { team: string; days: number }[]
  cost: number | null
  unrated_days: number | null
  vendor_days: number
  required: boolean
  /** Temps facturable (lot PB) */
  billable_days?: number
  /** Dont temps exceptionnel (1.1.8), et par type */
  exceptional_days?: number
  by_kind?: Partial<Record<ExceptionalKind, number>>
  /** Projet à temps validés (0.5.0) : jours non encore validés, qui ne coûtent pas encore */
  pending_days?: number | null
  /** Semaines validées par la personne qui les a saisies (0.5.0) : signalées */
  self_approved?: { person: string; week: string }[]
}

export interface Rates {
  rates: { id: string; team_id: string; team: string; amount: number; valid_from: string; updated_by: string | null }[]
  teams: { id: string; name: string }[]
}

/** Charge d'une semaine (0.4.2) : affectée à la personne et sa capacité, en jours/homme */
export interface WeekLoad {
  week: string
  load: number
  capacity: number
  /** Dont exceptionnel (1.1.8) : hors capacité, jamais dans la surcharge */
  exceptional?: number
}

/** Charge d'une personne semaine par semaine, tous projets confondus (0.4.2) */
export interface PersonWeeks {
  user_id: string
  name: string
  work_pct: number
  work_days?: string | null
  weeks: WeekLoad[]
  peak_pct: number | null
  over_weeks: number
  teams?: string[]
}

/** Charge d'un projet de la personne ; `project_id` vide : « Autres engagements », sans nom */
export interface ProjectWeeks {
  project_id: string | null
  code?: string | null
  name: string
  weeks: number[]
}

export interface PersonDetail extends PersonWeeks {
  projects: ProjectWeeks[]
  can_set_calendar?: boolean
  /** Quotité propre à la personne ; vide : celle de ses équipes */
  own_pct?: number | null
}

export interface LoadTeamRef {
  id: string
  name: string
}

/** Personnes dont on voit la charge (0.4.2) : les surcharges d'abord */
export interface LoadPeople {
  threshold: number
  people: PersonWeeks[]
  teams: LoadTeamRef[]
  /** « all » pour le PMO, sinon ses équipes et ses projets */
  scope: string
}

/** Les trois chiffres d'un mois pour une équipe (P9, 0.4.2) */
export interface MonthFigures {
  month: string
  requested: number
  arbitrated: number
  /** Vide sous trois membres : il reconnaîtrait la personne */
  assigned: number | null
  capacity: number
}

export interface TeamFigures {
  id: string
  name: string
  months: MonthFigures[]
}

export interface LoadAlertOut {
  load_alert_pct: number
}

export interface PersonCalendarIn {
  work_pct?: number | null
  work_days?: string | null
}

export const resourcesApi = {
  teams: {
    list: () => request<TeamRow[]>('/teams'),
    get: (id: string) => request<TeamDetail>(`/teams/${id}`),
    candidates: (id: string) => request<{ people: { user_id: string; name: string }[] }>(`/teams/${id}/candidates`),
    addMember: (id: string, userId: string) => request<void>(`/teams/${id}/members`, send('POST', { user_id: userId })),
    removeMember: (id: string, userId: string) => request<void>(`/teams/${id}/members/${userId}`, send('DELETE')),
    setLead: (id: string, userId: string, lead: boolean) => request<void>(`/teams/${id}/members/${userId}`, send('PUT', { lead })),
    setAllocation: (id: string, userId: string, pct: number) => request<void>(`/teams/${id}/members/${userId}/allocation`, send('PUT', { allocation_pct: pct })),
    addAbsence: (body: { user_id?: string | null; start_date: string; end_date: string; half_day?: boolean }) => request<TeamAbsence>('/absences', send('POST', body)),
    removeAbsence: (id: string) => request<void>(`/absences/${id}`, send('DELETE')),
    xlsx: (id: string, query: string) => request<Blob>(`/teams/${id}/work.xlsx${query}`, {}, 'blob'),
    /** Qui sollicite les équipes : jours (et coût interne si montants visibles) par direction du projet */
    demand: () => request<TeamDemand>('/teams/demand'),
    forProject: (projectId: string) => request<ProjectTeamDemand>(`/projects/${projectId}/team-demand`),
  },
  load: {
    people: (weeks?: number, team?: string | null) => {
      const q = new URLSearchParams()
      if (weeks) q.set('weeks', String(weeks))
      if (team) q.set('team', team)
      const s = q.toString()
      return request<LoadPeople>(`/load/people${s ? `?${s}` : ''}`)
    },
    person: (userId: string, weeks?: number) => request<PersonDetail>(`/load/people/${userId}${weeks ? `?weeks=${weeks}` : ''}`),
    me: (weeks?: number) => request<PersonWeeks>(`/load/me${weeks ? `?weeks=${weeks}` : ''}`),
    teams: () => request<TeamFigures[]>('/load/teams'),
    setCalendar: (userId: string, body: PersonCalendarIn) => request<void>(`/load/people/${userId}/calendar`, send('PUT', body)),
    alert: () => request<LoadAlertOut>('/admin/load-alert'),
    setAlert: (pct: number) => request<LoadAlertOut>('/admin/load-alert', send('PUT', { load_alert_pct: pct })),
  },
  time: {
    task: (taskId: string) => request<TaskTime>(`/tasks/${taskId}/time`),
    /** Saisir, corriger ou effacer (0) une journée ; reste à faire en demi-journées, facultatif */
    log: (body: { task_id: string; day: string; half_days: number; remaining_half_days?: number | null; comment?: string | null; billable?: boolean | null; kind?: TimeKind | null }) =>
      request<TaskTime>('/time', send('PUT', body)),
    week: (start?: string) => request<TimeWeek>(start ? `/me/time?start=${start}` : '/me/time'),
    project: (projectId: string) => request<ProjectTime>(`/projects/${projectId}/time`),
    /** Temps du projet en CSV, pour la facturation (lot PB) */
    csvUrl: (projectId: string, billable = false) => `/api/projects/${projectId}/time.csv${billable ? '?billable=true' : ''}`,
    rates: () => request<Rates>('/admin/rates'),
    addRate: (body: { team_id: string; amount: number; valid_from: string }) => request<Rates>('/admin/rates', send('POST', body)),
    removeRate: (id: string) => request<Rates>(`/admin/rates/${id}`, send('DELETE')),
    /** Envoyer ma semaine aux responsables des projets à temps validés (0.4.3) */
    submit: (start: string) => request<{ sent: string[]; missing?: string[] }>('/me/time/submit', send('POST', { start })),
    /** Remplir les cases vides depuis mes affectations */
    prefill: (start: string) => request<{ filled: number }>('/me/time/prefill', send('POST', { start })),
    approvals: () => request<Approvals>('/time/approvals'),
    decide: (id: string, decision: 'approve' | 'return', reason?: string) =>
      request<Approvals>(`/time/approvals/${id}`, send('POST', { decision, reason })),
  },
  skills: {
    list: () => request<Skills>('/skills'),
    add: (body: { name: string; domain?: string | null }) => request<Skills>('/skills', send('POST', body)),
    edit: (id: string, body: { name: string; domain?: string | null }) => request<Skills>(`/skills/${id}`, send('PATCH', body)),
    remove: (id: string) => request<Skills>(`/skills/${id}`, send('DELETE')),
    starter: (sector?: string) => request<StarterList>(`/skills/starter${sector ? `?sector=${sector}` : ''}`),
    loadStarter: (sector: string, domains: string[]) => request<Skills>('/skills/starter', send('POST', { sector, domains })),
    person: (userId: string) => request<PersonSkills>(`/people/${userId}/skills`),
    setPerson: (userId: string, items: { skill_id: string; level?: number | null }[]) =>
      request<PersonSkills>(`/people/${userId}/skills`, send('PUT', { items })),
    capacity: (months?: number) => request<SkillCapacity>(`/skills/capacity${months ? `?months=${months}` : ''}`),
  },
  absences: {
    preview: (format: 'csv' | 'ical', content: string) => request<AbsenceImport>('/absences/import/preview', send('POST', { format, content })),
    import: (format: 'csv' | 'ical', content: string) => request<AbsenceImport>('/absences/import', send('POST', { format, content })),
    feed: () => request<AbsenceFeed>('/absences/feed'),
    setFeed: (url: string | null) => request<AbsenceFeed>('/absences/feed', send('PUT', { url })),
    readFeed: () => request<AbsenceImport>('/absences/feed/read', send('POST')),
  },
}
