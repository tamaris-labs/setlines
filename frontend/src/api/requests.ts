// Types et appels du domaine « requests » (A3.2, mêmes domaines que le serveur).
import type { Criterion } from './agile'
import { request, send } from './client'
import type { NamedRef, PortfolioRef } from './core'
import type { ProjectDetail } from './projects'

export type RequestStatus = 'submitted' | 'review' | 'arbitration' | 'accepted' | 'rejected' | 'on_hold' | 'withdrawn'

export type Urgency = 'low' | 'normal' | 'high' | 'critical'

export interface RequestRow {
  id: string
  /** Code lisible (0.8.4) : « P-12 », « T-4 »… ; aucun pour un objet masqué */
  code?: string | null
  number: number
  title: string
  requester_name: string
  mine: boolean
  org_unit: NamedRef | null
  portfolio: NamedRef | null
  type: NamedRef | null
  theme: NamedRef | null
  urgency: Urgency
  desired_date: string | null
  status: RequestStatus
  score: number | null
  scored: number
  estimate_budget: number | null
  project_id: string | null
  created_at: string
  updated_at: string
  can_instruct: boolean
  /** À compléter (P2, 0.6.5) : champs manquants, vus du déposant et de l’instructeur */
  missing?: string[]
}

export interface RequestDetail extends RequestRow {
  need: string
  benefits: string | null
  estimate_team: NamedRef | null
  estimate_days_per_month: number | null
  estimate_months: number | null
  decision_note: string | null
  scores: Record<string, number>
  events: { created_at: string; author: string | null; status: RequestStatus | null; comment: string | null }[]
  can_edit: boolean
  can_withdraw: boolean
  can_create_project: boolean
  /** Pour le demandeur, tant que rien n'est décidé (E20) : qui instruit */
  instructed_by?: string[]
  instructed_by_direction?: boolean
  typical_delay_days?: number | null
}

export interface RequestInput {
  title: string
  need: string
  benefits?: string | null
  org_unit_id?: string | null
  portfolio_id?: string | null
  type_id?: string | null
  theme_id?: string | null
  urgency: Urgency
  desired_date?: string | null
}

export type RequestPatch = Partial<RequestInput> & {
  estimate_budget?: number | null
  estimate_team_id?: string | null
  estimate_days_per_month?: number | null
  estimate_months?: number | null
}

export interface LineupOptions {
  org_units: NamedRef[]
  portfolios: PortfolioRef[]
  types: NamedRef[]
  themes: NamedRef[]
  teams: NamedRef[]
  criteria: Criterion[]
  instructs: boolean
  can_configure: boolean
  /** Sa direction, pour pré-remplir le dépôt (E21) */
  my_org_unit_id?: string | null
}

export const requestsApi = {
  requests: {
    list: () => request<RequestRow[]>('/requests'),
    options: () => request<LineupOptions>('/requests/options'),
    get: (id: string) => request<RequestDetail>(`/requests/${id}`),
    submit: (body: RequestInput) => request<RequestDetail>('/requests', send('POST', body)),
    patch: (id: string, body: RequestPatch) => request<RequestDetail>(`/requests/${id}`, send('PATCH', body)),
    rate: (id: string, scores: Record<string, number>) =>
      request<RequestDetail>(`/requests/${id}/scores`, send('PUT', scores)),
    comment: (id: string, comment: string) =>
      request<RequestDetail>(`/requests/${id}/comments`, send('POST', { comment })),
    status: (id: string, status: RequestStatus, comment?: string) =>
      request<RequestDetail>(`/requests/${id}/status`, send('POST', { status, comment })),
    project: (id: string, body: { template_id: string; start_date: string; end_date?: string | null; name?: string; team_id?: string | null; manager_id?: string | null; requester_role?: 'contributor' | 'reader'; requester_sponsor?: boolean }) =>
      request<ProjectDetail>(`/requests/${id}/project`, send('POST', body)),
    criteria: (body: (Omit<Criterion, 'id'> & { id?: string })[]) =>
      request<Criterion[]>('/requests/criteria', send('PUT', body)),
  },
}
