// Types et appels du domaine « governance » (A3.2, mêmes domaines que le serveur).
import type { AgendaEvent, AgendaScope } from '../lib/agenda'
import { request, send } from './client'
import type { Weather } from './projects'
import type { RiskState, RiskZone } from './risks'

export type CalendarFeedScope = 'mine' | 'projects'

export interface CalendarFeed {
  /** L'organisation permet l'abonnement */
  allowed: boolean
  active: boolean
  scope: CalendarFeedScope | null
  created_at: string | null
  last_read_at: string | null
  /** Rendu une seule fois, à la création ou à la régénération */
  url: string | null
}

export interface CalendarSetting {
  enabled: boolean
  feeds: number
}

export interface CommitteeRow {
  id: string
  /** Code lisible (1.2.1) */
  code?: string | null
  title: string
  held_on: string
  location: string | null
  projects: number
  closed: boolean
}

export interface CommitteeLine {
  id: string
  /** Code lisible (0.8.4) : « P-12 », « T-4 »… ; aucun pour un objet masqué */
  code?: string | null
  name: string
  masked: boolean
  hidden: boolean
  org_unit: string | null
  status: string | null
  weather: Weather | null
  progress: number | null
  start_date: string | null
  end_date: string | null
  delta_weeks: number | null
  slip_weeks: number | null
  protected_risk: boolean
  risk_max: number | null
  budget_planned: number | null
  budget_committed: number | null
  budget_spent: number | null
  /** `mine` : la personne en est la destinataire et le rend en séance (0.5.3) */
  pending: { id: string; question: string; due_date: string; recipient: string; options?: string[]; mine?: boolean; body_id?: string | null; investment?: boolean; amount?: number | null }[]
  link: string | null
  /** Pourquoi le projet est inscrit (N38) : rough, swell, protected, slipped, late, pending, chosen */
  reasons?: string[]
  /** Fin au rythme constaté quand elle dépasse la fin prévue, et pire risque ouvert (N12) */
  forecast_end?: string | null
  forecast_slip_days?: number | null
  worst_risk?: string | null
  /** La personne peut noter une décision en séance sur ce projet (0.5.2) */
  can_decide?: boolean
  /** Points obligatoires de conformité manquants (0.5.3) : jamais pour un projet non lu */
  compliance?: { template: string; label: string; blocking: boolean; gate?: string | null }[]
}

export interface CommitteeOut {
  id: string
  /** Code lisible (1.2.1) */
  code?: string | null
  title: string
  held_on: string
  location: string | null
  notes: string | null
  closed: boolean
  closed_at: string | null
  author: string | null
  can_edit: boolean
  lines: CommitteeLine[]
  totals: { budget_planned: number | null; budget_committed: number | null; budget_spent: number | null; partial: boolean }
  /** Dossier figé à la clôture (N5) : sa date ; vide tant qu'il se calcule à la lecture */
  frozen_on?: string | null
  /** Décisions du comité inscrites aux registres des projets lus (N5) */
  decisions?: { id: string; code?: string | null; project_id: string; project: string; project_code?: string | null; text: string; author?: string | null; decided_on?: string | null }[]
  /** Projets du dossier en manque de conformité, confidentiels comptés sans nom (0.5.3) */
  compliance?: { missing: number; blocked: number } | null
  /** Instance dont le comité est une séance (0.5.3) */
  body?: string | null
}

export type MeetingKind = 'copil' | 'coproj' | 'team'

export type MeetingStatus = 'planned' | 'held' | 'closed'

export interface AgendaItem {
  title: string
  kind: 'point' | 'decision'
}

export interface MeetingRow {
  id: string
  /** Code lisible (1.2.1) */
  code?: string | null
  project_id: string
  project: string
  project_code?: string | null
  kind: MeetingKind
  kind_label: string
  title: string
  scheduled_at: string
  status: MeetingStatus
  decisions: number
  actions: number
}

export interface ActionItem {
  id: string
  /** Code lisible (0.8.4) : « P-12 », « T-4 »… ; aucun pour un objet masqué */
  code?: string | null
  project_id: string
  project: string
  meeting_id: string | null
  meeting: string | null
  text: string
  owner_id: string | null
  owner: string | null
  due_date: string | null
  done: boolean
  late: boolean
  can_check: boolean
  /** Tâche du planning créée à partir de l'action (« en faire une tâche ») */
  task_id?: string | null
  /** Risque survenu dont l'action suit le problème (rc.10) */
  risk_id?: string | null
  /** Son code et son libellé (1.2.0), seulement pour qui voit les risques du projet */
  risk_code?: string | null
  risk_label?: string | null
}

export interface Support {
  generated_at: string
  project: {
    id: string
    name: string
    manager: string | null
    status: string
    objective: string | null
    weather: Weather
    weather_comment: string | null
    weather_at: string | null
    progress: number
    start_date: string | null
    end_date: string | null
  }
  budget: { planned: number; committed: number } | null
  milestones: { code?: string | null; name: string; planned: string; due: string; protected: boolean; late: boolean; done: boolean }[]
  /** criticality, zone et state : supports préparés depuis la rc.10 (absents des anciens supports figés) */
  risks: { label: string; severity: string; action: string | null; due_date: string | null; criticality?: number; zone?: RiskZone; state?: RiskState }[] | null
  /** weather et progress vides pour un sous-projet confidentiel masqué */
  children: { id: string; name: string; weather: Weather | null; progress: number | null; budget_planned: number | null; masked?: boolean }[]
  decisions_expected: string[]
  actions: { text: string; owner: string | null; due_date: string | null; late: boolean }[]
  decisions: { text: string; decided_on: string }[]
}

export interface RecordingItem {
  id: string
  filename: string
  mime: string
  size: number
  consents: string[]
  created_by: string | null
  created_at: string
  deleted: boolean
}

/** Décision d'instance (registre des décisions du projet) */
export interface DecisionOut {
  id: string
  /** Code lisible (0.8.4) : « P-12 », « T-4 »… ; aucun pour un objet masqué */
  code?: string | null
  project_id: string
  meeting_id: string | null
  meeting: string | null
  text: string
  decided_on: string
  replaces_id: string | null
  replaced: boolean
  author: string | null
  locked: boolean
}

export interface MeetingDetail extends MeetingRow {
  location: string | null
  agenda: AgendaItem[]
  participants: { id: string; user_id: string | null; name: string; present: boolean | null; consent_at: string | null }[]
  notes: { id: string; text: string }[]
  decisions_list: DecisionOut[]
  actions_list: ActionItem[]
  support: Support
  frozen_at: string | null
  summary: string | null
  closed_at: string | null
  closed_by: string | null
  audio_retention: 'validation' | '30' | '90' | 'keep'
  recordings: RecordingItem[]
  can_edit: boolean
  can_record: boolean
}

export interface MeetingInput {
  kind: MeetingKind
  title?: string
  scheduled_at: string
  location?: string
  participant_ids: string[]
  guests: string[]
}

/** Instance de décision (0.5.3) : un nom, sans personne */
export interface GoverningBody {
  id: string
  name: string
  active: boolean
}

export const governanceApi = {
  bodies: {
    /** Instances actives ; vide quand l'option est coupée */
    list: () => request<GoverningBody[]>('/bodies'),
    admin: () => request<{ enabled: boolean; bodies: GoverningBody[]; suggestions: string[] }>('/admin/bodies'),
    set: (body: { enabled: boolean; bodies: { id?: string; name: string; active: boolean }[] }) =>
      request<{ enabled: boolean; bodies: GoverningBody[]; suggestions: string[] }>('/admin/bodies', send('PUT', body)),
  },
  meetings: {
    list: (projectId: string) => request<MeetingRow[]>(`/projects/${projectId}/meetings`),
    create: (projectId: string, body: MeetingInput) =>
      request<MeetingDetail>(`/projects/${projectId}/meetings`, send('POST', body)),
    get: (id: string) => request<MeetingDetail>(`/meetings/${id}`),
    patch: (id: string, body: Partial<Pick<MeetingDetail, 'title' | 'location' | 'agenda' | 'summary' | 'audio_retention' | 'scheduled_at'>>) =>
      request<MeetingDetail>(`/meetings/${id}`, send('PATCH', body)),
    participants: (id: string, participant_ids: string[], guests: string[]) =>
      request<MeetingDetail>(`/meetings/${id}/participants`, send('PUT', { participant_ids, guests })),
    mark: (id: string, participantId: string, body: { present?: boolean; consent?: boolean }) =>
      request<MeetingDetail>(`/meetings/${id}/participants/${participantId}`, send('PATCH', body)),
    freeze: (id: string) => request<MeetingDetail>(`/meetings/${id}/freeze`, send('POST')),
    close: (id: string, summary: string) => request<MeetingDetail>(`/meetings/${id}/close`, send('POST', { summary })),
    note: (id: string, text: string) => request<MeetingDetail>(`/meetings/${id}/notes`, send('POST', { text })),
    /** Mes notes (rc.12) : visibles de leur seul auteur */
    myNotes: (id: string) => request<{ text: string; updated_at: string | null }>(`/meetings/${id}/my-notes`),
    saveMyNotes: (id: string, text: string) => request<{ text: string; updated_at: string | null }>(`/meetings/${id}/my-notes`, send('PUT', { text })),
    removeNote: (id: string, noteId: string) => request<MeetingDetail>(`/meetings/${id}/notes/${noteId}`, send('DELETE')),
    decide: (id: string, text: string, replaces_id?: string) =>
      request<MeetingDetail>(`/meetings/${id}/decisions`, send('POST', { text, replaces_id })),
    act: (id: string, body: { text: string; owner_id?: string | null; owner_name?: string | null; due_date?: string | null }) =>
      request<MeetingDetail>(`/meetings/${id}/actions`, send('POST', body)),
    record: (id: string, file: Blob, name: string) => {
      const form = new FormData()
      form.append('file', file, name)
      return request<MeetingDetail>(`/meetings/${id}/recordings`, { method: 'POST', body: form })
    },
    removeRecording: (recordingId: string) => request<MeetingDetail>(`/recordings/${recordingId}`, send('DELETE')),
    audioUrl: (recordingId: string) => `/api/recordings/${recordingId}/audio`,
    mine: () => request<MeetingRow[]>('/me/meetings'),
  },
  decisions: {
    list: (projectId: string) => request<DecisionOut[]>(`/projects/${projectId}/decisions`),
    add: (projectId: string, text: string, replaces_id?: string) =>
      request<DecisionOut>(`/projects/${projectId}/decisions`, send('POST', { text, replaces_id })),
    remove: (id: string) => request<string>(`/decisions/${id}`, send('DELETE'), 'text'),
  },
  committees: {
    list: () => request<CommitteeRow[]>('/committees'),
    get: (id: string) => request<CommitteeOut>(`/committees/${id}`),
    create: (body: { title: string; held_on: string; location?: string | null; project_ids?: string[]; org_unit_id?: string | null; body_id?: string | null }) => request<CommitteeOut>('/committees', send('POST', body)),
    patch: (id: string, body: { title?: string; held_on?: string; location?: string | null; project_ids?: string[]; notes?: string; closed?: boolean; decisions?: { project_id: string; text: string }[]; body_id?: string | null }) => request<CommitteeOut>(`/committees/${id}`, send('PATCH', body)),
    remove: (id: string) => request<void>(`/committees/${id}`, send('DELETE')),
    /** Décision notée en séance (0.5.2) : aussitôt au registre du projet, datée du jour */
    decide: (id: string, body: { project_id: string; text: string; replaces_id?: string | null }) => request<CommitteeOut>(`/committees/${id}/decisions`, send('POST', body)),
    /** Arbitrage adressé à l'instance du comité, rendu en séance en son nom (0.5.3) */
    answerForBody: (id: string, requestId: string, body: { option: number; answer?: string | null }) =>
      request<CommitteeOut>(`/committees/${id}/arbitrations/${requestId}/answer`, send('POST', body)),
    xlsx: (id: string) => request<Blob>(`/committees/${id}/dossier.xlsx`, {}, 'blob'),
    pdf: (id: string) => request<Blob>(`/committees/${id}/dossier.pdf`, {}, 'blob'),
  },
  agenda: {
    /** Événements de la période, déjà filtrés selon les droits (lot DL) */
    list: (start: string, end: string, scope: AgendaScope) =>
      request<AgendaEvent[]>(`/me/agenda?start=${start}&end=${end}&scope=${scope}`),
    feed: () => request<CalendarFeed>('/me/calendar-feed'),
    /** Crée ou régénère le lien : il n'est rendu qu'à ce moment */
    createFeed: (scope: CalendarFeedScope) => request<CalendarFeed>('/me/calendar-feed', send('POST', { scope })),
    changeFeed: (scope: CalendarFeedScope) => request<CalendarFeed>('/me/calendar-feed', send('PATCH', { scope })),
    revokeFeed: () => request<CalendarFeed>('/me/calendar-feed', send('DELETE')),
    setting: () => request<CalendarSetting>('/admin/calendar'),
    setSetting: (enabled: boolean) => request<CalendarSetting>('/admin/calendar', send('PUT', { enabled })),
  },
  actions: {
    list: (projectId: string) => request<ActionItem[]>(`/projects/${projectId}/actions`),
    add: (projectId: string, body: { text: string; owner_id?: string | null; owner_name?: string | null; due_date?: string | null }) =>
      request<ActionItem>(`/projects/${projectId}/actions`, send('POST', body)),
    patch: (id: string, body: { done?: boolean; text?: string; due_date?: string | null }) =>
      request<ActionItem>(`/actions/${id}`, send('PATCH', body)),
    mine: () => request<ActionItem[]>('/me/actions'),
    /** « En faire une tâche » du planning (responsable du projet) */
    toTask: (id: string) => request<ActionItem>(`/actions/${id}/task`, send('POST')),
  },
}
