// Conformité des projets (0.5.3, L12) : check-lists, points, portes, état du portefeuille
import { request, send } from './client'

export type ComplianceGate = 'launch' | 'closeout'
export type ComplianceMode = 'warn' | 'block'
export type ComplianceScope = 'all' | 'digital' | 'types'
export type ComplianceState = 'todo' | 'done' | 'not_applicable'
export type ComplianceHealth = 'ok' | 'missing' | 'blocked'
export type Nis2Status = 'essential' | 'important' | 'not_concerned' | 'unknown'

export interface ComplianceDocument {
  id: string
  filename: string
  url: string
}

export interface CompliancePoint {
  item_id: string | null
  label: string
  help: string | null
  required: boolean
  needs_document: boolean
  state: ComplianceState
  reason: string | null
  document: ComplianceDocument | null
  author: string | null
  updated_at: string | null
}

export interface ComplianceChecklist {
  template_id: string | null
  name: string
  gate: ComplianceGate | null
  mode: ComplianceMode | null
  done: number
  total: number
  missing_required: number
  summary: string
  points: CompliancePoint[]
}

export interface ProjectCompliance {
  enabled: boolean
  checklists: ComplianceChecklist[]
  missing_required: number
  health: ComplianceHealth
  can_check: boolean
  documents: ComplianceDocument[]
}

export interface ComplianceItem {
  id?: string | null
  label: string
  help: string | null
  required: boolean
  needs_document: boolean
}

export interface ComplianceTemplate {
  id: string
  name: string
  standard: string | null
  gate: ComplianceGate
  mode: ComplianceMode
  scope: ComplianceScope
  /** Types visés quand la portée vaut « types » (0.9.0), vide sinon */
  type_ids: string[]
  active: boolean
  items: ComplianceItem[]
}

export interface ComplianceStandard {
  key: string
  name: string
  summary: string
  gate: ComplianceGate
  scope: ComplianceScope
  points: number
  added: boolean
}

export interface ComplianceSettings {
  enabled: boolean
  nis2_status: Nis2Status
  sector: string
  templates: ComplianceTemplate[]
  standards: ComplianceStandard[]
  types: { id: string; name: string; digital: boolean }[]
  people: { user_id: string; name: string; referent: boolean }[]
}

export interface PortfolioComplianceRow {
  id: string
  code?: string | null
  name: string
  health: ComplianceHealth
  templates: string[]
  missing: number
  gate: ComplianceGate | null
}

export interface PortfolioCompliance {
  enabled: boolean
  active: boolean
  followed: number
  projects: PortfolioComplianceRow[]
}

export type ComplianceTemplateInput = Omit<ComplianceTemplate, 'id' | 'standard'>

export const complianceApi = {
  compliance: {
    project: (projectId: string) => request<ProjectCompliance>(`/projects/${projectId}/compliance`),
    check: (projectId: string, itemId: string, body: { state: ComplianceState; reason?: string | null; attachment_id?: string | null }) =>
      request<ProjectCompliance>(`/projects/${projectId}/compliance/${itemId}`, send('PUT', body)),
    portfolio: () => request<PortfolioCompliance>('/compliance/portfolio'),
    settings: () => request<ComplianceSettings>('/admin/compliance'),
    setNis2: (status: Nis2Status) => request<ComplianceSettings>('/admin/compliance/nis2', send('PUT', { status })),
    addStandard: (standard: string) => request<ComplianceSettings>('/admin/compliance/templates', send('POST', { standard })),
    addTemplate: (template: ComplianceTemplateInput) => request<ComplianceSettings>('/admin/compliance/templates', send('POST', { template })),
    updateTemplate: (id: string, template: ComplianceTemplateInput) => request<ComplianceSettings>(`/admin/compliance/templates/${id}`, send('PUT', template)),
    removeTemplate: (id: string) => request<ComplianceSettings>(`/admin/compliance/templates/${id}`, send('DELETE')),
    setDigitalTypes: (ids: string[]) => request<ComplianceSettings>('/admin/compliance/digital-types', send('PUT', { ids })),
    setReferents: (ids: string[]) => request<ComplianceSettings>('/admin/compliance/referents', send('PUT', { ids })),
  },
}
