import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useMemo, useRef, useState, type DragEvent } from 'react'

import { api, type FileItem, type FolderItem, type ProjectFiles, type ShareItem } from '../../api'
import type { Issue } from '../../lib/apiError'
import { cn } from '../../lib/cn'
import { dateTime, day } from '../../lib/format'
import { breadcrumb, childrenOf, folderPaths } from '../../lib/files'
import { fileSize } from '../../lib/thread'
import { Badge } from '../../components/ui/Badge'
import { Button } from '../../components/ui/Button'
import { askConfirm } from '../../components/ui/confirm'
import { Dialog, DialogContent } from '../../components/ui/Dialog'
import { Checkbox, Field, Input, Select } from '../../components/ui/Field'
import { FormShell } from '../../components/ui/FormShell'
import { ActionsButton, RowMenu, type Action } from '../../components/ui/ContextMenu'
import { EmptyState } from '../../components/ui/EmptyState'
import { notifyWithUndo, toast } from '../../components/ui/toast'
import { threadQuery, ThreadTrash } from '../../components/ThreadPanel'
import { tr } from '../../lib/i18n'
import { DocumentLink } from '../../components/DocumentLink'
import { openDocument, opensInPlace } from '../../lib/openDocument'

const DRAG = 'application/x-setline-file'

/**
 * Documents du projet rangés en dossiers : dépôt par glisser-déposer, versions (un fichier de
 * même nom devient la version suivante), aperçu, déplacement, partage d'un dossier avec un
 * externe. Les droits suivent le projet ; le serveur les vérifie de toute façon.
 */
export function FilesPanel({ projectId }: { projectId: string }) {
  const qc = useQueryClient()
  const key = ['files', projectId]
  const query = useQuery({ queryKey: key, queryFn: () => api.files.list(projectId) })
  // Un prestataire n'a pas la discussion du projet (1.0.4) : ni corbeille ni pièces à y lire
  const thread = useQuery({ ...threadQuery('project', projectId), enabled: query.data ? !query.data.vendor : false })
  const [folder, setFolder] = useState<string | null>(null)
  const [over, setOver] = useState(false)
  const [naming, setNaming] = useState<{ id: string | null; name: string } | null>(null)
  const [versions, setVersions] = useState<FileItem | null>(null)
  const [moving, setMoving] = useState<FileItem | null>(null)
  const [sharing, setSharing] = useState<FolderItem | null>(null)
  const input = useRef<HTMLInputElement>(null)
  const versionInput = useRef<HTMLInputElement>(null)
  const [versionOf, setVersionOf] = useState<FileItem | null>(null)

  const set = (x: ProjectFiles) => {
    qc.setQueryData(key, x)
    qc.invalidateQueries({ queryKey: ['thread', 'project', projectId] })
    qc.invalidateQueries({ queryKey: ['thread-counts', projectId] })
  }
  const onError = (e: Error) => toast.error(e.message)
  const upload = useMutation({
    mutationFn: async (files: File[]) => {
      let last: ProjectFiles | null = null
      for (const f of files) last = await api.files.upload(projectId, f, folder)
      return last
    },
    onSuccess: (x) => x && set(x),
    onError,
  })
  const newVersion = useMutation({
    mutationFn: ({ a, file }: { a: FileItem; file: File }) => api.files.newVersion(a.id, file),
    onSuccess: (x, v) => {
      set(x)
      toast.success(tr('Nouvelle version de « {filename} » déposée', { filename: v.a.filename }))
    },
    onError,
  })
  const move = useMutation({
    mutationFn: ({ a, to }: { a: FileItem; to: string | null }) => api.files.move(a.id, to),
    onSuccess: (x) => {
      set(x)
      setMoving(null)
    },
  })
  const saveFolder = useMutation({
    mutationFn: (n: { id: string | null; name: string }) =>
      n.id ? api.files.renameFolder(n.id, n.name) : api.files.createFolder(projectId, n.name, folder),
    onSuccess: (x) => {
      set(x)
      setNaming(null)
    },
  })
  const removeFolder = useMutation({
    mutationFn: (f: FolderItem) => api.files.removeFolder(f.id),
    onSuccess: (x, f) => {
      set(x)
      toast.success(tr('Dossier « {name} » supprimé ; son contenu est remonté d\'un niveau', { name: f.name }))
    },
    onError,
  })
  const restore = useMutation({
    mutationFn: (a: { id: string }) => api.threads.restoreFile(a.id),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: key })
      qc.invalidateQueries({ queryKey: ['thread', 'project', projectId] })
    },
    onError,
  })
  const remove = useMutation({
    mutationFn: (a: FileItem) => api.threads.removeFile(a.id),
    onSuccess: (t, a) => {
      qc.setQueryData(['thread', 'project', projectId], t)
      qc.invalidateQueries({ queryKey: key })
      notifyWithUndo(tr('« {filename} » retiré · restaurable {retention_days} jours', { filename: a.filename, retention_days: t.retention_days }), () => restore.mutate(a))
    },
    onError,
  })

  // Dossiers partagés avec les prestataires du projet (1.0.4) : désignés par qui gère le projet
  const vendorFolders = useQuery({
    queryKey: ['vendor-folders', projectId],
    queryFn: () => api.vendorFolders.list(projectId),
    enabled: Boolean(query.data?.can_share),
  })
  const toVendors = useMutation({
    mutationFn: ({ f, shared }: { f: FolderItem; shared: boolean }) => api.vendorFolders.set(projectId, { folder_id: f.id, shared }),
    onSuccess: (list, { f, shared }) => {
      qc.setQueryData(['vendor-folders', projectId], list)
      qc.invalidateQueries({ queryKey: key })
      toast.success(shared ? tr('« {name} » partagé avec les prestataires du projet', { name: f.name }) : tr('« {name} » retiré aux prestataires du projet', { name: f.name }))
    },
    onError,
  })

  const data = query.data
  const deletable = useMemo(() => new Set(thread.data?.attachments.filter((a) => a.can_delete).map((a) => a.id)), [thread.data])
  if (query.isError) return <p className="m-0 px-5 py-4 text-muted">{(query.error as Error).message}</p>
  if (!data) return <p className="m-0 px-5 py-4 text-muted">{tr('Chargement…')}</p>
  const designated = new Set((vendorFolders.data ?? []).map((v) => v.folder_id))

  const current = folder && data.folders.some((f) => f.id === folder) ? folder : null
  const trail = breadcrumb(data.folders, current)
  const subfolders = childrenOf(data.folders, current)
  const files = data.files.filter((f) => f.folder_id === current)
  const maxMb = thread.data?.max_mb ?? 25
  const pick = (list: FileList | null) => {
    const chosen = [...(list ?? [])]
    const tooBig = chosen.find((f) => f.size > maxMb * 1024 * 1024)
    if (tooBig) return toast.error(tr('« {name} » dépasse {maxMb} Mo', { name: tooBig.name, maxMb }))
    if (chosen.length) upload.mutate(chosen)
  }
  const dropOnZone = (e: DragEvent) => {
    e.preventDefault()
    setOver(false)
    if (e.dataTransfer.types.includes(DRAG)) return
    if (writeHere) pick(e.dataTransfer.files)
  }
  const dropOnFolder = (e: DragEvent, to: string | null) => {
    const id = e.dataTransfer.getData(DRAG)
    const a = data.files.find((f) => f.id === id)
    if (!a) return
    e.preventDefault()
    e.stopPropagation()
    setOver(false)
    if (a.folder_id !== to) move.mutate({ a, to }, { onError })
  }
  const currentFolder = data.folders.find((f) => f.id === current) ?? null
  // Prestataire (1.0.4) : dépôt seulement dans un dossier partagé avec lui, rien d'autre
  const writeHere = data.can_write && (!data.vendor || Boolean(currentFolder?.vendors))
  const manage = data.can_write && !data.vendor

  return (
    <section
      aria-label={tr('Documents')}
      className="flex flex-col border-b border-line"
      onDragOver={(e) => {
        e.preventDefault()
        if (writeHere && !e.dataTransfer.types.includes(DRAG)) setOver(true)
      }}
      onDragLeave={() => setOver(false)}
      onDrop={dropOnZone}
    >
      <div className="flex flex-wrap items-center justify-between gap-2 px-5 py-2.5">
        <nav aria-label={tr('Dossier courant')} className="flex min-w-0 flex-wrap items-center gap-1">
          <button
            type="button"
            className={cn('rounded-ui-sm px-1.5 py-0.5 font-semibold hover:bg-sunken', current === null ? 'text-ink' : 'text-accent')}
            onClick={() => setFolder(null)}
            onDragOver={(e) => e.preventDefault()}
            onDrop={(e) => dropOnFolder(e, null)}
          >{tr('Documents')}</button>
          {trail.map((f) => (
            <span key={f.id} className="flex items-center gap-1">
              <span aria-hidden className="text-muted">
                ›
              </span>
              <button
                type="button"
                className={cn('rounded-ui-sm px-1.5 py-0.5 hover:bg-sunken', f.id === current ? 'font-semibold text-ink' : 'text-accent')}
                onClick={() => setFolder(f.id)}
                onDragOver={(e) => e.preventDefault()}
                onDrop={(e) => dropOnFolder(e, f.id)}
              >
                {f.name}
              </button>
            </span>
          ))}
        </nav>
        <div className="flex flex-wrap gap-1.5">
          {currentFolder && data.can_share && (
            <Button size="sm" variant="ghost" onClick={() => setSharing(currentFolder)}>
              {currentFolder.shares ? tr('Partagé ({shares})', { shares: currentFolder.shares }) : tr('Partager ce dossier')}
            </Button>
          )}
          {data.can_share && (
            <Button size="sm" variant="ghost" onClick={() => setNaming({ id: null, name: '' })}>{tr('Nouveau dossier')}</Button>
          )}
          {writeHere && (
            <>
              <Button size="sm" variant="secondary" disabled={upload.isPending} onClick={() => input.current?.click()}>
                {upload.isPending ? tr('Envoi…') : tr('Déposer un fichier')}
              </Button>
              <input
                ref={input}
                type="file"
                multiple
                className="sr-only"
                aria-label={tr('Fichiers à déposer')}
                accept={thread.data?.extensions.join(',')}
                onChange={(e) => {
                  pick(e.target.files)
                  e.target.value = ''
                }}
              />
            </>
          )}
        </div>
      </div>
      <input
        ref={versionInput}
        type="file"
        className="sr-only"
        aria-label={tr('Nouvelle version')}
        accept={thread.data?.extensions.join(',')}
        onChange={(e) => {
          const f = e.target.files?.[0]
          if (f && versionOf) newVersion.mutate({ a: versionOf, file: f })
          e.target.value = ''
          setVersionOf(null)
        }}
      />
      {over && (
        <div className="mx-5 mb-3 rounded-ui-sm border-2 border-dashed border-accent bg-accent-soft px-4 py-5 text-center text-accent">{tr('Déposez les fichiers dans « {v} »', { v: currentFolder?.name ?? tr('Documents') })}</div>
      )}
      {vendorFolders.isError && (
        <p className="m-0 px-5 pb-3 text-[length:var(--sl-text-small)] text-muted">{tr('Partage avec les prestataires indisponible pour le moment : rechargez la page.')}</p>
      )}
      {data.vendor && data.folders.length === 0 && (
        <EmptyState size="block" className="px-5 pb-3">{tr('Aucun dossier de ce projet n’est partagé avec vous pour le moment.')}</EmptyState>
      )}
      {subfolders.length === 0 && files.length === 0 && !over && !(data.vendor && data.folders.length === 0) && (
        <p className="m-0 px-5 pb-3 text-muted">
          {writeHere
            ? tr('Dossier vide. Glissez un fichier ici ({maxMb} Mo au plus) ; un fichier de même nom devient sa version suivante.', { maxMb })
            : tr('Dossier vide.')}
        </p>
      )}
      <ul className="m-0 flex list-none flex-col p-0">
        {subfolders.map((f) => {
          const actions: Action[] = [
            { heading: f.name },
            { label: tr('Ouvrir'), onSelect: () => setFolder(f.id) },
            ...(data.can_share
              ? ([
                  { label: tr('Renommer'), onSelect: () => setNaming({ id: f.id, name: f.name }) },
                  { label: tr('Partager avec un externe…'), onSelect: () => setSharing(f) },
                  designated.has(f.id)
                    ? { label: tr('Retirer aux prestataires du projet'), onSelect: () => toVendors.mutate({ f, shared: false }) }
                    : { label: tr('Partager avec les prestataires du projet'), onSelect: () => toVendors.mutate({ f, shared: true }) },
                  'separator',
                  {
                    label: tr('Supprimer le dossier'),
                    danger: true,
                    onSelect: async () => {
                      const ok = await askConfirm(
                        tr('Supprimer le dossier « {name} » ?', { name: f.name }),
                        tr('Ses fichiers et sous-dossiers remontent d’un niveau : rien n’est perdu. Ses partages sont révoqués.'),
                      )
                      if (ok) removeFolder.mutate(f)
                    },
                  },
                ] as Action[])
              : []),
          ]
          return (
            <RowMenu key={f.id} actions={actions}>
              <li
                className="flex items-center gap-3 border-t border-line px-5 py-2 hover:bg-sunken/60"
                onDragOver={(e) => e.preventDefault()}
                onDrop={(e) => dropOnFolder(e, f.id)}
              >
                <FolderGlyph />
                <button type="button" className="min-w-0 flex-1 truncate text-left font-medium" onClick={() => setFolder(f.id)}>
                  {f.name}
                </button>
                <span className="text-[length:var(--sl-text-small)] text-muted">{countIn(data, f.id)}</span>
                {f.shares > 0 && <Badge tone="swell">{tr('Partagé')}</Badge>}
                {f.vendors && !data.vendor && <Badge tone="calm">{tr('Prestataires')}</Badge>}
                {data.can_share && <ActionsButton actions={actions} label={tr('Actions sur le dossier {name}', { name: f.name })} />}
              </li>
            </RowMenu>
          )
        })}
        {files.map((a) => {
          const actions: Action[] = [
            { heading: a.filename },
            { label: a.preview && opensInPlace(a.filename) ? tr('Aperçu') : tr('Télécharger'), onSelect: () => openDocument(a) },
            ...(manage
              ? [
                  {
                    label: tr('Déposer une nouvelle version…'),
                    onSelect: () => {
                      setVersionOf(a)
                      versionInput.current?.click()
                    },
                  },
                ]
              : []),
            ...(data.vendor ? [] : [{ label: tr('Versions ({version})', { version: a.version }), onSelect: () => setVersions(a) }]),
            ...(manage && data.folders.length > 0 ? [{ label: tr('Déplacer vers…'), onSelect: () => setMoving(a) }] : []),
            ...(deletable.has(a.id) ? (['separator', { label: tr('Retirer'), danger: true, onSelect: () => remove.mutate(a) }] as Action[]) : []),
          ]
          return (
            <RowMenu key={a.id} actions={actions}>
              <li
                draggable={manage}
                onDragStart={(e) => {
                  e.dataTransfer.setData(DRAG, a.id)
                  e.dataTransfer.effectAllowed = 'move'
                }}
                className="flex flex-wrap items-center gap-x-3 gap-y-0.5 border-t border-line px-5 py-2"
              >
                <DocumentLink url={a.url} filename={a.filename} className="min-w-0 flex-1 truncate font-medium" title={a.preview && opensInPlace(a.filename) ? tr('Aperçu') : tr('Télécharger')}>
                  {a.filename}
                </DocumentLink>
                {a.version > 1 && !data.vendor && (
                  <button type="button" className="rounded-full bg-sunken px-2 text-[length:var(--sl-text-min)] text-muted hover:text-ink" onClick={() => setVersions(a)} aria-label={tr('Versions de {filename}', { filename: a.filename })}>
                    v{a.version}
                  </button>
                )}
                <span className="text-[length:var(--sl-text-small)] text-muted">
                  {fileSize(a.size)} · {a.author} · {dateTime(a.created_at)}
                  {a.scanned && <span title={tr('Analysé par l’antivirus à son dépôt')}>{tr('· Analysé')}</span>}
                </span>
                <ActionsButton actions={actions} label={tr('Actions sur {filename}', { filename: a.filename })} />
              </li>
            </RowMenu>
          )
        })}
      </ul>
      {thread.data && thread.data.removed.length > 0 && (
        <ThreadTrash
          t={thread.data}
          onChange={(t) => {
            qc.setQueryData(['thread', 'project', projectId], t)
            qc.invalidateQueries({ queryKey: key })
          }}
          onRestore={(a) => restore.mutate(a)}
        />
      )}

      {naming && (
        <FormShell
          variant="center"
          onClose={() => setNaming(null)}
          title={naming.id ? tr('Renommer le dossier') : tr('Nouveau dossier')}
          description={naming.id ? undefined : tr('Dans « {v} »', { v: currentFolder?.name ?? tr('Documents') })}
          validate={() => (naming.name.trim() ? [] : [{ field: 'name', text: tr('Le nom est à renseigner') }])}
          onSubmit={() => saveFolder.mutateAsync({ id: naming.id, name: naming.name.trim() })}
          onDone={() => {}}
          submitLabel={naming.id ? tr('Renommer le dossier') : tr('Créer le dossier')}
        >
          <Field name="name" label={tr('Nom')}>
            {(id, hint, invalid) => <Input id={id} aria-describedby={hint} aria-invalid={invalid} value={naming.name} maxLength={120} onChange={(e) => setNaming({ ...naming, name: e.target.value })} />}
          </Field>
        </FormShell>
      )}
      {moving && (
        <MoveDialog
          file={moving}
          folders={data.folders}
          onClose={() => setMoving(null)}
          onMove={(to) => move.mutateAsync({ a: moving, to })}
        />
      )}
      {versions && <VersionsDialog file={versions} canWrite={data.can_write} onClose={() => setVersions(null)} onChange={set} />}
      {sharing && <ShareDialog folder={sharing} onClose={() => setSharing(null)} onChange={() => qc.invalidateQueries({ queryKey: key })} />}
    </section>
  )
}

function FolderGlyph() {
  return (
    <svg aria-hidden viewBox="0 0 20 20" className="size-[1.1em] shrink-0 text-muted" fill="none" stroke="currentColor" strokeWidth="1.5">
      <path d="M2.5 5.5a1 1 0 0 1 1-1h4l1.5 2h7.5a1 1 0 0 1 1 1v7a1 1 0 0 1-1 1h-13a1 1 0 0 1-1-1z" />
    </svg>
  )
}

function countIn(data: ProjectFiles, folderId: string) {
  const files = data.files.filter((f) => f.folder_id === folderId).length
  const subs = data.folders.filter((f) => f.parent_id === folderId).length
  const parts = []
  if (subs) parts.push(`${subs} dossier${subs > 1 ? 's' : ''}`)
  if (files) parts.push(`${files} fichier${files > 1 ? 's' : ''}`)
  return parts.join(' · ') || tr('Vide')
}

function MoveDialog({
  file,
  folders,
  onClose,
  onMove,
}: {
  file: FileItem
  folders: FolderItem[]
  onClose: () => void
  onMove: (to: string | null) => Promise<unknown>
}) {
  const [to, setTo] = useState(file.folder_id ?? '')
  const paths = folderPaths(folders)
  return (
    <FormShell
      variant="center"
      onClose={onClose}
      title={tr('Déplacer « {filename} »', { filename: file.filename })}
      description={tr('Astuce : vous pouvez aussi glisser le fichier sur un dossier.')}
      validate={() => (to === (file.folder_id ?? '') ? [{ field: 'folder_id', text: tr('Le fichier est déjà dans ce dossier : choisissez-en un autre') }] : [])}
      onSubmit={() => onMove(to || null)}
      onDone={() => {}}
      submitLabel={tr('Déplacer le fichier')}
    >
      <Field name="folder_id" label={tr('Vers')}>
        {(id, hint, invalid) => (
          <Select id={id} aria-describedby={hint} aria-invalid={invalid} value={to} onChange={(e) => setTo(e.target.value)}>
            <option value="">{tr('Documents (racine)')}</option>
            {paths.map((p) => (
              <option key={p.id} value={p.id}>
                {p.path}
              </option>
            ))}
          </Select>
        )}
      </Field>
    </FormShell>
  )
}

function VersionsDialog({ file, canWrite, onClose, onChange }: { file: FileItem; canWrite: boolean; onClose: () => void; onChange: (x: ProjectFiles) => void }) {
  const query = useQuery({ queryKey: ['file-versions', file.id], queryFn: () => api.files.versions(file.id) })
  const restore = useMutation({
    mutationFn: (v: FileItem) => api.files.restoreVersion(v.id),
    onSuccess: (x, v) => {
      onChange(x)
      toast.success(tr('Version {version} rétablie : elle devient la dernière', { version: v.version }))
      onClose()
    },
    onError: (e: Error) => toast.error(e.message),
  })
  const list = [...(query.data ?? [])].sort((a, b) => b.version - a.version)
  const latest = list[0]?.version
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent title={tr('Versions de « {filename} »', { filename: file.filename })} description={tr('Chaque dépôt garde la version précédente ; rétablir une version en fait une copie, l’historique ne se perd pas.')}>
        {query.isPending && <p className="m-0 text-muted">{tr('Chargement…')}</p>}
        <ul className="m-0 flex list-none flex-col p-0">
          {list.map((v) => (
            <li key={v.id} className="flex flex-wrap items-center gap-x-3 gap-y-1 border-t border-line py-2 first:border-t-0">
              <span className="w-8 font-semibold">v{v.version}</span>
              <DocumentLink url={v.url} filename={v.filename} className="min-w-0 flex-1 truncate">
                {v.filename}
              </DocumentLink>
              <span className="text-[length:var(--sl-text-small)] text-muted">
                {fileSize(v.size)} · {v.author} · {dateTime(v.created_at)}
              </span>
              {v.version === latest ? (
                <Badge tone="calm">{tr('Actuelle')}</Badge>
              ) : (
                canWrite && (
                  <Button size="sm" variant="secondary" disabled={restore.isPending} onClick={() => restore.mutate(v)}>{tr('Rétablir')}</Button>
                )
              )}
            </li>
          ))}
        </ul>
      </DialogContent>
    </Dialog>
  )
}

const ACTIONS: Record<string, string> = {
  code: 'Code demandé',
  open: tr('Ouverture (code confirmé)'),
  download: tr('Téléchargement'),
  upload: tr('Dépôt'),
  refused: tr('Dépôt refusé par l’antivirus'),
}

function ShareDialog({ folder, onClose, onChange }: { folder: FolderItem; onClose: () => void; onChange: () => void }) {
  const qc = useQueryClient()
  const key = ['shares', folder.id]
  const query = useQuery({ queryKey: key, queryFn: () => api.files.shares(folder.id) })
  const [form, setForm] = useState({ name: '', email: '', days: 14, can_upload: false })
  const [created, setCreated] = useState<ShareItem | null>(null)
  const onError = (e: Error) => toast.error(e.message)
  const share = useMutation({
    mutationFn: () => api.files.share(folder.id, { ...form, email: form.email.trim(), name: form.name.trim() }),
    onSuccess: (s) => {
      setCreated(s)
      setForm({ name: '', email: '', days: 14, can_upload: false })
      qc.invalidateQueries({ queryKey: key })
      onChange()
    },
  })
  const revoke = useMutation({
    mutationFn: (s: ShareItem) => api.files.revoke(s.id),
    onSuccess: (list) => {
      qc.setQueryData(key, list)
      onChange()
      toast.success(tr('Partage révoqué : le lien ne fonctionne plus'))
    },
    onError,
  })
  const check = (): Issue[] => [
    ...(form.name.trim().length < 2 ? [{ field: 'name', text: tr('Le nom est à renseigner') }] : []),
    ...(!/.+@.+\..+/.test(form.email.trim()) ? [{ field: 'email', text: tr('L’adresse électronique est à renseigner, sous la forme nom@domaine.fr') }] : []),
  ]
  const absolute = created?.link ?? null
  return (
    <FormShell
      variant="center"
      onClose={onClose}
      title={tr('Partager « {name} »', { name: folder.name })}
      description={tr('La personne reçoit un lien ; à l’ouverture, un code lui est envoyé à cette adresse seulement. Chaque accès est tracé ci-dessous.')}
      validate={absolute ? undefined : check}
      onSubmit={absolute ? undefined : () => share.mutateAsync()}
      onDone={() => {}}
      submitLabel={absolute ? undefined : tr('Partager le dossier')}
      dirty={absolute ? false : undefined}
    >
        <div className="flex flex-col gap-5">
          {absolute ? (
            <div className="flex flex-col gap-2 rounded-ui-sm border border-line bg-sunken p-3">
              <p className="m-0 font-semibold">{tr('Partage envoyé à {name}', { name: created?.name })}</p>
              <p className="m-0 text-[length:var(--sl-text-small)] text-muted">{tr('Le lien est parti par courriel à {email}. Vous pouvez aussi le copier ici : il n’est affiché qu’une fois, et le code de confirmation n’ira qu’à cette adresse.', { email: created?.email })}</p>
              <div className="flex gap-2">
                <Input readOnly value={absolute} onFocus={(e) => e.currentTarget.select()} aria-label={tr('Lien de partage')} />
                <Button
                  variant="secondary"
                  onClick={() => {
                    navigator.clipboard?.writeText(absolute).then(
                      () => toast.success(tr('Lien copié')),
                      () => toast.error(tr('Copie impossible : sélectionnez le lien')),
                    )
                  }}
                >{tr('Copier')}</Button>
              </div>
              <Button size="sm" variant="ghost" className="self-start" onClick={() => setCreated(null)}>{tr('Partager avec une autre personne')}</Button>
            </div>
          ) : (
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <Field name="name" label={tr('Nom')}>
                {(id, hint, invalid) => <Input id={id} aria-describedby={hint} aria-invalid={invalid} value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} placeholder={tr('Claire Dumas')} />}
              </Field>
              <Field name="email" label={tr('Adresse électronique')}>
                {(id, hint, invalid) => <Input id={id} aria-describedby={hint} aria-invalid={invalid} type="email" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} placeholder="claire@prestataire.fr" />}
              </Field>
              <Field name="days" label={tr('Durée')}>
                {(id) => (
                  <Select id={id} value={form.days} onChange={(e) => setForm({ ...form, days: Number(e.target.value) })}>
                    {[7, 14, 30, 90].map((d) => (
                      <option key={d} value={d}>{tr('{d} jours', { d })}</option>
                    ))}
                  </Select>
                )}
              </Field>
              <div className="self-end">
                <Checkbox name="can_upload" checked={form.can_upload} onChange={(can_upload) => setForm({ ...form, can_upload })} label={tr('Peut déposer des fichiers')} />
              </div>
            </div>
          )}
          <div className="flex flex-col">
            <h3 className="m-0 mb-1 text-[length:var(--sl-text)] font-semibold">{tr('Partages de ce dossier')}</h3>
            {query.data?.length === 0 && <p className="m-0 text-muted">{tr('Aucun partage pour l’instant.')}</p>}
            <ul className="m-0 flex list-none flex-col p-0">
              {query.data?.map((s) => {
                const expired = new Date(s.expires_at) < new Date()
                return (
                  <li key={s.id} className="flex flex-col gap-1 border-t border-line py-2 first:border-t-0">
                    <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
                      <span className="min-w-0 flex-1 truncate">
                        <span className="font-medium">{s.name}</span> <span className="text-muted">· {s.email}</span>
                      </span>
                      {s.revoked ? <Badge>{tr('Révoqué')}</Badge> : expired ? <Badge>{tr('Expiré')}</Badge> : <Badge tone="calm">{tr('Jusqu’au {day}', { day: day(s.expires_at, false) })}</Badge>}
                      {s.can_upload && !s.revoked && <Badge tone="accent">{tr('Dépôt')}</Badge>}
                      {!s.revoked && !expired && (
                        <Button size="sm" variant="ghost" disabled={revoke.isPending} onClick={async () => (await askConfirm(tr('Révoquer le partage avec {name} ?', { name: s.name }), tr('Le lien cesse aussitôt de fonctionner. C’est définitif : il faudra en créer un nouveau.'), tr('Révoquer'))) && revoke.mutate(s)}>{tr('Révoquer')}</Button>
                      )}
                    </div>
                    {s.accesses.length > 0 && (
                      <details className="text-[length:var(--sl-text-small)]">
                        <summary className="cursor-pointer text-muted">{tr('Journal des accès ({length})', { length: s.accesses.length })}</summary>
                        <ul className="m-0 mt-1 flex list-none flex-col gap-0.5 p-0 text-muted">
                          {s.accesses.map((x, i) => (
                            <li key={i}>
                              {dateTime(x.at)} · {ACTIONS[x.action] ?? x.action}
                              {x.filename ? ` · ${x.filename}` : ''}
                            </li>
                          ))}
                        </ul>
                      </details>
                    )}
                  </li>
                )
              })}
            </ul>
          </div>
        </div>
    </FormShell>
  )
}
