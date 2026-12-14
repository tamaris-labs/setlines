import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { target } from '../lib/hashTarget'
import { useRef, useState, type DragEvent } from 'react'

import { api, type CommentItem, type ImageTarget, type NamedRef, type RemovedAttachment, type Thread, type ThreadKind } from '../api'
import { dateTime, day } from '../lib/format'
import { plainText } from '../lib/richText'
import { fileSize, keptMentions } from '../lib/thread'
import { ActionsButton } from './ui/ContextMenu'
import { Button, SectionAction } from './ui/Button'
import { Dialog, DialogClose, DialogContent } from './ui/Dialog'
import { RichText } from './ui/RichText'
import { RichTextEditor } from './ui/RichTextEditor'
import { notifyWithUndo, toast } from './ui/toast'
import { ByDevice } from './ui/ByDevice'
import { tr } from '../lib/i18n'
import { DocumentLink } from './DocumentLink'

export const threadQuery = (kind: ThreadKind, id: string) => ({ queryKey: ['thread', kind, id], queryFn: () => api.threads.get(kind, id) })

/**
 * Échanges et documents d'un objet (projet, tâche, demande). Ce qui s'affiche et ce qu'on peut
 * faire suivent les droits de la personne sur l'objet ; le serveur le vérifie de toute façon.
 */
export function ThreadPanel({ kind, id, projectId, show = 'both' }: { kind: ThreadKind; id: string; projectId?: string; show?: 'both' | 'files' | 'comments' }) {
  const qc = useQueryClient()
  const query = useQuery(threadQuery(kind, id))
  const set = (t: Thread) => {
    qc.setQueryData(['thread', kind, id], t)
    if (projectId) qc.invalidateQueries({ queryKey: ['thread-counts', projectId] })
  }
  const t = query.data
  if (query.isError) return <p className="m-0 px-5 py-4 text-muted">{(query.error as Error).message}</p>
  if (!t) return <p className="m-0 px-5 py-4 text-muted">{tr('Chargement…')}</p>
  return (
    <div className="flex flex-col">
      {show !== 'comments' && <Files t={t} onChange={set} />}
      {show !== 'files' && <Comments t={t} onChange={set} />}
    </div>
  )
}

/** Retirer une pièce d'un fil, ou la restaurer : réversible (corbeille), une notification permet
 * d'annuler tout de suite. Commun au fil d'un projet et à celui d'une demande (0.5.3). */
export function useFileActions(onChange: (t: Thread) => void) {
  const onError = (e: Error) => toast.error(e.message)
  const restore = useMutation({
    mutationFn: (a: { id: string; filename: string }) => api.threads.restoreFile(a.id),
    onSuccess: (x, a) => {
      onChange(x)
      toast.success(tr('« {filename} » restauré', { filename: a.filename }))
    },
    onError,
  })
  const remove = useMutation({
    mutationFn: (a: { id: string; filename: string }) => api.threads.removeFile(a.id),
    onSuccess: (x, a) => {
      onChange(x)
      notifyWithUndo(tr('« {filename} » retiré · restaurable {retention_days} jours', { filename: a.filename, retention_days: x.retention_days }), () => restore.mutate(a))
    },
    onError,
  })
  return { restore, remove }
}

function Files({ t, onChange }: { t: Thread; onChange: (t: Thread) => void }) {
  const input = useRef<HTMLInputElement>(null)
  const [over, setOver] = useState(false)
  const onError = (e: Error) => toast.error(e.message)
  const upload = useMutation({
    mutationFn: async (files: File[]) => {
      let last: Thread | null = null
      for (const f of files) last = await api.threads.upload(t.kind, t.target_id, f)
      return last
    },
    onSuccess: (x) => {
      if (x) onChange(x)
    },
    onError,
  })
  const { restore, remove } = useFileActions(onChange)
  const pick = (list: FileList | null) => {
    const files = [...(list ?? [])]
    const tooBig = files.find((f) => f.size > t.max_mb * 1024 * 1024)
    if (tooBig) return toast.error(tr('« {name} » dépasse {max_mb} Mo', { name: tooBig.name, max_mb: t.max_mb }))
    if (files.length) upload.mutate(files)
  }
  const drop = (e: DragEvent) => {
    e.preventDefault()
    setOver(false)
    if (t.can_write) pick(e.dataTransfer.files)
  }
  return (
    <section aria-label={tr('Documents')} className="flex flex-col border-b border-line" onDragOver={(e) => { e.preventDefault(); if (t.can_write) setOver(true) }} onDragLeave={() => setOver(false)} onDrop={drop}>
      <div className="flex flex-wrap items-center justify-between gap-2 px-5 py-2.5">
        <h3 className="m-0 text-[length:var(--sl-text)] font-semibold">{tr('Documents ({length})', { length: t.attachments.length })}</h3>
        {t.can_write && (
          <>
            <SectionAction word={tr('Fichier')} full={tr('Joindre un fichier')} disabled={upload.isPending} onClick={() => input.current?.click()} />
            <input ref={input} type="file" multiple className="sr-only" aria-label={tr('Fichiers à joindre')} accept={t.extensions.join(',')} onChange={(e) => { pick(e.target.files); e.target.value = '' }} />
          </>
        )}
      </div>
      {over && <div className="mx-5 mb-3 rounded-ui-sm border-2 border-dashed border-accent bg-accent-soft px-4 py-5 text-center text-accent">{tr('Déposez les fichiers ici')}</div>}
      {t.attachments.length === 0 && !over && <p className="m-0 px-5 pb-3 text-muted">{t.can_write ? <ByDevice pointer={tr('Aucun document. Glissez un fichier ici ({max_mb} Mo au plus).', { max_mb: t.max_mb })} touch={tr('Aucun document. « + Fichier » ({max_mb} Mo au plus).', { max_mb: t.max_mb })} /> : tr('Aucun document.')}</p>}
      <ul className="m-0 flex list-none flex-col p-0">
        {t.attachments.map((a) => (
          <li key={a.id} className="flex flex-wrap items-center gap-x-3 gap-y-0.5 border-t border-line px-5 py-2">
            <DocumentLink url={a.url} filename={a.filename} className="min-w-0 flex-1 truncate font-medium">
              {a.filename}
            </DocumentLink>
            <span className="text-[length:var(--sl-text-small)] text-muted">
              {fileSize(a.size)} · {a.author} · {dateTime(a.created_at)}
            </span>
            {a.can_delete && (
              <Button size="sm" variant="ghost" aria-label={tr('Retirer {filename}', { filename: a.filename })} disabled={remove.isPending} onClick={() => remove.mutate(a)}>{tr('Retirer')}</Button>
            )}
          </li>
        ))}
      </ul>
      {t.removed.length > 0 && <ThreadTrash t={t} onChange={onChange} onRestore={(a) => restore.mutate(a)} />}
    </section>
  )
}

/** Corbeille du fil : documents retirés, restaurables jusqu'à leur purge. */
export function ThreadTrash({ t, onChange, onRestore }: { t: Thread; onChange: (t: Thread) => void; onRestore: (a: RemovedAttachment) => void }) {
  const [confirm, setConfirm] = useState<RemovedAttachment | null>(null)
  const purge = useMutation({
    mutationFn: (a: RemovedAttachment) => api.threads.purgeFile(a.id),
    onSuccess: (x, a) => {
      onChange(x)
      setConfirm(null)
      toast.success(tr('« {filename} » supprimé définitivement', { filename: a.filename }))
    },
    onError: (e: Error) => toast.error(e.message),
  })
  return (
    <details className="border-t border-line px-5 py-2">
      <summary className="cursor-pointer text-[length:var(--sl-text-small)] text-muted">{tr('Retirés récemment ({length}) · restaurables {retention_days} jours', { length: t.removed.length, retention_days: t.retention_days })}</summary>
      <ul className="m-0 mt-1 flex list-none flex-col p-0">
        {t.removed.map((a) => (
          <li key={a.id} className="flex flex-wrap items-center gap-x-3 gap-y-1 border-t border-line py-2 first:border-t-0">
            <span className="min-w-0 flex-1 truncate text-muted line-through decoration-muted/50" title={a.filename}>{a.filename}</span>
            <span className="text-[length:var(--sl-text-min)] text-muted">{tr('retiré {v}le {day} · jusqu\'au {day2}', { v: a.removed_by ? `par ${a.removed_by} ` : '', day: day(a.removed_at, false), day2: day(a.restorable_until, false) })}</span>
            <span className="flex gap-1.5">
              <Button size="sm" variant="secondary" onClick={() => onRestore(a)}>{tr('Restaurer')}</Button>
              {a.can_purge && (
                <Button size="sm" variant="danger" onClick={() => setConfirm(a)}>{tr('Supprimer définitivement')}</Button>
              )}
            </span>
          </li>
        ))}
      </ul>
      {confirm && (
        <Dialog open onOpenChange={(o) => !o && setConfirm(null)}>
          <DialogContent title={tr('Supprimer définitivement ?')} description={tr('« {filename} » sera effacé du stockage. Il ne pourra plus être restauré ; seule la trace de sa suppression restera au journal.', { filename: confirm.filename })}>
            <div className="flex justify-end gap-2">
              <DialogClose asChild>
                <Button variant="ghost">{tr('Garder dans la corbeille')}</Button>
              </DialogClose>
              {/* Confirmation : cette fenêtre nomme le fichier */}
              <Button variant="danger" disabled={purge.isPending} onClick={() => purge.mutate(confirm)}>{tr('Supprimer « {v} »', { v: confirm.filename.length > 28 ? `${confirm.filename.slice(0, 27)}…` : confirm.filename })}</Button>
            </div>
          </DialogContent>
        </Dialog>
      )}
    </details>
  )
}

function Comments({ t, onChange }: { t: Thread; onChange: (t: Thread) => void }) {
  const [text, setText] = useState('')
  const [chosen, setChosen] = useState<NamedRef[]>([])
  const onError = (e: Error) => toast.error(e.message)
  const send = useMutation({
    mutationFn: () => api.threads.comment(t.kind, t.target_id, text.trim(), keptMentions(text, chosen).map((p) => p.id)),
    onSuccess: (x) => {
      onChange(x)
      setText('')
      setChosen([])
    },
    onError,
  })
  const empty = !plainText(text).trim() && !text.includes('<img')
  return (
    <section aria-label={tr('Échanges')} className="flex flex-col">
      <h3 className="m-0 px-5 pt-3 pb-1 text-[length:var(--sl-text)] font-semibold">{tr('Échanges ({length})', { length: t.comments.filter((c) => !c.deleted).length })}</h3>
      {t.comments.length === 0 && <p className="m-0 px-5 pb-3 text-muted">{tr('Pas encore de message.')}</p>}
      <ol className="m-0 flex list-none flex-col gap-3 px-5 py-2">
        {t.comments.map((c) => (
          <CommentView key={c.id} c={c} onChange={onChange} images={t.can_write ? { kind: t.kind, id: t.target_id } : undefined} />
        ))}
      </ol>
      {t.can_write ? (
        <div className="relative flex flex-col gap-2 border-t border-line px-5 py-3">
          <RichTextEditor
            value={text}
            rows={2}
            aria-label={tr('Votre message')}
            placeholder={tr('Écrire un message… @ pour mentionner quelqu’un')}
            images={{ kind: t.kind, id: t.target_id }}
            mentionable={t.mentionable}
            onMention={(p) => setChosen((c) => [...c, p])}
            onChange={setText}
            onKeyDown={(e) => {
              if (e.key === 'Enter' && (e.ctrlKey || e.metaKey) && !empty && !send.isPending) {
                e.preventDefault()
                send.mutate()
              }
            }}
          />
          <div className="flex items-center justify-between gap-2">
            <span className="text-[length:var(--sl-text-min)] text-muted">
              {/* L'aide du clavier d'ordinateur n'a pas de sens au téléphone (0.7.3) */}
              <span className="max-lg:hidden">{tr('Ctrl + Entrée pour envoyer')} · </span>
              {tr('Seules les personnes qui voient cet élément peuvent être mentionnées.')}
            </span>
            <Button size="sm" variant="primary" disabled={empty} busy={send.isPending} onClick={() => send.mutate()}>{tr('Envoyer le message')}</Button>
          </div>
        </div>
      ) : (
        <p className="m-0 border-t border-line px-5 py-3 text-[length:var(--sl-text-small)] text-muted">{tr('Vos droits permettent de lire ces échanges.')}</p>
      )}
    </section>
  )
}

export function CommentView({ c, onChange, images }: { c: CommentItem; onChange: (t: Thread) => void; images?: ImageTarget }) {
  const [editing, setEditing] = useState(false)
  const [draft, setDraft] = useState(c.body ?? '')
  const onError = (e: Error) => toast.error(e.message)
  const edit = useMutation({ mutationFn: () => api.threads.edit(c.id, draft.trim()), onSuccess: (x) => { onChange(x); setEditing(false) }, onError })
  const remove = useMutation({ mutationFn: () => api.threads.remove(c.id), onSuccess: (x) => { onChange(x); setAsking(false) }, onError })
  // Retirer un message efface son texte : on le confirme sur place, sans fenêtre
  const [asking, setAsking] = useState(false)
  return (
    <li className="flex flex-col gap-1 rounded-ui-sm" {...target('message', c.id)}>
      <div className="flex flex-wrap items-baseline gap-x-2">
        <span className="font-semibold">{c.author}</span>
        <span className="text-[length:var(--sl-text-min)] text-muted">
          {dateTime(c.created_at)}
          {c.edited_at && tr(' · modifié')}
        </span>
        {!c.deleted && (
          <span className="ml-auto flex gap-1">
            {/* Dans un menu (rc.17) : le fil se lit sans « Retirer » sur chaque message */}
            {!asking && !editing && (
              <ActionsButton
                label={tr('Actions du message de {author}', { author: c.author })}
                actions={[...(c.mine ? [{ label: tr('Modifier'), onSelect: () => setEditing(true) }] : []), ...(c.can_delete ? [{ label: tr('Retirer'), danger: true, onSelect: () => setAsking(true) }] : [])]}
              />
            )}
            {c.can_delete && asking && (
              <span className="flex items-center gap-2 text-[length:var(--sl-text-min)]" role="group" aria-label={tr('Confirmer le retrait')}>
                <span className="text-rough">{tr('Retirer ce message ? Son texte sera effacé.')}</span>
                {/* Confirmation : demandée sur place, sans fenêtre */}
                <button type="button" className="font-semibold text-rough hover:underline" disabled={remove.isPending} onClick={() => remove.mutate()}>{tr('Retirer')}</button>
                <button type="button" className="text-muted hover:text-ink" autoFocus onClick={() => setAsking(false)}>{tr('Garder')}</button>
              </span>
            )}
          </span>
        )}
      </div>
      {c.deleted ? (
        <p className="m-0 text-muted italic">{tr('Message retiré.')}</p>
      ) : editing ? (
        <div className="flex flex-col gap-1.5">
          <RichTextEditor value={draft} onChange={setDraft} rows={2} aria-label={tr('Modifier le message')} images={images} />
          <div className="flex gap-2">
            <Button size="sm" variant="primary" disabled={!draft.trim() || edit.isPending} onClick={() => edit.mutate()}>{tr('Enregistrer le message')}</Button>
            <Button size="sm" variant="ghost" onClick={() => setEditing(false)}>{tr('Annuler')}</Button>
          </div>
        </div>
      ) : (
        <RichText text={c.body ?? ''} mentions={c.mentions.map((m) => m.name)} />
      )}
    </li>
  )
}
