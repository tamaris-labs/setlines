// Types et appels du domaine « risks » (A3.2, mêmes domaines que le serveur).
import { request, send } from './client'
import type { NamedRef } from './core'
import type { TaskKind } from './planning'
import type { RiskMatrix } from './portfolio'

export type RiskSeverity = 'low' | 'medium' | 'high'

/** Zone de la matrice : faible (≤ 3), modérée (4 à 8), forte (9 à 11), critique (12 et plus) */
export type RiskZone = 'low' | 'moderate' | 'high' | 'critical'

export type RiskCategory = 'planning' | 'budget' | 'technical' | 'vendor' | 'legal' | 'security' | 'organisation'

export type RiskStrategy = 'reduce' | 'avoid' | 'transfer' | 'accept'

export type RiskState = 'identified' | 'treating' | 'controlled' | 'occurred'

/** Risques : probabilité × impact (1 à 4) ; la gravité est calculée par l'API. */
export interface Risk {
  id: string
  /** Code lisible (0.8.4) : « P-12 », « T-4 »… ; aucun pour un objet masqué */
  code?: string | null
  label: string
  severity: RiskSeverity
  action: string | null
  due_date: string | null
  closed: boolean
  probability: number
  impact: number
  criticality: number
  zone: RiskZone
  residual_probability: number | null
  residual_impact: number | null
  residual_criticality: number | null
  residual_zone: RiskZone | null
  owner: NamedRef | null
  category: RiskCategory | null
  strategy: RiskStrategy | null
  state: RiskState
  /** Jalon ou tâche menacé, du même projet (rc.10) */
  task?: { id: string; code?: string | null; name: string; kind: TaskKind } | null
  /** Action qui suit le problème d'un risque survenu (rc.10) */
  problem?: { id: string; done: boolean } | null
}

/** Champs saisis d'un risque (création ou modification) */
export interface RiskInput {
  label?: string
  severity?: RiskSeverity
  probability?: number
  impact?: number
  residual_probability?: number | null
  residual_impact?: number | null
  owner_id?: string | null
  category?: RiskCategory | null
  strategy?: RiskStrategy | null
  state?: RiskState
  action?: string | null
  due_date?: string | null
  closed?: boolean
  task_id?: string | null
}

export type CrossRiskScope = 'direction' | 'portfolio'

/** Risque transverse (rc.10) : rattaché à une direction ou à un portefeuille */
export interface CrossRisk extends Omit<Risk, 'task' | 'problem'> {
  scope: CrossRiskScope
  target_id: string
  target: string
  can_edit: boolean
}

export interface CrossRiskTarget {
  scope: CrossRiskScope
  id: string
  name: string
}

export type CrossRiskInput = Omit<RiskInput, 'severity' | 'task_id'> & { scope?: CrossRiskScope; target_id?: string }

export const risksApi = {
  risk: {
    patch: (id: string, body: RiskInput) =>
      request<Risk>(`/risks/${id}`, send('PATCH', body)),
    matrix: () => request<RiskMatrix>('/risks/matrix'),
    remove: (id: string) => request<string>(`/risks/${id}`, send('DELETE'), 'text'),
  },
  crossRisk: {
    list: (closed = false) => request<CrossRisk[]>(`/cross-risks${closed ? '?closed=true' : ''}`),
    add: (body: CrossRiskInput & { scope: CrossRiskScope; target_id: string; label: string }) =>
      request<CrossRisk>('/cross-risks', send('POST', body)),
    patch: (id: string, body: CrossRiskInput) => request<CrossRisk>(`/cross-risks/${id}`, send('PATCH', body)),
    owners: (scope: CrossRiskScope, targetId: string) =>
      request<NamedRef[]>(`/cross-risks/owners?scope=${scope}&target_id=${encodeURIComponent(targetId)}`),
  },
}
