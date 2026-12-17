// Types et appels du domaine « budget » (A3.2, mêmes domaines que le serveur).
import { ifMatch, request, send } from './client'
import type { NamedRef } from './core'
import type { CompanyKind } from './identity'

export type BudgetSection = 'investment' | 'operating'

export type OrderStatus = 'ordered' | 'closed' | 'cancelled'

export interface BudgetRow {
  fiscal_year: number
  section: BudgetSection | 'unassigned'
  planned: number
  committed: number
  spent: number
  /** Mandaté (0.5.0) : factures payées, à leur date de paiement */
  paid?: number
  available: number
}

export interface BudgetLineItem {
  id: string
  version?: number
  section: BudgetSection
  fiscal_year: number
  label: string
  amount: number
  committed: number
  /** Disponible (0.5.0) : prévu − engagé ; négatif, la ligne est dépassée */
  available?: number
  /** Imputation comptable (facultative) */
  chapter?: string | null
  nature?: string | null
  function_code?: string | null
  /** Référence du fichier importé (0.5.1) */
  external_ref?: string | null
}

/** Un exercice de l'échéancier : CP voté, reports, CP en vigueur, engagé, réalisé, mandaté */
export interface CreditRow {
  fiscal_year: number
  /** CP en vigueur : voté, plus les reports reçus, moins les reports faits */
  amount: number
  voted?: number
  carried_in?: number
  carried_out?: number
  committed: number
  spent: number
  paid?: number
  /** CP en vigueur − mandaté */
  remaining?: number
  /** Ce qu'on peut encore reporter vers l'exercice suivant */
  carry_room?: number
  /** Engagé au-delà du CP de l'exercice */
  over?: number
}

/** Report de crédits non consommés d'un exercice au suivant (0.5.1) */
export interface Carryover {
  id: string
  from_year: number
  to_year: number
  amount: number
  reason: string
  created_by: string
  created_at: string
}

/**
 * Autorisation de programme et échéancier de crédits de paiement (public), ou enveloppe
 * pluriannuelle et ses tranches (privé, sur un programme, 0.5.1)
 */
export interface Authorisation {
  id: string
  reference: string
  amount: number
  voted_on: string | null
  updated_by: string
  credits: CreditRow[]
  credits_total: number
  unscheduled: number
  committed?: number
  spent: number
  paid?: number
  /** AP − mandaté */
  remaining: number
  /** Engagé au-delà de l'AP */
  over_ap?: number
  carryovers?: Carryover[]
  /** Programme : opérations couvertes, confidentielles, non lues, et celles qui ont leur AP propre */
  coverage?: {
    covered: number
    confidential: number
    unread: number
    own: { id: string; name: string; reference: string }[]
    own_hidden: number
  } | null
}

/** Une ligne du fichier importé et ce qui en est (ou en serait) fait */
export interface BudgetImportRow {
  sheet: 'lines' | 'orders' | 'invoices'
  row: number
  reference: string | null
  status: 'created' | 'updated' | 'same' | 'refused'
  detail: string | null
  warning: string | null
}

/** Rapport d'un import de budget : à blanc (`applied` faux) ou fait (0.5.1) */
export interface BudgetImportReport {
  applied: boolean
  ready: number
  refused: number
  warned: number
  sheets: Record<string, { created: number; updated: number; same: number; refused: number }>
  rows: BudgetImportRow[]
}

/** Un montant en HT, TVA et TTC (lot AC) */
export interface VatSplit {
  ht: number
  vat: number
  ttc: number
}

export interface InvoiceItem {
  id: string
  /** Code lisible (1.2.1) */
  code?: string | null
  number: string
  amount: number
  vat_rate?: number
  vat?: VatSplit
  invoice_date: string
  /** Datée après aujourd'hui (0.5.0) */
  future?: boolean
  paid_on: string | null
  external_ref?: string | null
}

export interface OrderItem {
  id: string
  /** Code lisible (1.2.1) */
  code?: string | null
  number: string
  label: string
  amount: number
  vat_rate?: number
  vat?: VatSplit
  ordered_on: string
  /** Exercice de l'engagement (0.5.0) : celui de sa ligne par défaut */
  fiscal_year?: number | null
  status: OrderStatus
  budget_line_id: string | null
  company: NamedRef | null
  contract: { id: string; reference: string; title: string } | null
  invoiced: number
  committed: number
  invoices: InvoiceItem[]
  subcontracts?: SubcontractItem[]
  external_ref?: string | null
}

/** Sous-traitant déclaré sur une commande */
export interface SubcontractItem {
  id: string
  name: string
  siret: string | null
  scope: string
  amount: number
  direct_payment: boolean
  direct_payment_expected: boolean
  accepted_on: string | null
}

export interface CreditControl {
  mode: 'off' | 'warn' | 'block'
  /** Faux sans le budget détaillé : le réglage ne s'affiche pas */
  available: boolean
}

export interface Budget {
  project_id: string
  sector: 'public' | 'private'
  labels: Record<BudgetSection | 'unassigned', string>
  unit: 'TTC' | 'HT'
  can_edit: boolean
  manual: boolean
  planned: number
  committed: number
  spent: number
  paid?: number
  /** Contrôle des crédits de l'organisation (0.5.0) */
  credit_control?: 'off' | 'warn' | 'block'
  /** Avertissement du geste qui vient d'être fait (dépassement en mode « avertir ») */
  warning?: string | null
  rows: BudgetRow[]
  vat_totals?: { committed_ht: number; committed_ttc: number; spent_ht: number; spent_ttc: number }
  lines: BudgetLineItem[]
  orders: OrderItem[]
  suppliers: NamedRef[]
  contracts: { id: string; reference: string; title: string; company_id: string }[]
  authorisation?: Authorisation | null
  can_manage_ap?: boolean
  /** Importer un fichier (0.5.1) : qui modifie le budget, budget détaillé actif */
  can_import?: boolean
}

/** Onglet Budget d'un programme (0.5.0, lot 5) : le cumul de ses sous-projets, en lecture */
export interface ProgrammeBudget {
  project_id: string
  unit: 'TTC' | 'HT'
  labels: Record<BudgetSection | 'unassigned', string>
  projects: { id: string; code?: string | null; name: string; status: string; planned: number; committed: number; spent: number; paid: number }[]
  /** Sous-projets confidentiels : comptés, jamais nommés */
  confidential: { count: number; planned: number; committed: number; spent: number } | null
  /** Sous-projets non lus : hors du cumul, qui est alors partiel */
  unread: number
  /** Sous-projets en brouillon, hors du cumul une fois le programme lancé */
  drafts?: number
  planned: number
  committed: number
  spent: number
  paid: number
  rows: BudgetRow[]
}

export interface Supplier {
  id: string
  name: string
  /** Fournisseur ou partenaire (0.1.3) ; personnes rattachées (prestataires, invités) */
  kind?: CompanyKind
  people?: number
  siret: string | null
  contact_name: string | null
  contact_email: string | null
  contact_phone: string | null
}

export interface ContractAmendment {
  id: string
  number: number
  kind: 'amendment' | 'renewal'
  signed_on: string
  end_date: string | null
  note: string | null
  amount_delta?: number | null
}

export interface ContractItem {
  id: string
  /** Code lisible (1.2.1) */
  code?: string | null
  reference: string
  title: string
  company: NamedRef
  start_date: string | null
  end_date: string | null
  state: 'open' | 'near' | 'reached'
  expired: boolean
  amount_max?: number | null
  /** Montant initial, avant avenants ; variation cumulée en % */
  amount_initial?: number | null
  change_pct?: number | null
  end_initial?: string | null
  amendments?: ContractAmendment[]
  consumed?: number
  notes?: string | null
  projects?: { id: string; code?: string | null; name: string; committed: number }[]
  others?: number
  /** Une part de l'engagé vient de projets dont la personne ne voit pas les montants */
  partial?: boolean
}

export interface Procurement {
  can_manage: boolean
  can_add_supplier: boolean
  can_see_amounts?: boolean
  sector: 'public' | 'private'
  unit: 'TTC' | 'HT'
  suppliers: Supplier[]
  /** Partenaires (0.1.3) : AMO, autres organisations, clients, entreprises des invités */
  partners?: Supplier[]
  contracts: ContractItem[]
  /** Coordonnées des fournisseurs retirées pour ce profil (lecteur) */
  contacts_hidden?: boolean
}

export interface SupplierInput {
  name: string
  siret?: string | null
  contact_name?: string | null
  contact_email?: string | null
  contact_phone?: string | null
  kind?: CompanyKind
}

export interface ContractInput {
  company_id: string
  reference: string
  title: string
  start_date?: string | null
  end_date?: string | null
  amount_max?: number | null
  notes?: string | null
}

export const budgetApi = {
  budget: {
    get: (projectId: string) => request<Budget>(`/projects/${projectId}/budget`),
    programme: (projectId: string) => request<ProgrammeBudget>(`/projects/${projectId}/budget/programme`),
    /** Classeur Excel (0.5.0, lot 4) : d'un projet, ou de tout le portefeuille lisible */
    xlsx: (projectId: string) => request<Blob>(`/projects/${projectId}/budget.xlsx`, {}, 'blob'),
    portfolioXlsx: () => request<Blob>('/portfolio/budget.xlsx', {}, 'blob'),
    /** Contrôle des crédits à la commande (0.5.0, lot 3), réglé par l'administration */
    creditControl: () => request<CreditControl>('/admin/credit-control'),
    setCreditControl: (mode: CreditControl['mode']) => request<CreditControl>('/admin/credit-control', send('PUT', { mode })),
    setAuthorisation: (
      projectId: string,
      body: { reference: string; amount: number; voted_on: string | null; credits: { fiscal_year: number; amount: number }[] },
    ) => request<Budget>(`/projects/${projectId}/authorisation`, send('PUT', body)),
    removeAuthorisation: (projectId: string) => request<Budget>(`/projects/${projectId}/authorisation`, send('DELETE')),
    carryOver: (projectId: string, body: { from_year: number; amount: number; reason: string }) =>
      request<Budget>(`/projects/${projectId}/authorisation/carryovers`, send('POST', body)),
    cancelCarryover: (id: string) => request<Budget>(`/carryovers/${id}`, send('DELETE')),
    importTemplate: (projectId: string) => request<Blob>(`/projects/${projectId}/budget/import-template.xlsx`, {}, 'blob'),
    /** Essai à blanc (`apply` faux), puis import confirmé du même fichier */
    importFile: (projectId: string, file: File, apply: boolean) => {
      const form = new FormData()
      form.append('file', file, file.name)
      form.append('apply', apply ? 'true' : 'false')
      return request<BudgetImportReport>(`/projects/${projectId}/budget/import`, { method: 'POST', body: form })
    },
    addLine: (
      projectId: string,
      body: { section: BudgetSection; fiscal_year: number; label: string; amount: number; chapter?: string | null; nature?: string | null; function_code?: string | null; reason?: string },
    ) =>
      request<Budget>(`/projects/${projectId}/budget/lines`, send('POST', body)),
    patchLine: (id: string, body: Partial<{ section: BudgetSection; fiscal_year: number; label: string; amount: number; chapter: string; nature: string; function_code: string; reason: string }>) =>
      request<Budget>(`/budget-lines/${id}`, send('PATCH', body)),
    removeLine: (id: string, version?: number, reason?: string) => request<Budget>(`/budget-lines/${id}`, ifMatch(send('DELETE', reason ? { reason } : undefined), version)),
    addOrder: (
      projectId: string,
      body: { number: string; label: string; amount: number; vat_rate?: number; ordered_on: string; budget_line_id?: string | null; company_id?: string | null; contract_id?: string | null },
    ) => request<Budget>(`/projects/${projectId}/orders`, send('POST', body)),
    patchOrder: (id: string, body: Partial<{ label: string; amount: number; vat_rate: number; status: OrderStatus; budget_line_id: string | null; fiscal_year: number | null }>) =>
      request<Budget>(`/orders/${id}`, send('PATCH', body)),
    removeOrder: (id: string) => request<Budget>(`/orders/${id}`, send('DELETE')),
    addInvoice: (orderId: string, body: { number: string; amount: number; vat_rate?: number | null; invoice_date: string; paid_on?: string | null }) =>
      request<Budget>(`/orders/${orderId}/invoices`, send('POST', body)),
    addSubcontract: (orderId: string, body: { name: string; siret?: string | null; scope: string; amount: number; direct_payment?: boolean | null; accepted_on?: string | null }) =>
      request<Budget>(`/orders/${orderId}/subcontracts`, send('POST', body)),
    patchSubcontract: (id: string, body: Partial<{ direct_payment: boolean; accepted_on: string | null; amount: number }>) =>
      request<Budget>(`/subcontracts/${id}`, send('PATCH', body)),
    removeSubcontract: (id: string) => request<Budget>(`/subcontracts/${id}`, send('DELETE')),
    payInvoice: (id: string, paid_on: string | null) => request<Budget>(`/invoices/${id}`, send('PATCH', { paid_on })),
    removeInvoice: (id: string) => request<Budget>(`/invoices/${id}`, send('DELETE')),
  },
  procurement: {
    get: () => request<Procurement>('/procurement'),
    addSupplier: (body: SupplierInput) => request<Procurement>('/suppliers', send('POST', body)),
    patchSupplier: (id: string, body: SupplierInput) => request<Procurement>(`/suppliers/${id}`, send('PATCH', body)),
    addContract: (body: ContractInput) => request<Procurement>('/contracts', send('POST', body)),
    patchContract: (id: string, body: ContractInput) => request<Procurement>(`/contracts/${id}`, send('PATCH', body)),
    addAmendment: (
      contractId: string,
      body: { kind: 'amendment' | 'renewal'; signed_on: string; amount_delta?: number | null; end_date?: string | null; note?: string | null },
    ) => request<Procurement>(`/contracts/${contractId}/amendments`, send('POST', body)),
    removeAmendment: (id: string) => request<Procurement>(`/amendments/${id}`, send('DELETE')),
    setSector: (sector: 'public' | 'private', currency?: string) => request<Procurement>('/admin/sector', send('PUT', currency ? { sector, currency } : { sector })),
  },
}

// --- Recettes et subventions (0.3.0) ---

export type FundingKind = 'grant' | 'revenue' | 'other'
export type FundingStatus = 'expected' | 'granted' | 'received'

export interface FundingItem {
  id: string
  kind: FundingKind
  status: FundingStatus
  label: string
  source: string | null
  fiscal_year: number | null
  amount: number
  created_by: string
  created_at: string
}

export interface Funding {
  items: FundingItem[]
  kinds: Record<FundingKind, string>
  expected: number
  granted: number
  received: number
  planned: number
  remaining: number
  can_edit: boolean
}

export const fundingApi = {
  funding: {
    get: (projectId: string) => request<Funding>(`/projects/${projectId}/funding`),
    add: (projectId: string, body: { kind: FundingKind; label: string; source: string | null; fiscal_year: number | null; amount: number }) =>
      request<Funding>(`/projects/${projectId}/funding`, send('POST', body)),
    update: (id: string, body: { status?: FundingStatus; amount?: number }) => request<Funding>(`/funding/${id}`, send('PATCH', body)),
    remove: (id: string) => request<Funding>(`/funding/${id}`, send('DELETE')),
  },
}
