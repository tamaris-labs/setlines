// Types et appels du domaine « ai » (A3.2, mêmes domaines que le serveur).
import { request, send } from './client'
import type { ProposedSetupItem } from './organisation'

export type AssistantKind = 'general' | 'vendor_reminder' | 'minutes' | 'weekly' | 'projection'

export interface AiStatus {
  enabled: boolean
  provider: 'none' | 'anthropic' | 'openai'
  provider_label: string
  model: string | null
  /** Les questions et les données lues partent chez un fournisseur en ligne */
  remote: boolean
  /** Les experts peuvent proposer une recherche web (fournisseur « anthropic » seulement, rc.14) */
  web_search?: boolean
  /** Démonstration sur invitation : l'assistant est réservé aux testeurs invités */
  reserved?: boolean
  /** Cause de la fermeture : pas de lien personnel, ou assistant coupé pour le lien (rc.25, B-13) */
  reserved_cause?: 'no_link' | 'link_closed' | null
  /** Questions encore permises aujourd'hui ; absent : sans limite */
  questions_left?: number | null
  /** Questions encore permises ce mois-ci sur l'IA de la plateforme ; absent : sans limite */
  month_left?: number | null
  /** Modules où l'assistant propose des écritures (rc.23) ; vide : lecture seule */
  actions?: string[]
}

export interface AiSettings extends AiStatus {
  source: 'organisation' | 'installation'
  base_url: string | null
  has_key: boolean
  secret_ready: boolean
  updated_by: string | null
  /** Modules qu'on peut ouvrir à l'écriture */
  action_modules?: { key: string; label: string }[]
}

export interface AiSettingsInput {
  enabled: boolean
  provider: AiStatus['provider']
  base_url?: string | null
  model?: string | null
  api_key?: string | null
  clear_key?: boolean
  web_search?: boolean
  /** Modules ouverts à l'écriture ; absent : inchangé ; vide : lecture seule */
  actions?: string[]
}

export interface AssistantTurn {
  role: 'user' | 'assistant'
  text: string
}

/** Changement proposé par l'assistant (rc.23) : vérifié avec les droits de la personne, écrit
 *  seulement quand elle le valide, seul ou en lot. */
export interface ChangeProposal {
  type: 'change'
  kind: string
  module: string
  label: string
  project_id: string
  project_name: string
  summary: string
  effects: string[]
  args: Record<string, unknown>
  /** Versions des éléments visés et échéance (B-17) : renvoyées telles quelles à la validation */
  versions?: Record<string, number>
  expires_at?: string
}

export interface ApplyResult {
  applied: boolean
  lines: { index: number; ok: boolean; summary: string; reason: string | null }[]
}

export interface AssistantAnswer {
  answer: string
  tools_used: string[]
  proposals: (ChangeProposal | WebProposal)[]
  expert?: string | null
  /** Réponse arrêtée à la limite de longueur (#307, point 6) */
  truncated?: boolean
}

/** Expert vu par l'administration (rc.14) : jamais les consignes de l'éditeur. */
export interface AiExpertAdmin {
  id: string
  origin: 'editeur' | 'organisation'
  name: string
  description: string
  instructions: string
  tools: string[]
  token_cap: number | null
  default_token_cap: number
  model: string | null
  active: boolean
  documents: { id: string; title: string; size: number; created_by: string }[]
}

export interface AiExpertInput {
  name?: string
  description?: string | null
  instructions?: string | null
  tools?: string[]
  token_cap?: number | null
  model?: string | null
  active?: boolean
}

/** Recherche web proposée par un expert : rien n'est cherché sans l'accord de la personne. */
export interface WebProposal {
  type: 'web_search'
  query: string
  reason: string
}

/** Expert de l'assistant (rc.14) : livré par l'éditeur ou créé par l'organisation. */
export interface AiExpert {
  id: string
  name: string
  description: string
  origin: 'editeur' | 'organisation'
  documents: number
}

export interface ProjectProposal {
  name: string
  objective: string | null
  start_date: string | null
  end_date: string | null
  budget_planned: number | null
  manager: string | null
  template_id: string
  type_id: string | null
  theme_ids: string[]
  milestones: { name: string; due_date: string }[]
  risks: { label: string; severity: 'low' | 'medium' | 'high'; action: string | null }[]
  notes: string | null
  source: string
}

export interface RidaProposal {
  decisions: string[]
  actions: { text: string; owner_name: string | null; due_date: string | null }[]
  informations: string[]
}

export const aiApi = {
  ai: {
    status: () => request<AiStatus>('/ai/status'),
    settings: () => request<AiSettings>('/ai/settings'),
    saveSettings: (body: AiSettingsInput) => request<AiSettings>('/ai/settings', send('PUT', body)),
    test: () => request<{ ok: boolean; message: string }>('/ai/test', send('POST')),
    ask: (body: {
      assistant: AssistantKind
      question: string
      history: AssistantTurn[]
      context: { page?: string | null; project_id?: string | null; view?: string | null }
      expert?: string | null
      web_query?: string | null
    }) => request<AssistantAnswer>('/ai/ask', send('POST', body)),
    apply: (items: { kind: string; args: Record<string, unknown>; versions?: Record<string, number>; expires_at?: string }[]) => request<ApplyResult>('/ai/apply', send('POST', { items })),
    experts: () => request<AiExpert[]>('/ai/experts'),
    expertsAdmin: () => request<AiExpertAdmin[]>('/ai/experts/admin'),
    expertTools: () => request<{ name: string; label: string; description: string }[]>('/ai/experts/tools'),
    expertModels: () => request<{ default: string; choices: string[]; advised?: Record<string, string> }>('/ai/experts/models'),
    createExpert: (body: AiExpertInput) => request<AiExpertAdmin>('/ai/experts', send('POST', body)),
    saveExpert: (id: string, body: AiExpertInput) => request<AiExpertAdmin>(`/ai/experts/${encodeURIComponent(id)}`, send('PUT', body)),
    deleteExpert: (id: string) => request<string>(`/ai/experts/${encodeURIComponent(id)}`, send('DELETE'), 'text'),
    addExpertDocument: (id: string, file: File) => {
      const form = new FormData()
      form.append('file', file, file.name)
      return request<AiExpertAdmin>(`/ai/experts/${encodeURIComponent(id)}/documents`, { method: 'POST', body: form })
    },
    removeExpertDocument: (id: string, documentId: string) =>
      request<AiExpertAdmin>(`/ai/experts/${encodeURIComponent(id)}/documents/${documentId}`, send('DELETE')),
    exportExpert: (id: string) => request<Blob>(`/ai/experts/${encodeURIComponent(id)}/export`, {}, 'blob'),
    importExpert: (file: File) => {
      const form = new FormData()
      form.append('file', file, file.name)
      return request<AiExpertAdmin>('/ai/experts/import', { method: 'POST', body: form })
    },
    renderDocx: (title: string, markdown: string) =>
      request<Blob>('/ai/render/docx', send('POST', { title, markdown }), 'blob'),
    proposeSetup: (description: string) =>
      request<{ items: ProposedSetupItem[]; notes: string | null; rejected: number }>('/ai/setup', send('POST', { description })),
    extractProject: (file: File) => {
      const form = new FormData()
      form.append('file', file, file.name)
      return request<ProjectProposal>('/ai/extract-project', { method: 'POST', body: form })
    },
    rida: (meetingId: string, notes?: string) =>
      request<RidaProposal>(`/ai/meetings/${meetingId}/rida`, send('POST', { notes: notes ?? null })),
  },
}
