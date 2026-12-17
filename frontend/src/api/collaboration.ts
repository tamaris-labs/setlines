// Types et appels du domaine « collaboration » (A3.2, mêmes domaines que le serveur).
import type { WorkItem } from './agile'
import { request, send } from './client'
import type { NamedRef } from './core'
import type { RelatedRef, Weather } from './projects'
import type { RequestStatus } from './requests'
import type { MonthLoad } from './resources'

export type FeedbackKind = 'bug' | 'idea' | 'question'

export type FeedbackStatus = 'new' | 'triaged' | 'sent' | 'done' | 'rejected'

export interface FeedbackInput {
  kind: FeedbackKind
  title: string
  message: string
  author?: string
  page?: string
  context?: Record<string, string>
}

export interface Feedback extends Required<Omit<FeedbackInput, 'author' | 'page'>> {
  id: string
  status: FeedbackStatus
  author: string | null
  page: string | null
  github_issue_url: string | null
  created_at: string
}

export interface FeedbackConfig {
  github_enabled: boolean
  github_repo: string | null
  admin_required: boolean
  editor_email: string | null
  version: string
}

export interface NotificationItem {
  id: string
  kind: string
  title: string
  body: string | null
  link: string | null
  urgent: boolean
  created_at: string
  read: boolean
  /** Projet concerné, seulement s'il est lisible maintenant (sinon rangé dans « Sans projet ») */
  project_id?: string | null
  project_code?: string | null
  project_name?: string | null
  /** Fil d'échanges où répondre, seulement si l'on peut y écrire maintenant */
  thread_type?: ThreadKind | null
  thread_id?: string | null
  can_reply?: boolean
}

export type DiscussionMode = 'internal' | 'delegated'

export type DiscussionTool = 'teams' | 'slack' | 'mattermost' | 'other'

export interface DiscussionSettings {
  mode: DiscussionMode
  tool: DiscussionTool | null
  template: string | null
  tools: Record<DiscussionTool, string>
}

/** Lien « Discuter » : titre et lien Setlines seulement ; vide si personne d'autre n'est joint */
export interface DiscussLink {
  tool: DiscussionTool
  tool_label: string
  url: string | null
  people: string[]
}

/** Un fil de « Mes échanges », relu avec les droits du moment */
export interface Exchange {
  kind: ThreadKind
  target_id: string
  title: string
  /** Codes de l'élément et de son projet (1.2.1) */
  code?: string | null
  project_id: string | null
  project_name: string | null
  project_code?: string | null
  link: string
  last_at: string | null
  last_author: string | null
  excerpt: string | null
  messages: number
  unread_ids: string[]
  why: ('wrote' | 'mentioned' | 'followed')[]
  can_write: boolean
}

export interface Notifications {
  items: NotificationItem[]
  unread: number
  notify_digest: boolean
  /** Rappel du lundi des feuilles de temps (0.4.3) */
  notify_timesheet?: boolean
  notify_urgent: boolean
}

export interface ThreadNode {
  kind: 'request' | 'project' | 'phase' | 'task' | 'milestone' | 'story' | 'action' | 'decision'
  relation: 'declared' | 'computed' | 'here'
  id: string
  /** Code court (1.2.0) ; la demande l'a déjà dans son titre */
  code?: string | null
  title: string
  detail: string | null
  late: boolean
  link: string | null
}

export interface WorkThread {
  nodes: ThreadNode[]
  absent: string[]
}

export interface HelpArticle {
  id: string
  title: string
  body: string
  link: string | null
  /** Module dont dépend l'article : masqué avec lui (lib/modules) */
  module?: string | null
}

export interface OnboardingStep {
  id: string
  title: string
  body: string
  link: string | null
  done: boolean
  /** Module dont dépend l'étape : masquée avec lui (lib/modules) */
  module?: string | null
}

export interface Onboarding {
  steps: OnboardingStep[]
  dismissed: boolean
  tour_seen: boolean
}

export type ChannelEvent = 'weather' | 'decision' | 'report' | 'milestone' | 'project'

export interface Channel {
  id: string
  project_id: string | null
  kind: 'teams' | 'slack'
  name: string
  host: string
  events: ChannelEvent[]
  active: boolean
  created_by: string
  last_sent_at: string | null
  last_error: string | null
}

export interface ChannelInput {
  kind: 'teams' | 'slack'
  name: string
  url: string
  events: ChannelEvent[]
}

export interface MailboxSetup {
  configured: boolean
  address: string
  host: string
  port: number
  username: string
  folder: string
  enabled: boolean
  password_set: boolean
  updated_by: string | null
  last_polled_at: string | null
  last_summary: string | null
  last_error: string | null
}

export interface MailboxInput {
  address: string
  host: string
  port: number
  username: string
  password: string
  folder: string
  enabled: boolean
}

export type ThreadKind = 'project' | 'task' | 'request' | 'meeting' | 'story'

/** Objets qui reçoivent des images dans leur texte (0.1.14) : les fils, plus l'épic, le risque, le comité */
export type ImageKind = ThreadKind | 'epic' | 'risk' | 'committee'

export interface ImageTarget {
  kind: ImageKind
  id: string
}

export interface CommentItem {
  id: string
  author: string
  user_id: string | null
  body: string | null
  mentions: NamedRef[]
  created_at: string
  edited_at: string | null
  deleted: boolean
  mine: boolean
  can_delete: boolean
}

export interface AttachmentItem {
  id: string
  filename: string
  content_type: string
  size: number
  author: string
  created_at: string
  can_delete: boolean
  url: string
}

export interface Thread {
  kind: ThreadKind
  target_id: string
  label: string
  can_write: boolean
  max_mb: number
  extensions: string[]
  comments: CommentItem[]
  attachments: AttachmentItem[]
  /** Documents retirés encore restaurables : les siens, ou tous pour le responsable */
  removed: RemovedAttachment[]
  retention_days: number
  mentionable: NamedRef[]
  /** Fil d'une demande (0.5.3) : dépôt, statuts, décisions, lus avec les messages */
  events: ThreadEvent[]
  /** Messages repris de l'ancien historique d'une demande (0.5.3) */
  moved: string[]
}

export interface ThreadEvent {
  id: string
  created_at: string
  author: string | null
  status: RequestStatus | null
  comment: string | null
}

export interface RemovedAttachment {
  id: string
  filename: string
  size: number
  author: string
  removed_by: string | null
  removed_at: string
  restorable_until: string
  can_purge: boolean
}

export type ThreadCounts = Record<string, { comments: number; attachments: number }>

export interface FolderItem {
  id: string
  parent_id: string | null
  name: string
  shares: number
  /** Partagé avec les prestataires du projet, lui ou un dossier parent (1.0.4) */
  vendors?: boolean
}

export interface FileItem {
  id: string
  folder_id: string | null
  filename: string
  size: number
  version: number
  author: string
  created_at: string
  url: string
  preview: boolean
  /** Analysé par l'antivirus à son dépôt (lot RE) */
  scanned?: boolean
}

export interface ProjectFiles {
  folders: FolderItem[]
  files: FileItem[]
  can_write: boolean
  can_share: boolean
  /** Prestataire (1.0.4) : il ne voit et ne dépose que dans les dossiers partagés avec lui */
  vendor?: boolean
}

/** Dossier d'un projet partagé avec ses prestataires (1.0.4) : de Setlines ou du stockage */
export interface VendorFolder {
  id: string
  folder_id: string | null
  source_ref: string | null
  name: string
}

export interface ShareItem {
  id: string
  email: string
  name: string
  can_upload: boolean
  expires_at: string
  revoked: boolean
  created_by: string
  accesses: { at: string; action: string; filename: string | null }[]
  /** Lien à transmettre, donné une seule fois (à la création) */
  link: string | null
}

export interface PublicShare {
  folder: string
  project: string
  email: string
  expires_at: string
  can_upload: boolean
}

export interface PublicShareFiles {
  folders: { id: string; parent_id: string | null; name: string }[]
  root: string
  files: FileItem[]
  can_upload: boolean
}

export interface SearchResults {
  /** Tâches, jalons, cartes et stories des projets lisibles (absent d'une ancienne API) */
  tasks?: { id: string; project_id: string; project: string; project_code?: string | null; name: string; kind: 'task' | 'milestone' | 'story'; code?: string | null }[]
  messages: { id: string; project_id: string; project: string; project_code?: string | null; author: string; excerpt: string; created_at: string; target_type: string; target_id: string }[]
  files: { id: string; project_id: string; project: string; project_code?: string | null; filename: string; url: string; created_at: string }[]
}

export interface ContextStep {
  kind: 'request' | 'program' | 'project' | 'lot' | 'task' | 'milestone'
  code?: string | null
  label: string
  detail: string | null
  link: string | null
  weather: Weather | null
}

export interface ContextMark {
  kind: 'decision' | 'arbitration'
  code?: string | null
  text: string
  on: string | null
  status: string | null
  link: string | null
}

export interface ObjectContext {
  trail: ContextStep[]
  next_milestone: ContextStep | null
  marks: ContextMark[]
}

/** Objets qu'on relie entre eux (E32) */
export type RelatedKind = 'task' | 'risk' | 'decision' | 'action' | 'request' | 'story'

export interface Relations {
  links: RelatedRef[]
  can_link: boolean
  /** Adresse de l'objet lui-même : « Copier le lien » (E33) */
  url: string
}

/** « À reprendre » (0.6.1) : ce qui reste au nom d'une personne partie ou désactivée */
export type LeftoverKind = 'task' | 'action' | 'arbitration' | 'role' | 'week'
export interface LeftoverLine {
  kind: LeftoverKind
  id: string
  title: string
  project_id: string
  project: string
  due?: string | null
  /** Une ligne sans geste (semaine de temps) se lit seulement */
  can_hand_over: boolean
  link?: string | null
}
export interface Leftovers {
  person: string
  active: boolean
  lines: LeftoverLine[]
}
export interface HandoverResult {
  done: number
  refused: { kind: string; id: string; reason: string }[]
  left: Leftovers
}

/** Élément du dossier d'un projet chez le stockage de l'entreprise (1.0.2) */
export interface StorageEntry {
  ref: string
  name: string
  folder: boolean
  size: number
  modified: string | null
  url: string
  /** Partagé avec les prestataires du projet (1.0.4) */
  vendors?: boolean
}

/** Fichiers d'un projet : dans Setlines, ou dans le stockage de l'entreprise, lu au nom de la personne (1.0.2) */
export interface StorageOut {
  mode: 'setlines' | 'source'
  kind: StorageKind | null
  label: string | null
  state: 'unlinked' | 'connect' | 'ok' | 'denied' | 'missing' | 'unavailable'
  link: { name: string; url: string | null; author: string } | null
  folder: StorageEntry | null
  entries: StorageEntry[]
  can_link: boolean
  can_upload: boolean
  earlier: number
  smb_path: string | null
  /** Le chemin s'ouvre dans le panneau au nom de la personne (1.0.8, dossier réseau) */
  network?: boolean
  /** Prestataire (1.0.4) */
  vendor?: boolean
}

/** Dossier réseau lu au nom de la personne, avec ses droits Windows (1.0.8) */
export interface NetworkEntry {
  name: string
  folder: boolean
  size: number
  modified: string | null
}

export interface NetworkOut {
  /** Sous-dossiers depuis le dossier relié */
  path: string[]
  entries: NetworkEntry[]
  can_upload: boolean
}

/** Réglage du dossier réseau (administration, 1.0.8) */
export interface NetworkSettingsOut {
  enabled: boolean
  /** Serveur réglé : royaume, table de clés, serveurs de fichiers déclarés */
  server_ready: boolean
  realm: string | null
  service_host: string | null
  servers: string[]
  named_members: number
}

/** Compte de la personne chez le stockage de l'entreprise (1.0.2) */
export interface MyStorageOut {
  kind: StorageKind | null
  label: string | null
  connected: boolean
  account_name: string | null
  /** Serveur WebDAV : identifiant et mot de passe d'application, sans OAuth (1.0.7) */
  password: boolean
}

/** Sources du stockage de l'entreprise : WebDAV au socle, Microsoft 365 et Google Drive en Pro */
export type StorageKind = 'nextcloud' | 'owncloud' | 'webdav' | 'graph' | 'google'

/** Réglage du stockage de l'entreprise (administration, 1.0.2) */
export interface SourceOut {
  configured: boolean
  kind: StorageKind | null
  label: string | null
  base_url: string | null
  /** Annuaire Entra (Microsoft 365, 1.0.3) */
  directory: string | null
  client_id: string | null
  has_secret: boolean
  enabled: boolean
  root_name: string | null
  root_url: string | null
  callback_url: string
  accounts: number
  linked_projects: number
  /** Sources proposées : Microsoft 365 si la licence Pro l'ouvre */
  kinds: StorageKind[]
  /** La source déclarée n'est plus ouverte par la licence : les fichiers vivent dans Setlines */
  unavailable: boolean
}

export interface SourceInput {
  kind: StorageKind
  base_url: string
  directory: string | null
  client_id: string
  client_secret: string | null
  enabled: boolean
}

export const collaborationApi = {
  vendorFolders: {
    list: (projectId: string) => request<VendorFolder[]>(`/projects/${projectId}/vendor-folders`),
    set: (projectId: string, body: { folder_id?: string; source_ref?: string; name?: string; shared: boolean }) =>
      request<VendorFolder[]>(`/projects/${projectId}/vendor-folders`, send('PUT', body)),
  },
  storage: {
    get: (projectId: string, item?: string | null) =>
      request<StorageOut>(`/projects/${projectId}/storage${item ? `?item=${encodeURIComponent(item)}` : ''}`),
    link: (projectId: string, url: string) => request<StorageOut>(`/projects/${projectId}/storage/link`, send('POST', { url })),
    create: (projectId: string) => request<StorageOut>(`/projects/${projectId}/storage/create`, send('POST')),
    unlink: (projectId: string) => request<StorageOut>(`/projects/${projectId}/storage/link`, send('DELETE')),
    newFolder: (projectId: string, name: string, item: string | null) =>
      request<StorageOut>(`/projects/${projectId}/storage/folders`, send('POST', { name, item })),
    upload: (projectId: string, file: File, item: string | null) => {
      const form = new FormData()
      form.append('file', file, file.name)
      if (item) form.append('item', item)
      return request<StorageOut>(`/projects/${projectId}/storage/files`, { method: 'POST', body: form })
    },
    setSmb: (projectId: string, path: string | null) => request<StorageOut>(`/projects/${projectId}/smb`, send('PUT', { path })),
    /** Connexion de la personne à la source : navigation, pas un appel (retour par la source) */
    connectUrl: (projectId?: string) => `/api/documents/connect${projectId ? `?project=${projectId}` : ''}`,
    mine: () => request<MyStorageOut>('/me/documents'),
    disconnect: () => request<MyStorageOut>('/me/documents', send('DELETE')),
    connectPassword: (account_name: string, password: string) =>
      request<MyStorageOut>('/me/documents', send('PUT', { account_name, password })),
    admin: () => request<SourceOut>('/admin/documents'),
    save: (body: SourceInput) => request<SourceOut>('/admin/documents', send('PUT', body)),
    setRoot: (url: string) => request<SourceOut>('/admin/documents/root', send('PUT', { url })),
  },
  network: {
    list: (projectId: string, path: string[]) =>
      request<NetworkOut>(`/projects/${projectId}/network${path.length ? `?path=${encodeURIComponent(path.join('/'))}` : ''}`),
    /** Téléchargement : navigation, le navigateur présente lui-même son ticket Windows */
    fileUrl: (projectId: string, path: string[]) => `/api/projects/${projectId}/network/file?path=${encodeURIComponent(path.join('/'))}`,
    upload: (projectId: string, file: File, path: string[]) => {
      const form = new FormData()
      form.append('file', file, file.name)
      if (path.length) form.append('path', path.join('/'))
      return request<NetworkOut>(`/projects/${projectId}/network/files`, { method: 'POST', body: form })
    },
    admin: () => request<NetworkSettingsOut>('/admin/network-folder'),
    save: (enabled: boolean) => request<NetworkSettingsOut>('/admin/network-folder', send('PUT', { enabled })),
    setName: (membershipId: string, name: string | null) =>
      request<void>(`/admin/people/${membershipId}/kerberos-name`, send('PUT', { name })),
  },
  handover: {
    get: (membershipId: string) => request<Leftovers>(`/handover/${membershipId}`),
    give: (membershipId: string, toUserId: string, items: { kind: string; id: string }[]) =>
      request<HandoverResult>(`/handover/${membershipId}`, send('POST', { to_user_id: toUserId, items })),
  },
  context: (kind: 'project' | 'task' | 'request', id: string) => request<ObjectContext>(`/context/${kind}/${id}`),
  files: {
    list: (projectId: string) => request<ProjectFiles>(`/projects/${projectId}/files`),
    createFolder: (projectId: string, name: string, parentId: string | null) =>
      request<ProjectFiles>(`/projects/${projectId}/folders`, send('POST', { name, parent_id: parentId })),
    renameFolder: (folderId: string, name: string) => request<ProjectFiles>(`/folders/${folderId}`, send('PATCH', { name })),
    moveFolder: (folderId: string, parentId: string | null) =>
      request<ProjectFiles>(`/folders/${folderId}`, send('PATCH', parentId ? { parent_id: parentId } : { to_root: true })),
    removeFolder: (folderId: string) => request<ProjectFiles>(`/folders/${folderId}`, send('DELETE')),
    upload: (projectId: string, file: File, folderId: string | null) => {
      const form = new FormData()
      form.append('file', file, file.name)
      if (folderId) form.append('folder_id', folderId)
      return request<ProjectFiles>(`/projects/${projectId}/files`, { method: 'POST', body: form })
    },
    newVersion: (attachmentId: string, file: File) => {
      const form = new FormData()
      form.append('file', file, file.name)
      return request<ProjectFiles>(`/attachments/${attachmentId}/version`, { method: 'POST', body: form })
    },
    versions: (attachmentId: string) => request<FileItem[]>(`/attachments/${attachmentId}/versions`),
    restoreVersion: (attachmentId: string) => request<ProjectFiles>(`/attachments/${attachmentId}/restore-version`, send('POST')),
    move: (attachmentId: string, folderId: string | null) =>
      request<ProjectFiles>(`/attachments/${attachmentId}/folder`, send('PATCH', { folder_id: folderId })),
    shares: (folderId: string) => request<ShareItem[]>(`/folders/${folderId}/shares`),
    share: (folderId: string, body: { email: string; name: string; days: number; can_upload: boolean }) =>
      request<ShareItem>(`/folders/${folderId}/shares`, send('POST', body)),
    revoke: (shareId: string) => request<ShareItem[]>(`/shares/${shareId}`, send('DELETE')),
  },
  publicShare: {
    info: (token: string) => request<PublicShare>(`/public/share/${token}`),
    sendCode: (token: string) => request<{ sent: boolean; code: string | null }>(`/public/share/${token}/code`, send('POST')),
    verify: (token: string, code: string) => request<{ ok: boolean }>(`/public/share/${token}/verify`, send('POST', { code })),
    files: (token: string) => request<PublicShareFiles>(`/public/share/${token}/files`),
    upload: (token: string, file: File, folderId: string | null) => {
      const form = new FormData()
      form.append('file', file, file.name)
      if (folderId) form.append('folder_id', folderId)
      return request<{ id: string; filename: string }>(`/public/share/${token}/files`, { method: 'POST', body: form })
    },
  },
  search: (q: string) => request<SearchResults>(`/search?q=${encodeURIComponent(q)}`),
  images: {
    upload: (target: ImageTarget, file: File) => {
      const form = new FormData()
      form.append('file', file, file.name)
      return request<{ id: string; filename: string }>(`/images/${target.kind}/${target.id}`, { method: 'POST', body: form })
    },
  },
  threads: {
    get: (kind: ThreadKind, id: string) => request<Thread>(`/threads/${kind}/${id}`),
    comment: (kind: ThreadKind, id: string, body: string, mentions: string[]) =>
      request<Thread>(`/threads/${kind}/${id}/comments`, send('POST', { body, mentions })),
    edit: (commentId: string, body: string) => request<Thread>(`/comments/${commentId}`, send('PATCH', { body })),
    remove: (commentId: string) => request<Thread>(`/comments/${commentId}`, send('DELETE')),
    upload: (kind: ThreadKind, id: string, file: File) => {
      const form = new FormData()
      form.append('file', file, file.name)
      return request<Thread>(`/threads/${kind}/${id}/attachments`, { method: 'POST', body: form })
    },
    removeFile: (attachmentId: string) => request<Thread>(`/attachments/${attachmentId}`, send('DELETE')),
    restoreFile: (attachmentId: string) => request<Thread>(`/attachments/${attachmentId}/restore`, send('POST')),
    purgeFile: (attachmentId: string) => request<Thread>(`/attachments/${attachmentId}/purge`, send('POST')),
    counts: (projectId: string) => request<ThreadCounts>(`/projects/${projectId}/threads`),
  },
  channels: {
    project: (projectId: string) => request<Channel[]>(`/projects/${projectId}/channels`),
    addProject: (projectId: string, body: ChannelInput) => request<Channel[]>(`/projects/${projectId}/channels`, send('POST', body)),
    org: () => request<Channel[]>('/admin/channels'),
    addOrg: (body: ChannelInput) => request<Channel[]>('/admin/channels', send('POST', body)),
    patch: (id: string, body: { active?: boolean; events?: ChannelEvent[] }) => request<Channel>(`/channels/${id}`, send('PATCH', body)),
    remove: (id: string) => request<string>(`/channels/${id}`, send('DELETE'), 'text'),
    test: (id: string) => request<Channel>(`/channels/${id}/test`, send('POST')),
  },
  mailbox: {
    get: () => request<MailboxSetup>('/admin/mailbox'),
    save: (body: MailboxInput) => request<MailboxSetup>('/admin/mailbox', send('PUT', body)),
    remove: () => request<string>('/admin/mailbox', send('DELETE'), 'text'),
    test: () => request<{ ok: boolean; message: string }>('/admin/mailbox/test', send('POST')),
  },
  help: (q = '') => request<HelpArticle[]>(`/help${q ? `?q=${encodeURIComponent(q)}` : ''}`),
  onboarding: {
    get: () => request<Onboarding>('/onboarding'),
    update: (body: { step?: string; done?: boolean; dismissed?: boolean; tour_seen?: boolean }) =>
      request<Onboarding>('/onboarding', send('POST', body)),
  },
  work: {
    mine: () => request<WorkItem[]>('/me/work'),
    /** Sa propre charge sur six mois (0.1.9) */
    load: () => request<{ allocation_pct: number; reserve_pct: number; tasks: number; months: MonthLoad[] }>('/me/load'),
  },
  thread: {
    /** Fil du travail d'une tâche : liens déclarés, calculés, absences (dans les droits) */
    task: (taskId: string) => request<WorkThread>(`/tasks/${taskId}/thread`),
  },
  exchanges: () => request<Exchange[]>('/exchanges'),
  discussions: {
    get: () => request<DiscussionSettings>('/admin/discussions'),
    set: (body: { mode: DiscussionMode; tool?: DiscussionTool | null; template?: string | null }) =>
      request<DiscussionSettings>('/admin/discussions', send('PUT', body)),
  },
  discuss: (kind: 'task' | 'project' | 'person', id: string) => request<DiscussLink>(`/discuss/${kind}/${id}`),
  notifications: {
    get: () => request<Notifications>('/notifications'),
    read: (ids?: string[]) => request<Notifications>('/notifications/read', send('POST', ids ?? null)),
    reply: (id: string, body: string) => request<Notifications>(`/notifications/${id}/reply`, send('POST', { body })),
    preferences: (body: { notify_digest?: boolean; notify_urgent?: boolean; notify_timesheet?: boolean }) =>
      request<Notifications>('/notifications/preferences', send('PUT', body)),
    runWatch: () => request<Record<string, number>>('/notifications/digest', send('POST')),
  },
  feedback: {
    config: () => request<FeedbackConfig>('/feedback/config'),
    list: () => request<Feedback[]>('/feedback'),
    create: (body: FeedbackInput) =>
      request<Feedback>('/feedback', { method: 'POST', body: JSON.stringify(body) }),
    setStatus: (id: string, status: FeedbackStatus) =>
      request<Feedback>(`/feedback/${id}`, { method: 'PATCH', body: JSON.stringify({ status }) }),
    toGithub: (id: string) => request<Feedback>(`/feedback/${id}/github`, { method: 'POST' }),
    markdown: (id: string) => request<string>(`/feedback/${id}/markdown`, {}, 'text'),
    exportOpen: () => request<string>('/feedback/export.md', {}, 'text'),
  },
}
