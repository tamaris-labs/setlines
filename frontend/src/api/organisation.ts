// Types et appels du domaine « organisation » (A3.2, mêmes domaines que le serveur).
import { request, send } from './client'
import type { NamedRef } from './core'
import type { AccountType, Company, Role, User } from './identity'
import type { DashboardLayoutOut } from './portfolio'
import type { Activity, Method, Visibility } from './projects'

/** Antivirus des fichiers déposés (lot RE) : réglage de l'organisation, service du serveur */
export interface AntivirusSetting {
  enabled: boolean
  /** Service déclaré sur ce serveur ; sinon le réglage reste grisé */
  available: boolean
  /** Le service répond (null : non déclaré) */
  reachable: boolean | null
}

/** Personne de l'équipe d'un projet : sans courriel pour un invité extérieur (R1) */
export interface CrewUser extends Omit<User, 'email'> {
  email: string | null
}

export interface CrewMember {
  assignment_id: string
  user: CrewUser | null
  team: NamedRef | null
  account_type: AccountType | null
  company: Company | null
  expires_on: string | null
  role: Role
  source: string
  removable: boolean
  business_referent?: boolean
}

export interface Crew {
  visibility: Visibility
  can_manage: boolean
  members: CrewMember[]
  companies: { company: Company; task_ids: string[] }[]
}

export interface Invite {
  email: string
  name: string
  account_type: Exclude<AccountType, 'member'>
  company_name: string
  role: Role
  expires_on: string
  task_ids: string[]
}

export interface Person {
  membership_id: string
  user: User
  account_type: AccountType
  company: Company | null
  expires_on: string | null
  active: boolean
  /** Invitation pas encore prise (compte neuf jamais ouvert, ou accord attendu) */
  invited?: boolean
  tenant_role: Role | null
  highest_role: Role | null
  projects: number
  seat: 'paid' | 'reader' | 'guest' | 'vendor' | 'inactive'
  /** Nom Windows (1.0.8, dossier réseau) */
  kerberos_name?: string | null
}

export interface Seats {
  paid: number
  readers: number
  guests: number
  guest_quota: number
  vendors: number
  vendor_quota: number
  inactive: number
}

/** Import en nombre (E22, E23) : essai puis import, ligne par ligne */
export interface BulkImportOut {
  applied: boolean
  created: number
  /** Personnes déjà là mises à jour (0.2.6) */
  updated?: number
  kept: number
  errors: number
  lines: { row: number; name: string; outcome: 'created' | 'updated' | 'kept' | 'error'; message: string | null }[]
  /** Correspondance des colonnes : champ attendu et en-tête du fichier qui l’alimente */
  columns?: { field: string; header: string | null; required: boolean }[]
  /** En-têtes du fichier qu’aucun champ ne lit */
  ignored?: string[]
  /** Import de personnes fait : son identifiant, pour l’annuler (0.2.6) */
  import_id?: string | null
}

export interface PeopleImportEntry {
  id: string
  created_at: string
  author: string | null
  summary: string
  undoable: boolean
}

export interface PeopleImportUndo {
  removed: number
  deactivated: number
  restored: number
  lines: string[]
}

export interface OrgModules {
  preset: 'equipe' | 'structure' | 'portefeuille' | 'personnalise'
  hidden: string[]
  modules: Record<string, string>
  presets: Record<string, string[]>
  /** Usage (lot EA) : les deux interrupteurs, la configuration qu'ils donnent et la taille */
  pilotage: boolean
  gestion: boolean
  usage: 'projets' | 'pilotage' | 'complet'
  size: 'equipe' | 'structure' | 'portefeuille' | null
  groups: Record<'pilotage' | 'gestion' | 'commun', string[]>
  /** Taille déclarée à la création ou dans Réglages (0.3.1) ; null : organisation antérieure */
  declared_size: 'equipe' | 'structure' | 'portefeuille' | null
  /** Premier démarrage d'une installation : taille et secteur à choisir (0.6.0, P1) */
  size_to_choose?: boolean
  /** Modules de la version Pro, et tailles pour lesquelles chaque module est proposé */
  pro: string[]
  /** Modules Pro que la licence n'ouvre pas : non cochables (0.6.0) */
  unlicensed: string[]
  sizes: Record<string, string[]>
}

/** Fonctions de la version Pro (0.6.0, maquette 1) : ce qu'on a aujourd'hui sans elles */
export interface ProFunction {
  key: string
  label: string
  detail: string
  now: string
}

export interface ProList {
  functions: ProFunction[]
  /** Lien texte « Renseignements : setlines.fr/pro » */
  info: string
  /** Version Pro présente dans l'image : le dépôt de la licence s'affiche alors */
  pro_present: boolean
}

/** Fonction avancée proposée quand le besoin apparaît (0.3.1) */
export interface ModuleSuggestion {
  module: string
  because: 'projects' | 'requests' | 'budget_lines' | 'overloaded_people' | 'planned_projects'
  count: number
  threshold: number
}

export type SetupKind = 'org_units' | 'portfolios' | 'teams' | 'types' | 'themes'

export interface SetupItem {
  id: string
  /** Code lisible (1.2.1) */
  code?: string | null
  name: string
  parent_id: string | null
  org_unit_id: string | null
  fiscal_year: number | null
  monthly_capacity_days: number | null
  reserve_pct: number | null
  recurring_days?: number | null
  /** Capacité au forfait ou calculée depuis les membres (N1) */
  capacity_source?: CapacitySource | null
  color: string | null
  icon?: string | null
  /** Entité du privé (lot PB) : filiale ou business unit ; vide : direction */
  kind?: EntityKind | null
  used: number
}

export type CapacitySource = 'flat' | 'people'

export type EntityKind = 'subsidiary' | 'business_unit'

export type Setup = Record<SetupKind, SetupItem[]>

export interface SetupFields {
  name?: string
  parent_id?: string | null
  org_unit_id?: string | null
  fiscal_year?: number | null
  monthly_capacity_days?: number | null
  reserve_pct?: number | null
  recurring_days?: number | null
  capacity_source?: CapacitySource
  icon?: string | null
  kind?: EntityKind | null
}

export interface ProposedSetupItem {
  kind: SetupKind
  name: string
  parent: string | null
  fiscal_year?: number | null
  monthly_capacity_days: number | null
  reserve_pct?: number | null
}

export interface FavoriteItem {
  id: string
  project_id: string | null
  project: string | null
  method: Method | null
  view: string
  /** Vue enregistrée : nom et réglages de l'écran */
  name?: string | null
  query?: string | null
}

export type LabelTone = 'neutral' | 'accent' | 'calm' | 'swell' | 'rough'

export interface LabelItem {
  id: string
  name: string
  tone: LabelTone
}

export interface Labels {
  labels: LabelItem[]
  can_manage: boolean
}

/** Phrase des sauvegardes (0.2.3, S5) : l'état ne contient jamais la phrase */
/** Données d'un essai (0.2.5) : jeu d'exemple et remise à zéro par l'administrateur. */
export interface TrialData {
  applicable: boolean
  sample_dataset: string | null
  empty: boolean
  datasets: { id: string; label: string }[]
}

export const organisationApi = {
  labels: {
    list: () => request<Labels>('/labels'),
    create: (name: string, tone: LabelTone = 'neutral') => request<Labels>('/labels', send('POST', { name, tone })),
    update: (id: string, body: { name?: string; tone?: LabelTone }) => request<Labels>(`/labels/${id}`, send('PATCH', body)),
    remove: (id: string) => request<Labels>(`/labels/${id}`, send('DELETE')),
  },
  favorites: {
    list: () => request<FavoriteItem[]>('/favorites'),
    add: (view: string, projectId: string | null, extra?: { name?: string; query?: string }) =>
      request<FavoriteItem[]>('/favorites', send('POST', { view, project_id: projectId, ...extra })),
    remove: (id: string) => request<FavoriteItem[]>(`/favorites/${id}`, send('DELETE')),
    order: (ids: string[]) => request<FavoriteItem[]>('/favorites/order', send('PUT', { ids })),
  },
  trialData: {
    state: () => request<TrialData>('/admin/trial-data'),
    load: (dataset: string) => request<TrialData>('/admin/trial-data/load', send('POST', { dataset })),
    reset: (confirm_name: string, dataset: string | null) =>
      request<TrialData>('/admin/trial-data/reset', send('POST', { confirm_name, dataset })),
  },
  setup: {
    get: () => request<Setup>('/admin/setup'),
    create: (kind: SetupKind, body: SetupFields & { name: string }) => request<Setup>(`/admin/setup/${kind}`, send('POST', body)),
    patch: (kind: SetupKind, id: string, body: SetupFields) => request<Setup>(`/admin/setup/${kind}/${id}`, send('PATCH', body)),
    remove: (kind: SetupKind, id: string) => request<Setup>(`/admin/setup/${kind}/${id}`, send('DELETE')),
    /** Renommer l'organisation (D17) */
    renameOrganisation: (name: string) => request<{ name: string }>('/admin/setup/organisation', send('PUT', { name })),
    apply: (items: ProposedSetupItem[]) =>
      request<{ created: number; skipped: string[]; setup: Setup }>('/admin/setup/apply', send('POST', { items })),
  },
  crew: {
    get: (projectId: string) => request<Crew>(`/projects/${projectId}/crew`),
    add: (projectId: string, body: { user_id?: string; team_id?: string; role: Role }) =>
      request<Crew>(`/projects/${projectId}/crew`, send('POST', body)),
    remove: (projectId: string, assignmentId: string) =>
      request<Crew>(`/projects/${projectId}/crew/${assignmentId}`, send('DELETE')),
    invite: (projectId: string, body: Invite) =>
      request<{ crew: Crew; link: string | null }>(
        `/projects/${projectId}/invite`,
        send('POST', body),
      ),
    share: (projectId: string, companyId: string, taskIds: string[]) =>
      request<Crew>(
        `/projects/${projectId}/companies/${companyId}/tasks`,
        send('PUT', { task_ids: taskIds }),
      ),
  },
  bulkImport: (kind: 'people' | 'projects', file: File, apply: boolean, defaults?: { role?: string; team?: string; update?: boolean }) => {
    const body = new FormData()
    body.append('file', file)
    body.append('apply', apply ? 'true' : 'false')
    if (kind === 'people') {
      if (defaults?.role) body.append('default_role', defaults.role)
      if (defaults?.team) body.append('default_team', defaults.team)
      if (defaults?.update) body.append('update_existing', 'true')
    }
    return request<BulkImportOut>(`/import/${kind}`, { method: 'POST', body })
  },
  peopleImport: {
    last: () => request<PeopleImportEntry | null>('/import/people/last'),
    undo: (id: string) => request<PeopleImportUndo>(`/import/people/${id}/undo`, send('POST')),
  },
  modules: {
    get: () => request<OrgModules>('/admin/modules'),
    /** Liste des fonctions Pro, administration seule (les autres : introuvable) */
    proList: () => request<ProList>('/fonctions/pro'),
    suggestions: () => request<ModuleSuggestion[]>('/admin/suggestions'),
    set: (body: { preset?: 'equipe' | 'structure' | 'portefeuille'; hidden?: string[]; pilotage?: boolean; gestion?: boolean; size?: 'equipe' | 'structure' | 'portefeuille' }) =>
      request<OrgModules>('/admin/modules', send('PUT', body)),
    /** Style proposé à toute l'organisation (0.1.2) ; null : celui de l'application */
    setStyle: (style: 'registre' | 'pilotage' | 'editorial' | 'tech' | null) =>
      request<{ style: string | null }>('/admin/style', send('PUT', { style })),
  },
  /** Disposition de mon tableau de bord (lot EI) : la mienne seulement */
  dashboardLayout: {
    get: () => request<DashboardLayoutOut>('/dashboard/layout'),
    save: (body: { order: string[]; hidden: string[] }) => request<DashboardLayoutOut>('/dashboard/layout', send('PUT', body)),
    reset: () => request<DashboardLayoutOut>('/dashboard/layout', send('DELETE')),
  },
  directory: () => request<{ people: User[]; teams: NamedRef[] }>('/directory'),
  admin: {
    people: () => request<Person[]>('/admin/people'),
    addMember: (body: { email: string; name: string; title?: string; tenant_role?: Role | null }) =>
      request<Person[]>('/admin/people', send('POST', body)),
    patch: (
      membershipId: string,
      body: {
        active?: boolean
        tenant_role?: Role | null
        clear_tenant_role?: boolean
        expires_on?: string
      },
    ) => request<Person[]>(`/admin/people/${membershipId}`, send('PATCH', body)),
    seats: () => request<Seats>('/admin/seats'),
    activity: () => request<Activity[]>('/admin/activity'),
  },
}
