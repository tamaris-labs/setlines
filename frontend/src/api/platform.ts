// Types et appels du domaine « platform » (A3.2, mêmes domaines que le serveur).
import type { DatasetId } from '../lib/datasets'
import type { SyntheseRow } from '../lib/synthese'
import { request, send } from './client'

export interface PlatformTenant {
  id: string
  name: string
  sector: 'public' | 'private'
  created_at: string | null
  suspended_at: string | null
  suspended_reason: string | null
  admins: string[]
  members: number
  projects: number
  last_activity: string | null
  /** equipe, structure, portefeuille ou personnalise */
  preset?: string
  storage_mb?: number
  max_members?: number | null
  max_storage_mb?: number | null
  expires_at?: string | null
  is_demo?: boolean
  /** Organisation d’essai (0.2.6) */
  is_trial?: boolean
  /** Assistant sur 30 jours : des compteurs, jamais les questions */
  ai_questions?: number
  ai_tokens?: number
  ai_monthly_questions?: number | null
  ai_own_settings?: boolean
  sample_dataset?: string | null
  can_load?: boolean
}

export interface SuiviDocument {
  id: string
  group: 'suivi' | 'versions' | 'etudes'
  title: string
}

export interface Suivi {
  commit: string | null
  copied_at: string | null
  pending: string[]
  documents: SuiviDocument[]
}

export interface DemoUsage {
  day: string
  sessions: number
  questions: number
  tokens: number
  web_searches: number
  testers: Record<string, number>
}

export interface PlatformOverview {
  version: string
  build: string
  database: string | null
  organisations: number
  suspended: number
  demos: number
  people: number
  storage_mb: number
  open_feedback: number
}

/** Antivirus du serveur réglable depuis la console (rc.20, #159) */
export type AntivirusServerState = 'marche' | 'arret' | 'demarrage' | 'arret_en_cours' | 'erreur' | 'inconnu'

export interface MaintenanceNotice {
  message: string
  starts_at: string
  ends_at: string
  ongoing: boolean
}

export interface PlatformMaintenanceNotice extends MaintenanceNotice {
  id: string
  message_en: string | null
  author: string | null
}

export interface PlatformFeedbackRow {
  id: string
  tenant: string
  created_at: string
  kind: string
  status: 'new' | 'triaged' | 'sent' | 'done' | 'rejected'
  title: string
  github_issue_url: string | null
}

export interface PlatformJournal {
  actions: string[]
  entries: { at: string; who: string | null; action: string; detail: string | null; tenant: string | null }[]
}

export interface PlatformActivity {
  id: string
  name: string
  trial: boolean
  suspended: boolean
  members: number
  active_7: number
  active_30: number
  last_seen: string | null
  storage_mb: number
  ai_questions_30: number
  asleep: boolean
}

export interface OperatorSession {
  id: string
  name: string
  email: string
  role: 'operateur' | 'auditeur'
  method: string | null
  created_at: string
  last_seen_at: string | null
  expires_at: string
  ip: string | null
  browser: string | null
  current: boolean
}

export type OperationAction = 'sauvegarde' | 'remise-demo' | 'controle'

export interface OperationResult {
  action: string
  ok: boolean
  message: string
  date: string | null
  by: string | null
  details: { name?: string; size_bytes?: number } | null
}

export interface ControlInstance {
  name: string
  version: string | null
  build: string | null
  schema: string | null
  database: string | null
}

export interface PlatformOperations {
  managed: boolean
  pending: OperationAction | null
  running: OperationAction | null
  stuck: boolean
  results: Partial<Record<string, OperationResult>>
  history: OperationResult[]
  control: {
    date: string | null
    instances: ControlInstance[]
    antivirus_wanted: string | null
    antivirus_state: string | null
    machine_date: string | null
    verification_date: string | null
    verification: string[]
    problems: string[]
  }
}

export interface AntivirusServer {
  managed: boolean
  state: AntivirusServerState
  pending: 'marche' | 'arret' | null
  date: string | null
  message: string | null
  signatures_loaded: string | null
  signatures_volume: string | null
  up_to_date: boolean | null
  mem_bytes: number | null
  mem_needed: number
  mem_available: number | null
  low_memory: boolean
  organisations_enabled: number
  history: { at: string; action: 'marche' | 'arret'; by: string }[]
}

export interface PlatformBackups {
  tracked: boolean
  last_at: string | null
  size_bytes: number | null
  encrypted: boolean | null
  archives: number | null
  keep_days: number | null
  late: boolean
  remote_at: string | null
  remote_archives: number | null
}

/** Relevé de la machine (lot RG) : écrit chaque minute par le serveur, lu par la console. */
export interface MachineContainer {
  name: string
  service: string
  image: string | null
  state: string
  health: string | null
  restarts: number
  started_at: string | null
  mem_bytes: number | null
  mem_limit: number | null
  cpu_percent: number | null
}

export interface MachineInstance {
  name: string
  role: 'frontal' | 'instance' | 'other'
  domain: string | null
  containers: MachineContainer[]
}

export interface MachineNetwork {
  id: string
  label: string
  used_by: string[]
  ok: boolean
  ms: number | null
}

export interface MachineInterruption {
  kind: 'restart' | 'unhealthy' | 'stopped' | 'reboot' | 'network' | 'docker'
  subject: string
  detail: string | null
  started_at: string
  ended_at: string | null
  duration_s: number
}

export interface PlatformMachine {
  status: 'absent' | 'late' | 'ok'
  unreadable: boolean
  date: string | null
  age_s: number | null
  host: {
    mem_total: number
    mem_available: number
    swap_total: number
    swap_free: number
    load1: number
    load5: number
    load15: number
    cores: number
    uptime_s: number
    boot_at: string | null
    docker_ok: boolean
  } | null
  disks: { label: string; mount: string; total: number; used: number; percent: number }[]
  instances: MachineInstance[]
  network: MachineNetwork[]
  history: { t: string; mem: number; disk: number; load: number }[]
  interruptions: MachineInterruption[]
}

export interface SecurityNote {
  id: string
  published_on: string
  version: string | null
  kind: 'securite' | 'conformite' | 'mise-a-jour'
  title: string
  detail: string
  /** Lot SB (rc.21.1) : tiré du dépôt, ou saisi dans la console avant */
  source?: 'depot' | 'console'
}

export interface PlatformTenantInput {
  name: string
  sector: 'public' | 'private'
  admin_email: string
  admin_name: string
  admin_title?: string
  preset?: 'equipe' | 'structure' | 'portefeuille'
  /** Nombre de personnes (facultatif) : propose la taille, n'est pas gardé */
  headcount?: number | null
  /** Essai ou démonstration pour un prospect : jeu d'exemple et durée (jours) */
  dataset?: DatasetId | null
  days?: number | null
}

export type RoadmapStatus = 'planned' | 'in_progress' | 'released'

export interface ProductRoadmapItem {
  id: string
  title: string
  detail: string | null
  status: RoadmapStatus
  horizon: string | null
  source?: 'depot' | 'console'
}

export const platformApi = {
  productRoadmap: () => request<ProductRoadmapItem[]>('/auth/product-roadmap'),
  /** Bandeau de maintenance (rc.21.1) : lisible sans connexion */
  maintenance: () => request<MaintenanceNotice[]>('/maintenance'),
  platform: {
    tenants: () => request<PlatformTenant[]>('/platform/tenants'),
    create: (body: PlatformTenantInput) => request<{ tenant: PlatformTenant; link: string | null; mailed: boolean }>('/platform/tenants', send('POST', body)),
    suspend: (id: string, reason: string) => request<PlatformTenant>(`/platform/tenants/${id}/suspend`, send('POST', { reason })),
    resume: (id: string) => request<PlatformTenant>(`/platform/tenants/${id}/resume`, send('POST')),
    remove: (id: string, confirm_name: string) => request<string>(`/platform/tenants/${id}/delete`, send('POST', { confirm_name }), 'text'),
    exportUrl: (id: string) => `/api/platform/tenants/${id}/export`,
    overview: () => request<PlatformOverview>('/platform/overview'),
    backups: () => request<PlatformBackups>('/platform/backups'),
    machine: () => request<PlatformMachine>('/platform/machine'),
    antivirus: () => request<AntivirusServer>('/platform/antivirus'),
    setAntivirus: (action: 'marche' | 'arret', confirm = false) =>
      request<AntivirusServer>('/platform/antivirus', send('POST', { action, confirm })),
    operations: () => request<PlatformOperations>('/platform/operations'),
    operate: (action: OperationAction, confirm = false) => request<PlatformOperations>('/platform/operations', send('POST', { action, confirm })),
    demoUsage: () => request<DemoUsage[]>('/platform/demo-usage'),
    suivi: () => request<Suivi>('/platform/suivi'),
    suiviSynthese: () => request<SyntheseRow[]>('/platform/suivi/synthese'),
    suiviDocument: (id: string) => request<SuiviDocument & { text: string }>(`/platform/suivi/document?id=${encodeURIComponent(id)}`),
    loadDataset: (id: string, dataset: DatasetId) => request<PlatformTenant>(`/platform/tenants/${id}/dataset`, send('POST', { dataset })),
    clearDataset: (id: string, confirm_name: string) => request<PlatformTenant>(`/platform/tenants/${id}/dataset/clear`, send('POST', { confirm_name })),
    quotas: (id: string, body: { max_members: number | null; max_storage_mb: number | null; expires_at: string | null; ai_monthly_questions: number | null }) =>
      request<PlatformTenant>(`/platform/tenants/${id}/quotas`, send('PUT', body)),
    /** Case « organisation d’essai » (0.2.6) */
    setTrial: (id: string, trial: boolean) => request<PlatformTenant>(`/platform/tenants/${id}/trial`, send('PUT', { trial })),
    feedback: (status?: string) => request<PlatformFeedbackRow[]>(`/platform/feedback${status ? `?status=${status}` : ''}`),
    setFeedbackStatus: (id: string, status: PlatformFeedbackRow['status']) => request<PlatformFeedbackRow>(`/platform/feedback/${id}/status`, send('POST', { status })),
    journal: (action?: string) => request<PlatformJournal>(`/platform/journal${action ? `?action=${encodeURIComponent(action)}` : ''}`),
    activity: () => request<PlatformActivity[]>('/platform/activity'),
    maintenanceNotices: () => request<PlatformMaintenanceNotice[]>('/platform/maintenance'),
    addMaintenance: (body: { message: string; message_en?: string | null; starts_at: string; ends_at: string }) =>
      request<PlatformMaintenanceNotice[]>('/platform/maintenance', send('POST', body)),
    removeMaintenance: (id: string) => request<PlatformMaintenanceNotice[]>(`/platform/maintenance/${id}`, send('DELETE')),
    sessions: () => request<OperatorSession[]>('/platform/sessions'),
    revokeSession: (id: string) => request<OperatorSession[]>(`/platform/sessions/${id}/revoke`, send('POST')),
    notes: () => request<SecurityNote[]>('/platform/security-notes'),
    removeNote: (id: string) => request<SecurityNote[]>(`/platform/security-notes/${id}`, send('DELETE')),
    securityJournal: () => request<SecurityNote[]>('/auth/security-journal'),
    roadmap: () => request<ProductRoadmapItem[]>('/platform/roadmap'),
    removeRoadmap: (id: string) => request<ProductRoadmapItem[]>(`/platform/roadmap/${id}`, send('DELETE')),
  },
}
