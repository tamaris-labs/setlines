// Types et appels du domaine « core » (A3.2, mêmes domaines que le serveur).
import { request, send } from './client'
import type { Role } from './identity'
import type { ExportKind } from './portfolio'

export interface ThemeRef {
  id: string
  name: string
  is_primary: boolean
  icon?: string | null
}

export interface NamedRef {
  id: string
  name: string
}

export interface PortfolioRef extends NamedRef {
  org_unit: NamedRef | null
  /** Code lisible (PF-3, 1.2.1) */
  code?: string | null
}

/** Ce que la personne connectée peut faire sur un projet : l'interface s'y adapte. */
export interface Access {
  role: Role | null
  can_edit: boolean
  can_update_progress: boolean
  can_check_milestones: boolean
  can_see_amounts: boolean
  can_see_risks: boolean
  can_manage_team: boolean
  can_rank: boolean
  vendor_view: boolean
  /** D10 : a demandé le projet et le suit en contributeur */
  business_referent?: boolean
  /** CL (0.1.20) : projet terminé ou arrêté, en lecture seule pour tous */
  closed?: boolean
  /** Rouvrir un projet clos : pilote du portefeuille ou administration */
  can_reopen?: boolean
  /** Bilan, bénéfices, archivage d'un projet clos : son responsable et au-dessus */
  can_close_out?: boolean
  /** Écrire dans les échanges du projet et y demander un point (E15, 0.3.0) */
  can_comment?: boolean
  /** Choisir le mode de marge d'un projet client (0.5.0) : le responsable du projet seul */
  chooses_margin?: boolean
}

/** Effacement des comptes externes inactifs (0.1.2, #164) */
export interface InactiveSettings {
  enabled: boolean
  /** Jours sans connexion avant l'avertissement (30 à 1 095) */
  warn_days: number
  /** Jours entre l'avertissement et l'effacement (7 à 365) */
  erase_days: number
}

export interface Meta {
  tenant: string
  sector?: 'public' | 'private'
  currency?: string
  /** Libellé de l'axe des entités : Direction, ou Entité (privé) */
  unit_label?: string
  org_units: NamedRef[]
  portfolios: PortfolioRef[]
  types: NamedRef[]
  themes: NamedRef[]
  /** Exercice de l'organisation, le même pour tous les profils (0.2.1, C2) */
  fiscal_year?: number | null
}

export const coreApi = {
  privacy: {
    exportUrl: (recordings = false) => `/api/admin/export${recordings ? '?recordings=true' : ''}`,
    myExportUrl: '/api/me/export',
    personExportUrl: (membershipId: string) => `/api/admin/people/${membershipId}/export`,
    register: () => request<{ data: string; duration: string; basis: string }[]>('/admin/privacy'),
    /** Comptes externes inactifs (0.1.2) : avertir puis effacer ; désactivé par défaut */
    inactive: () => request<InactiveSettings>('/admin/privacy/inactive'),
    setInactive: (body: InactiveSettings) => request<InactiveSettings>('/admin/privacy/inactive', send('PUT', body)),
    erase: (membershipId: string, confirm_name: string) =>
      request<{ erased: string; rows_changed: number }>(`/admin/people/${membershipId}/erase`, send('POST', { confirm_name })),
  },
  recordExport: (kind: ExportKind, project_id?: string) =>
    request<string>('/exports', send('POST', { kind, project_id }), 'text'),
  health: () => request<{ status: string; database: string; version: string; build: string }>('/health'),
  meta: () => request<Meta>('/meta'),
}

/** Valeurs d'un objet avant une action groupée, renvoyées telles quelles pour « Annuler » (0.8.0) */
export interface BatchBefore {
  progress?: number | null
  start_date?: string | null
  end_date?: string | null
  assignee_id?: string | null
  unassigned?: boolean | null
  trash_id?: string | null
}

export interface BatchRefused {
  id: string
  reason: string
}

/** Résultat d'une action groupée : chaque objet vérifié comme s'il était seul ; un objet que la
 *  personne ne voit pas n'y figure pas (0.8.0) */
export interface BatchOut {
  done: string[]
  refused: BatchRefused[]
  before: Record<string, BatchBefore>
}

export interface ProjectBatchOut extends BatchOut {
  told: number
}
