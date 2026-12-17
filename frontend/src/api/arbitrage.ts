// Types et appels du domaine « arbitrage » (A3.2, mêmes domaines que le serveur).
import { request, send } from './client'
import type { DecisionContextProjects } from './portfolio'
import type { Project } from './projects'

export type PeakState = 'planned' | 'protected' | 'suspended' | 'stopped' | 'done' | 'unplannable'

export interface PeakAction {
  action: 'suspend' | 'stop' | 'resume' | 'slow'
  until?: string | null
}

export interface PeakExtra {
  key: string
  name: string
  team_id: string
  days_per_month: number
  months: number
  start?: string | null
  rank: number
  /** Budget estimé (0.5.1) : réparti au prorata de la charge ; vide, la demande pèse sur la charge seule */
  budget?: number | null
  /** Projet que la demande remplace (0.5.2, « Remplacer par… ») : arrêté dans le scénario */
  replaces?: string | null
}

/** Sur quoi reposent les chiffres (0.5.2) : charge, budget, dates ; partiels sous le seuil */
export interface PeakCoverage {
  projects: number
  with_load: number
  share: number
  with_budget?: number
  budget_share?: number
  with_dates?: number
  dates_share?: number
  hidden?: number
  threshold?: number
  partial?: boolean
  extras?: { name: string; budgeted: boolean; budget: number | null }[]
}

/** Renfort de capacité propre à un scénario (prestataire, intérim, prêt) */
export interface PeakBoost {
  key: string
  team_id: string
  start: string
  months: number
  days_per_month: number
  daily_rate?: number | null
  label?: string | null
}

export interface PeakScenario {
  boosts?: PeakBoost[]
  order: string[]
  actions: Record<string, PeakAction>
  extras: PeakExtra[]
}

export interface PeakProject {
  id: string
  /** Code lisible (0.8.4) : « P-12 », « T-4 »… ; aucun pour un objet masqué */
  code?: string | null
  /** Projets dont celui-ci attend la fin (dépendances fin → début) */
  after?: { id: string; name: string }[]
  rank: number
  name: string
  masked: boolean
  kind: Project['kind']
  children: number
  status: Project['status']
  suspended_until: string | null
  planned_start: string | null
  planned_end: string | null
  start: string | null
  end: string | null
  baseline_start: string | null
  baseline_end: string | null
  delta_weeks: number | null
  state: PeakState
  protected: boolean
  no_load: boolean
  /** Non planifiable : dernier mois où il occupe une équipe, et jours restant hors horizon */
  placed_until?: string | null
  beyond_days?: number | null
  /** Jalon protégé prévu après sa date due */
  protected_risk?: boolean
}

/** Décision rejouable (étape 4) : un arbitrage validé */
export interface DecisionItem {
  id: string
  created_at: string
  author: string | null
  reason: string | null
  name: string | null
  replayable: boolean
}

export interface ReplayRow {
  id: string | null
  /** Code du projet (1.2.1), seulement s'il est lu */
  code?: string | null
  name: string
  then_end: string | null
  now_end: string | null
  then_state: string | null
  now_state: string | null
  gap_weeks: number | null
  verdict: 'held' | 'slipped' | 'ahead' | 'stopped' | 'suspended' | 'done' | 'new' | 'hidden' | 'unknown'
}

export interface Replay {
  decision: DecisionItem
  sentence: string
  then: {
    date: string
    conflicts: number
    unplannable: number | null
    hypotheses: { key: string; text: string; warn?: boolean }[]
    coverage: { projects: number; with_load: number; share: number } | null
    options: { name: string; text: string | null; chosen: boolean }[]
    boost_days: number
    complete: boolean
  }
  now: { date: string; conflicts: number; unplannable: number; hypotheses: { key: string; text: string; warn?: boolean }[]; coverage: { projects: number; with_load: number; share: number } }
  rows: ReplayRow[]
  changes: { tag: string; text: string }[]
}

/** Scénario Peak gardé pour être rouvert et comparé */
export interface SavedScenario {
  id: string
  name: string
  note: string | null
  author: string | null
  created_at: string
  scenario: PeakScenario
  can_delete: boolean
}

export interface PeakView {
  months: string[]
  teams: {
    id: string
    name: string
    capacity: number
    gross: number
    reserve_pct: number
    /** Maintenance et demandes récurrentes (E11), jours par mois, déduites après la réserve */
    recurring_days?: number
    load: number[]
    /** Mois par mois (congés, renforts) : capacité brute, nette, et mois ajustés avec leur motif */
    months_gross?: number[]
    months_capacity?: number[]
    adjusted?: Record<string, { days: number; note: string | null; by: string | null }>
    /** Responsable d'équipe (N22) : les autres équipes cumulées en une ligne (leur nombre), sans nom */
    aggregate?: number
  }[]
  projects: PeakProject[]
  extras: { key: string; state: PeakState; start: string | null; end: string | null }[]
  /** Conflit = une équipe × un mois en surcharge ; project_ids alignés sur projects, null si non visible */
  conflicts: { team: string; month: string; overflow: number; projects: string[]; project_ids?: (string | null)[] }[]
  /** unplannable compte aussi les demandes insérées ; unplannable_extras les isole */
  summary: { shifted: number; delay_weeks: number; gain_weeks: number; conflicts: number; unplannable: number; unplannable_extras?: number; boost_days?: number; boost_cost?: number | null }
  /** Dépendances entre projets non tenues */
  dependencies?: { project: string; project_code?: string | null; after: string; after_code?: string | null; reason: 'blocked' | 'overlap' | 'cycle' | 'undetermined'; text: string }[]
  /** Ce que le calcul suppose (warn : à vérifier) et la part des projets à charge déclarée */
  hypotheses?: { key: string; text: string; warn?: boolean }[]
  coverage?: PeakCoverage
  /** `extras` (0.5.1) : part des demandes simulées dans le scénario */
  budget: { year: string; baseline: number; scenario: number; extras?: number }[] | null
  baseline: { created_at: string; author: string | null; reason: string | null } | null
  can_simulate: boolean
  can_validate: boolean
}


export type ArbitrationStatus = 'pending' | 'decided' | 'deferred' | 'withdrawn'

export interface ArbitrationOption {
  label: string
  delay?: string | null
  cost?: string | null
  load?: string | null
}

export interface ArbitrationItem {
  id: string
  /** Code lisible (1.2.1) */
  code?: string | null
  project_id: string
  project: string
  project_code?: string | null
  requester: string
  recipient: string
  recipient_id: string | null
  /** Adressé à une instance (0.5.3) : `recipient` est son nom ; il se rend en séance */
  body_id?: string | null
  /** Demande d'investissement (0.8.2) et son montant, vide pour qui ne voit pas les montants */
  kind?: 'decision' | 'investment'
  amount?: number | null
  question: string
  options: ArbitrationOption[]
  recommended: number | null
  rationale: string | null
  due_date: string
  late: boolean
  status: ArbitrationStatus
  chosen: number | null
  answer: string | null
  answered_at: string | null
  decision_id: string | null
  meeting_id: string | null
  created_at: string
  can_answer: boolean
  can_withdraw: boolean
  /** Changer de destinataire (0.6.1) : le demandeur ou le responsable, une personne seulement */
  can_reassign?: boolean
}

export interface ArbitrationDraft {
  recipient_id: string | null
  /** Adressé à une instance (0.5.3, option activée) : à la place d'une personne */
  body_id?: string | null
  /** Demande d'investissement (0.8.2) : options fixes, montant demandé */
  kind?: 'decision' | 'investment'
  amount?: number | null
  question: string
  options: ArbitrationOption[]
  recommended: number | null
  rationale: string | null
  due_date: string
}

export const arbitrageApi = {
  arbitrations: {
    list: (projectId: string) => request<ArbitrationItem[]>(`/projects/${projectId}/arbitrations`),
    recipients: (projectId: string) =>
      request<{ id: string; name: string; title: string | null }[]>(`/projects/${projectId}/arbitrations/recipients`),
    add: (projectId: string, body: ArbitrationDraft) => request<ArbitrationItem>(`/projects/${projectId}/arbitrations`, send('POST', body)),
    answer: (id: string, body: { outcome: 'decided' | 'deferred'; option?: number | null; answer?: string | null }) =>
      request<ArbitrationItem>(`/arbitrations/${id}/answer`, send('POST', body)),
    withdraw: (id: string) => request<ArbitrationItem>(`/arbitrations/${id}/withdraw`, send('POST')),
    reassign: (id: string, recipientId: string) => request<ArbitrationItem>(`/arbitrations/${id}/recipient`, send('POST', { recipient_id: recipientId })),
    mine: () => request<ArbitrationItem[]>('/me/arbitrations'),
  },
  peak: {
    get: () => request<PeakView>('/peak'),
    simulate: (scenario: PeakScenario) => request<PeakView>('/peak/simulate', send('POST', scenario)),
    decisions: () => request<DecisionItem[]>('/peak/decisions'),
    /** Projets d'un signal (Spot, tableau de bord), relus avec les droits de la personne */
    context: (ids: string[]) => request<DecisionContextProjects>(`/peak/context?ids=${ids.map(encodeURIComponent).join(',')}`),
    replay: (id: string) => request<Replay>(`/peak/decisions/${id}`),
    /** Comparaison en Excel : le plan validé et jusqu'à trois scénarios gardés (lot EF) */
    xlsx: (scenarioIds: string[]) =>
      request<Blob>(`/peak/export.xlsx?scenarios=${scenarioIds.map(encodeURIComponent).join(',')}`, {}, 'blob'),
    /** Scénario en cours, envoyé tel qu'à l'écran et jamais enregistré (0.5.2) */
    xlsxCurrent: (scenario: PeakScenario, scenarioIds: string[] = []) =>
      request<Blob>('/peak/export.xlsx', send('POST', { scenario, scenarios: scenarioIds }), 'blob'),
    scenarios: {
      list: () => request<SavedScenario[]>('/peak/scenarios'),
      save: (body: { name: string; note?: string | null; scenario: PeakScenario }) =>
        request<SavedScenario>('/peak/scenarios', send('POST', body)),
      remove: (id: string) => request<void>(`/peak/scenarios/${id}`, send('DELETE')),
    },
    /** Capacité brute d'une équipe pour un mois ; days vide : valeur habituelle */
    capacity: (body: { team_id: string; month: string; days: number | null; note?: string | null }) =>
      request<void>('/peak/capacity', send('PUT', body)),
    validate: (scenario: PeakScenario & { reason?: string; name?: string | null; options?: { name: string; text?: string | null; chosen: boolean }[] }) =>
      request<PeakView>('/peak/validate', send('POST', scenario)),
  },
}
