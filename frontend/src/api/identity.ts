// Types et appels du domaine « identity » (A3.2, mêmes domaines que le serveur).
import { lang } from '../lib/i18n'
import { request, send } from './client'
import type { DiscussionMode, DiscussionTool } from './collaboration'
import type { AntivirusSetting } from './organisation'

export type AccountType = 'member' | 'guest' | 'vendor'

export type Role = 'reader' | 'contributor' | 'manager' | 'pilot' | 'admin'

export type CompanyKind = 'supplier' | 'partner'

export interface Company {
  id: string
  name: string
  kind: CompanyKind
}

export interface User {
  id: string
  name: string
  email: string
  title: string | null
}

export interface Me {
  user: User
  tenant: string
  /** Langue enregistrée dans le compte (lot LA, rc.21) ; vide : celle du navigateur */
  /** Auditeur de la console (lot AU3, rc.21) : lecture seule */
  platform_read_only?: boolean
  language?: 'fr' | 'en' | null
  /** Secteur et devise de l'organisation (lot PB, rc.20) */
  sector?: 'public' | 'private'
  currency?: string
  account_type: AccountType
  company: Company | null
  expires_on: string | null
  tenant_role: Role | null
  /** Rôle le plus élevé reçu (toutes portées) : choisit le menu et l'accueil, jamais un droit */
  top_role?: Role | null
  is_admin: boolean
  is_member: boolean
  can_arbitrate: boolean
  /** Ouvrir Arbitrage en lecture et simulation : pilotes et responsables d'équipe (E12) */
  can_read_peak?: boolean
  /** Comités de portefeuille (E4) : direction et pilotes */
  can_read_committees?: boolean
  /** Membre d'au moins une équipe (0.1.8) : la page Équipes lui est proposée */
  in_team?: boolean
  /** Demandeur d'au moins une demande en cours (N41, 0.2.4) : « Demandes » dans la barre du bas */
  has_open_requests?: boolean
  /** Gère ou lit les marchés, ou lit un projet passé sur un marché (P7, 0.6.5) : Achats au menu */
  reads_procurement?: boolean
  /** Compétences saisies pour la personne (P7, 0.6.5) : Compétences au menu d'un contributeur */
  has_skills?: boolean
  demo: boolean
  /** Organisation de démonstration (partagée) ; `demo` : le serveur offre la démonstration */
  demo_organisation?: boolean
  /** Opérateur de la plateforme (console des organisations) */
  platform_admin: boolean
  /** Modules masqués par l'organisation (préréglage Équipe, Structure ou Portefeuille) */
  hidden_modules?: string[]
  /** Style proposé par l'organisation (0.1.2) ; vide : celui de l'application */
  proposed_style?: 'registre' | 'pilotage' | 'editorial' | 'tech' | null
  /** Organisations où la personne peut se connecter ; plus d'une : elle peut en changer */
  organisations?: { id: string; name: string; current: boolean }[]
  /** Discussions de l'organisation (lot DK) : fils internes seuls, ou outil délégué */
  discussion_mode?: DiscussionMode
  discussion_tool?: DiscussionTool | null
  /** Second facteur (lot EK) : actif sur le compte ; administration fermée faute de second facteur */
  second_factor_enabled?: boolean
  second_factor_due?: boolean
  /** Double facteur exigé de toute l’organisation, à poser avant tout autre écran (0.2.6) */
  second_factor_enroll_due?: boolean
  /** Accès accompagné (0.2.6) : fin du sien ; pour l’administration, ceux en cours */
  assisted_until?: string | null
  assisted_open?: { name: string; until: string }[]
  /** Heures sans activité avant la fermeture de la session (RGAA 13.1, 0.9.2) ; 0 : sans limite */
  session_idle_hours?: number
}

export interface Persona {
  user: User
  account_type: AccountType
  company: string | null
  summary: string
  /** Organisation de démonstration et son préréglage */
  organisation?: string | null
  preset?: string | null
  /** Profil recommandé à l'entrée de la démonstration : ce qu'il permet de voir */
  recommended?: string | null
  /** Groupe « formation » : stagiaire d'un binôme, avec le projet qu'il monte */
  group?: string | null
  practice?: string | null
  /** Langue de l'organisation de démonstration (rc.20) : l'écran ne montre que la sienne */
  lang?: 'fr' | 'en'
}

/** Connexion de gestion (rc.22, lot CD) : Réglages › Hébergement */
export type HostingScope = 'observer' | 'alerter' | 'assister' | 'operer'

export type HostingGrant = {
  scope: HostingScope
  description: string
  state: 'none' | 'requested' | 'granted' | 'refused' | 'revoked' | 'config'
  note: string | null
  requested_at: string | null
  decided_at: string | null
  decided_by: string | null
}

export type HostingView = {
  token: { active: boolean; created_at: string | null; created_by: string | null; last_used_at: string | null; from_config: boolean }
  scopes: HostingGrant[]
  journal: { at: string; kind: string; scope: string | null; detail: string; by: string | null }[]
}

export interface AssistedAccess {
  membership_id: string
  name: string
  email: string
  role: string
  until: string
  open: boolean
}

export type SsoKind = 'entra' | 'proconnect' | 'oidc'

export interface SsoButton {
  id: string
  label: string
  kind: SsoKind
}

export interface SsoProvider {
  id: string
  kind: SsoKind
  label: string
  issuer: string
  client_id: string
  has_secret: boolean
  scopes: string
  allowed_domains: string | null
  auto_create: boolean
  /** Le fournisseur garantit les adresses (liaison par courriel sans « email_verified ») */
  trust_email: boolean
  /** Connexion unique obligatoire pour les domaines acceptés */
  required: boolean
  enabled: boolean
  updated_by: string | null
  /** Fin d'accès sans SCIM (0.6.1) : durée d'une session ouverte par ce fournisseur, en heures */
  session_hours: number
  /** Comptes créés à la première connexion */
  account_type: AccountType
  company_id: string | null
}

/** Groupe de l'annuaire relié à un rôle et, ou, à une équipe (0.6.1) */
export interface SsoGroupMap {
  id: string
  group_id: string
  label: string
  role: Role | null
  team_id: string | null
  team: string | null
}

export interface SsoInput {
  kind: SsoKind
  label: string
  issuer: string
  client_id: string
  client_secret?: string | null
  scopes?: string | null
  allowed_domains?: string | null
  auto_create: boolean
  trust_email?: boolean
  required?: boolean
  enabled: boolean
  session_hours?: number
  account_type?: AccountType
  company_id?: string | null
}

export interface SsoSetup {
  providers: SsoProvider[]
  redirect_uri: string
  secret_ready: boolean
}

export interface SessionItem {
  id: string
  user: string
  method: string | null
  ip: string | null
  user_agent: string | null
  created_at: string
  last_seen_at: string | null
  expires_at: string
  current: boolean
}

export interface LoginEventItem {
  id: string
  kind: 'login' | 'failure' | 'logout' | 'revoked' | 'platform'
  name: string | null
  method: string | null
  detail: string | null
  ip: string | null
  user_agent: string | null
  created_at: string
}

export interface LoginBurst {
  scope: 'account' | 'organisation'
  name: string | null
  count: number
  start: string
}

export interface SecurityView {
  sessions: SessionItem[]
  events: LoginEventItem[]
  failures_24h: number
  /** Rafales d'échecs de connexion (lot EK) et seuils appliqués */
  bursts?: LoginBurst[]
  burst_rule?: { minutes: number; account: number; organisation: number }
  second_factor?: { required: boolean; admins_without: string[]; exempt: boolean; evaluation?: boolean; everyone?: boolean; members_without?: number } | null
  /** Fichiers à macros refusés au dépôt (0.2.6) */
  macro_files_refused?: boolean
  /** Dernière sauvegarde de l'installation (E24) ; absente si l'installation ne la relève pas */
  backup?: { tracked?: boolean; last_at: string | null; late: boolean; remote_at: string | null; no_copy?: boolean } | null
  certificate?: { mode?: string | null; name?: string | null; expires_at: string | null; days: number | null; warn: boolean } | null
}

/** Second facteur de la personne connectée (lot EK) */
export interface SecondFactorStatus {
  enabled: boolean
  enabled_at: string | null
  required: boolean
  satisfied: boolean
  exempt: boolean
  recovery_left: number
  /** Passkeys de la personne (0.7.0) : elles valent second facteur */
  passkeys: number
}

/** Passkey de la personne connectée (0.7.0) */
export interface PasskeyItem {
  id: string
  name: string
  created_at: string
  last_used_at: string | null
  algorithm: number
}

export interface PasskeysView {
  items: PasskeyItem[]
  /** Ajouter est possible ici (ni démonstration, ni adresse publique inadaptée) */
  available: boolean
  /** La session a passé le second facteur : ajouter ou retirer ne demande rien de plus */
  fresh: boolean
  maximum: number
}

/** Défi d'une cérémonie : `publicKey` va tel quel à `lib/webauthn` */
export interface PasskeyOptions {
  challenge_id: string
  publicKey: Record<string, unknown>
}

export interface SecondFactorStart {
  secret: string
  uri: string
  qr_svg: string
}

export interface SecondFactorCodes {
  status: SecondFactorStatus
  recovery_codes: string[]
}

/** Messagerie du serveur (0.2.3, A6-A7) : sans identifiant ni mot de passe */
export interface MailState {
  configured: boolean
  host?: string | null
  port?: number | null
  security?: string | null
  sender?: string | null
  authenticated: boolean
}

export interface MailTestResult {
  ok: boolean
  message: string
}

export interface BackupPhraseState {
  applicable: boolean
  confirmed_at: string | null
  reminder: boolean
}

// --- Formation (0.3.1, E39) ---

export type TrainingProfile = 'reader' | 'contributor' | 'manager'

export interface TrainingAccount {
  id: string
  name: string
  email: string
  role: TrainingProfile
  created_at: string
}

export interface TrainingLink {
  account_id: string
  name: string
  /** Lien de connexion à remettre au stagiaire : montré une seule fois */
  link: string
}

export interface TrainingState {
  sessions: { name: string; accounts: TrainingAccount[] }[]
  links: TrainingLink[]
}


// --- API publique et assistants extérieurs (0.3.2) ---

export type ApiScope = 'read' | 'write'

export interface ApiTokenOut {
  id: string
  name: string
  prefix: string
  scope: ApiScope
  created_at: string
  expires_at: string
  revoked_at: string | null
  last_used_at: string | null
  user?: string | null
  active: boolean
}

export interface ApiUsageOut {
  at: string
  user?: string | null
  token: string
  channel: 'api' | 'mcp'
  method: string
  path: string
  tool: string | null
  refused: string | null
}

export interface ApiMemberOut {
  user_id: string
  name: string
  allowed_until: string | null
  charter_at: string | null
  tokens: number
}

/** Politique de l'organisation (0.3.3) : interdit, outils de l'entreprise seulement, outils externes permis. */
export type ApiPolicy = 'off' | 'internal' | 'external'

export interface OAuthAppOut {
  id: string
  client_id: string
  name: string
  kind: 'declared' | 'dynamic'
  redirect_uris: string[]
  confidential: boolean
  blocked: boolean
  /** Application enregistrée seule (1.0.4) : demandée, en attente, ou approuvée */
  approval?: 'pending' | 'approved' | null
  users: number
  created_at: string
}

export interface OAuthGrantOut {
  id: string
  app: string
  app_id: string
  user?: string | null
  scope: ApiScope
  created_at: string
  expires_at: string
  last_used_at: string | null
  active: boolean
}

export interface ApiAdminOut {
  enabled: boolean
  available: boolean
  policy: ApiPolicy
  read_only: boolean
  exclude_confidential: boolean
  max_days: number
  networks: string
  internal_tokens: boolean
  members: ApiMemberOut[]
  tokens: ApiTokenOut[]
  usage: ApiUsageOut[]
  apps: OAuthAppOut[]
  grants: OAuthGrantOut[]
}

export interface ApiPolicyIn {
  policy?: ApiPolicy
  read_only?: boolean
  exclude_confidential?: boolean
  max_days?: number
  networks?: string
  internal_tokens?: boolean
}

export interface MyApiOut {
  enabled: boolean
  allowed_until: string | null
  charter_at: string | null
  charter: string
  charter_version: string
  blocked: string | null
  tokens: ApiTokenOut[]
  usage: ApiUsageOut[]
  max_days: number
  personal_blocked?: string | null
  write_allowed?: boolean
  grants?: OAuthGrantOut[]
}

export interface ApiTokenCreated {
  token: string
  item: ApiTokenOut
}

export interface OAuthAppCreated {
  client_id: string
  client_secret: string | null
  admin: ApiAdminOut
}

/** Demande d'autorisation d'une application, telle qu'elle arrive sur l'écran de consentement. */
export interface AuthorizeRequest {
  client_id: string
  redirect_uri: string
  code_challenge: string
  state?: string | null
  scope?: string | null
  resource?: string | null
}

export interface ConsentOut {
  app: { name: string; kind: 'declared' | 'dynamic'; redirect_host: string; first_seen: string; users: number }
  organisation: string
  other_organisations: number
  scope: ApiScope
  write_allowed: boolean
  days: number
  refusal: string | null
}

const consentQuery = (r: AuthorizeRequest) =>
  new URLSearchParams(Object.entries(r).filter(([, v]) => v != null && v !== '') as [string, string][]).toString()


/** Invitation reçue d'une autre organisation, à accepter ou refuser (1.0.4) */
export interface ReceivedInvitation {
  id: string
  organisation: string
  account_type: string
  invited_at: string | null
}

export const identityApi = {
  invitations: {
    received: () => request<ReceivedInvitation[]>('/me/invitations'),
    accept: (id: string) => request<ReceivedInvitation[]>(`/me/invitations/${id}/accept`, send('POST')),
    decline: (id: string) => request<ReceivedInvitation[]>(`/me/invitations/${id}/decline`, send('POST')),
  },
  apiAccess: {
    admin: () => request<ApiAdminOut>('/admin/api-access'),
    setEnabled: (enabled: boolean) => request<ApiAdminOut>('/admin/api-access', send('PUT', { enabled })),
    setPolicy: (body: ApiPolicyIn) => request<ApiAdminOut>('/admin/api-access', send('PUT', body)),
    declareApp: (body: { name: string; redirect_uris: string[]; confidential: boolean }) => request<OAuthAppCreated>('/admin/oauth-apps', send('POST', body)),
    removeApp: (appId: string) => request<ApiAdminOut>(`/admin/oauth-apps/${appId}`, send('DELETE')),
    blockApp: (appId: string, blocked: boolean) => request<ApiAdminOut>(`/admin/oauth-apps/${appId}/block`, send('PUT', { blocked })),
    approveApp: (appId: string, approved: boolean) => request<ApiAdminOut>(`/admin/oauth-apps/${appId}/approval`, send('PUT', { approved })),
    revokeGrant: (grantId: string) => request<ApiAdminOut>(`/admin/oauth-grants/${grantId}`, send('DELETE')),
    revokeMyGrant: (grantId: string) => request<MyApiOut>(`/me/oauth-grants/${grantId}`, send('DELETE')),
    consent: (r: AuthorizeRequest) => request<ConsentOut>(`/oauth/consent?${consentQuery(r)}`),
    decide: (r: AuthorizeRequest & { allow: boolean; write: boolean }) => request<{ redirect: string }>('/oauth/consent', send('POST', r)),
    allow: (userId: string, until: string | null) => request<ApiAdminOut>(`/admin/api-access/members/${userId}`, send('PUT', { until })),
    revoke: (tokenId: string) => request<ApiAdminOut>(`/admin/api-tokens/${tokenId}`, send('DELETE')),
    mine: () => request<MyApiOut>('/me/api-access'),
    acceptCharter: () => request<MyApiOut>('/me/api-charter', send('POST')),
    create: (body: { name: string; scope: ApiScope; days: number }) => request<ApiTokenCreated>('/me/api-tokens', send('POST', body)),
    revokeMine: (tokenId: string) => request<MyApiOut>(`/me/api-tokens/${tokenId}`, send('DELETE')),
  },
  training: {
    list: () => request<TrainingState>('/admin/training'),
    create: (body: { session_name: string; groups: { role: TrainingProfile; count: number }[]; project_id?: string | null }) => request<TrainingState>('/admin/training', send('POST', body)),
    reset: (accountId: string) => request<TrainingState>(`/admin/training/accounts/${accountId}/reset`, send('POST')),
    remove: (accountId: string) => request<TrainingState>(`/admin/training/accounts/${accountId}`, send('DELETE')),
    close: (sessionName: string) => request<TrainingState>('/admin/training/close', send('POST', { session_name: sessionName })),
  },
  hosting: {
    view: () => request<HostingView | null>('/admin/hosting'),
    createToken: () => request<{ token: string; hosting: HostingView }>('/admin/hosting/token', send('POST')),
    revokeToken: () => request<HostingView>('/admin/hosting/token/revoke', send('POST')),
    decide: (scope: HostingScope, decision: 'grant' | 'refuse' | 'revoke') =>
      request<HostingView>(`/admin/hosting/scopes/${scope}`, send('POST', { decision })),
  },
  security: {
    mine: () => request<SessionItem[]>('/me/sessions'),
    closeMine: (id: string) => request<SessionItem[]>(`/me/sessions/${id}`, send('DELETE')),
    view: (days = 30) => request<SecurityView>(`/admin/security?days=${days}`),
    revoke: (id: string) => request<SecurityView>(`/admin/sessions/${id}`, send('DELETE')),
    revokePerson: (membershipId: string) => request<SecurityView>(`/admin/people/${membershipId}/sessions/revoke`, send('POST')),
    setSecondFactorPolicy: (required: boolean) =>
      request<{ admin_second_factor: boolean }>('/admin/security/second-factor', send('PUT', { admin_second_factor: required })),
    /** Double facteur pour toute l’organisation (0.2.6) */
    setSecondFactorAll: (enabled: boolean) => request<{ second_factor_all: boolean }>('/admin/security/second-factor-all', send('PUT', { enabled })),
    /** Refus des fichiers à macros au dépôt (0.2.6) */
    setMacroFiles: (enabled: boolean) => request<{ macro_files_refused: boolean }>('/admin/security/macro-files', send('PUT', { enabled })),
    mail: () => request<MailState>('/admin/mail'),
    mailTest: () => request<MailTestResult>('/admin/mail/test', send('POST')),
    backupPhrase: () => request<BackupPhraseState>('/admin/backup-phrase'),
    showBackupPhrase: () => request<{ phrase: string }>('/admin/backup-phrase/show', send('POST')),
    confirmBackupPhrase: () => request<BackupPhraseState>('/admin/backup-phrase/confirm', send('POST')),
    antivirus: () => request<AntivirusSetting>('/admin/antivirus'),
    setAntivirus: (enabled: boolean) => request<AntivirusSetting>('/admin/antivirus', send('PUT', { enabled })),
  },
  passkeys: {
    list: () => request<PasskeysView>('/me/passkeys'),
    options: () => request<PasskeyOptions>('/me/passkeys/options', send('POST')),
    register: (body: { challenge_id: string; name: string; credential: Record<string, unknown> }) =>
      request<{ passkeys: PasskeysView; recovery_codes: string[] }>('/me/passkeys', send('POST', body)),
    remove: (id: string) => request<{ passkeys: PasskeysView; closed_sessions: number }>(`/me/passkeys/${id}`, send('DELETE')),
    renewCodes: () => request<SecondFactorCodes>('/me/passkeys/recovery', send('POST')),
  },
  secondFactor: {
    status: () => request<SecondFactorStatus>('/me/second-factor'),
    start: () => request<SecondFactorStart>('/me/second-factor/start', send('POST')),
    confirm: (code: string) => request<SecondFactorCodes>('/me/second-factor/confirm', send('POST', { code })),
    renewCodes: (code: string) => request<SecondFactorCodes>('/me/second-factor/recovery', send('POST', { code })),
    disable: (code: string) => request<SecondFactorStatus>('/me/second-factor/disable', send('POST', { code })),
  },
  sso: {
    /** Sans adresse : boutons d'un serveur à une seule organisation ; avec : ceux de son domaine */
    buttons: (email?: string) => request<SsoButton[]>(email ? `/auth/sso?email=${encodeURIComponent(email)}` : '/auth/sso'),
    startUrl: (id: string) => `/api/auth/sso/${id}/start`,
    setup: () => request<SsoSetup>('/admin/sso'),
    create: (body: SsoInput) => request<SsoSetup>('/admin/sso', send('POST', body)),
    update: (id: string, body: SsoInput) => request<SsoSetup>(`/admin/sso/${id}`, send('PUT', body)),
    remove: (id: string) => request<SsoSetup>(`/admin/sso/${id}`, send('DELETE')),
    check: (id: string) => request<{ ok: boolean; message: string }>(`/admin/sso/${id}/check`, send('POST')),
    groups: (id: string) => request<SsoGroupMap[]>(`/admin/sso/${id}/groups`),
    addGroup: (id: string, body: { group_id: string; label: string; role?: Role | null; team_id?: string | null; confirm_admin?: boolean }) =>
      request<SsoGroupMap[]>(`/admin/sso/${id}/groups`, send('POST', body)),
    removeGroup: (id: string, mapId: string) => request<SsoGroupMap[]>(`/admin/sso/${id}/groups/${mapId}`, send('DELETE')),
  },
  auth: {
    me: () => request<Me>('/auth/me'),
    /** Langue du compte (lot LA, rc.21) ; sans effet en démonstration */
    setLanguage: (language: 'fr' | 'en') => request<Me>('/auth/me/language', send('PUT', { language })),
    personas: () => request<Persona[]>('/auth/personas'),
    demo: (userId: string) => request<Me>('/auth/demo', send('POST', { user_id: userId })),
    login: (email: string) =>
      request<{ sent: boolean; link: string | null }>('/auth/login', send('POST', { email, lang: lang() === 'en' ? 'en' : 'fr' })),
    logout: () => request<string>('/auth/logout', send('POST'), 'text'),
    /** Second facteur à la connexion (lot EK) : le code remplace la session d'attente */
    secondFactor: (code: string) => request<Me>('/auth/second-factor', send('POST', { code })),
    /** Connexion par passkey, sans lien ni code (0.7.0) */
    passkeyOptions: () => request<PasskeyOptions>('/auth/passkey/options', send('POST')),
    passkey: (challenge_id: string, credential: Record<string, unknown>) => request<Me>('/auth/passkey', send('POST', { challenge_id, credential })),
    /** Après un lien : la passkey remplace le code */
    secondFactorPasskeyOptions: () => request<PasskeyOptions>('/auth/second-factor/passkey/options', send('POST')),
    secondFactorPasskey: (challenge_id: string, credential: Record<string, unknown>) =>
      request<Me>('/auth/second-factor/passkey', send('POST', { challenge_id, credential })),
    /** Changer d'organisation : nouvelle session dans l'autre organisation */
    switchOrganisation: (tenantId: string) => request<Me>('/auth/organisation', send('POST', { tenant_id: tenantId })),
  },
  assistedAccess: {
    list: () => request<AssistedAccess[]>('/admin/assisted-access'),
    grant: (body: { name: string; email: string; hours: number; role: 'reader' | 'contributor' }) =>
      request<AssistedAccess[]>('/admin/assisted-access', send('POST', body)),
    revoke: (id: string) => request<AssistedAccess[]>(`/admin/assisted-access/${id}`, send('DELETE')),
  },
}
