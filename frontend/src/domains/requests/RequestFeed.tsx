import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useRef, useState } from 'react'

import { api, type RequestDetail, type Thread } from '../../api'
import { CommentView, threadQuery, ThreadTrash, useFileActions } from '../../components/ThreadPanel'
import { ActionsButton } from '../../components/ui/ContextMenu'
import { Button } from '../../components/ui/Button'
import { Card, CardHeader } from '../../components/ui/Card'
import { RichTextEditor } from '../../components/ui/RichTextEditor'
import { toast } from '../../components/ui/toast'
import { dateTime } from '../../lib/format'
import { tr } from '../../lib/i18n'
import { feedEntries, FEED_SHOWN } from '../../lib/requestFeed'
import { statusLabel } from '../../lib/lineup'
import { plainText } from '../../lib/richText'
import { fileSize } from '../../lib/thread'
import { DocumentLink } from '../../components/DocumentLink'

/**
 * Fil d'une demande (0.5.3, A10) : dépôt, statuts, décisions, messages et pièces jointes au même
 * endroit, le plus récent en bas, un seul champ pour écrire sous le fil. Le demandeur et
 * l'instruction sont prévenus d'office (pas de mention sur une demande).
 */
export function RequestFeed({ r }: { r: RequestDetail }) {
  const qc = useQueryClient()
  const query = useQuery(threadQuery('request', r.id))
  const set = (t: Thread) => qc.setQueryData(['thread', 'request', r.id], t)
  const t = query.data
  return (
    <Card>
      <CardHeader title={tr('Fil de la demande')} subtitle={tr('Dépôt, instruction, décisions et messages : le demandeur et l\'instruction sont prévenus.')} />
      {query.isError ? (
        <p className="m-0 px-5 py-4 text-muted">{(query.error as Error).message}</p>
      ) : !t ? (
        <p className="m-0 px-5 py-4 text-muted">{tr('Chargement…')}</p>
      ) : (
        <Feed t={t} r={r} onChange={set} />
      )}
    </Card>
  )
}

function Feed({ t, r, onChange }: { t: Thread; r: RequestDetail; onChange: (t: Thread) => void }) {
  const [all, setAll] = useState(false)
  const entries = feedEntries(t)
  const hidden = all ? 0 : Math.max(0, entries.length - FEED_SHOWN)
  const shown = entries.slice(hidden)
  const messages = t.comments.filter((c) => !c.deleted).length
  const { restore, remove } = useFileActions(onChange)
  return (
    <div className="flex flex-col">
      {hidden > 0 && (
        <button type="button" className="min-h-[var(--sl-target-min)] border-b border-line px-5 py-2 text-left text-[length:var(--sl-text-small)] text-accent hover:underline max-sm:min-h-11" onClick={() => setAll(true)}>
          {hidden === 1 ? tr('Voir l\'entrée plus ancienne') : tr('Voir les {hidden} entrées plus anciennes', { hidden })}
        </button>
      )}
      {messages === 0 && <p className="m-0 border-b border-line px-5 py-3 text-muted">{tr('Pas encore de message : posez une question ou ajoutez une précision.')}</p>}
      <ol className="m-0 flex list-none flex-col p-0" aria-label={tr('Fil de la demande')}>
        {shown.map((e) =>
          e.type === 'event' ? (
            <li key={`e${e.item.id}`} className="flex flex-wrap items-baseline gap-x-2.5 gap-y-0.5 border-b border-line bg-sunken px-5 py-2 text-muted">
              {e.item.status ? (
                <span className="rounded-ui-sm border border-line bg-surface px-2 text-[length:var(--sl-text-min)] text-ink">{tr('Statut : {v}', { v: statusLabel[e.item.status].toLowerCase() })}</span>
              ) : null}
              <b className="text-[length:var(--sl-text-small)] font-semibold text-ink">{e.item.author ?? '—'}</b>
              <span className="text-[length:var(--sl-text-small)]">{dateTime(e.item.created_at)}</span>
              {e.item.comment && <p className="m-0 mt-0.5 w-full whitespace-pre-line text-ink">{e.item.comment}</p>}
            </li>
          ) : e.type === 'message' ? (
            <li key={`m${e.item.id}`} className="list-none border-b border-line px-5 py-2.5">
              {t.moved.includes(e.item.id) && <span className="text-[length:var(--sl-text-min)] text-muted">{tr('repris de l\'ancien historique')}</span>}
              <ol className="m-0 list-none p-0">
                <CommentView c={e.item} onChange={onChange} images={t.can_write ? { kind: t.kind, id: t.target_id } : undefined} />
              </ol>
            </li>
          ) : (
            <li key={`f${e.item.id}`} className="flex flex-wrap items-baseline gap-x-2.5 border-b border-line px-5 py-2 text-[length:var(--sl-text-small)]">
              <b className="font-semibold">{e.item.author}</b>
              <span className="text-muted">{dateTime(e.item.created_at)}</span>
              <DocumentLink url={e.item.url} filename={e.item.filename} className="min-w-0 flex-1 truncate">
                {e.item.filename} · {fileSize(e.item.size)}
              </DocumentLink>
              {e.item.can_delete && <ActionsButton label={tr('Actions de {filename}', { filename: e.item.filename })} actions={[{ label: tr('Retirer'), danger: true, onSelect: () => remove.mutate(e.item) }]} />}
            </li>
          ),
        )}
      </ol>
      {t.removed.length > 0 && <ThreadTrash t={t} onChange={onChange} onRestore={(a) => restore.mutate(a)} />}
      {t.can_write ? <Composer t={t} r={r} onChange={onChange} /> : <p className="m-0 px-5 py-3 text-[length:var(--sl-text-small)] text-muted">{tr('Vos droits permettent de lire ce fil.')}</p>}
    </div>
  )
}

function Composer({ t, r, onChange }: { t: Thread; r: RequestDetail; onChange: (t: Thread) => void }) {
  const [text, setText] = useState('')
  const [round, setRound] = useState(0)
  const [said, setSaid] = useState('')
  const input = useRef<HTMLInputElement>(null)
  const onError = (e: Error) => toast.error(e.message)
  const send = useMutation({
    mutationFn: () => api.threads.comment(t.kind, t.target_id, text.trim(), []),
    onSuccess: (x) => {
      onChange(x)
      setText('')
      setRound((n) => n + 1) // l'éditeur renaît avec le focus : on écrit la suite tout de suite
      setSaid(tr('Message envoyé'))
    },
    onError,
  })
  const upload = useMutation({
    mutationFn: async (files: File[]) => {
      let last: Thread | null = null
      for (const f of files) last = await api.threads.upload(t.kind, t.target_id, f)
      return last
    },
    onSuccess: (x) => {
      if (x) {
        onChange(x)
        setSaid(tr('Fichier joint'))
      }
    },
    onError,
  })
  const pick = (list: FileList | null) => {
    const files = [...(list ?? [])]
    const tooBig = files.find((f) => f.size > t.max_mb * 1024 * 1024)
    if (tooBig) return toast.error(tr('« {name} » dépasse {max_mb} Mo', { name: tooBig.name, max_mb: t.max_mb }))
    if (files.length) upload.mutate(files)
  }
  const empty = !plainText(text).trim() && !text.includes('<img')
  const label = r.mine ? tr('Écrire à l\'instruction') : tr('Écrire à {name} et à l\'instruction', { name: r.requester_name })
  return (
    <div className="flex flex-col gap-2 px-5 py-3">
      <RichTextEditor
        key={round}
        autoFocus={round > 0}
        value={text}
        rows={2}
        aria-label={label}
        placeholder={label}
        images={{ kind: t.kind, id: t.target_id }}
        onChange={setText}
        onKeyDown={(e) => {
          if (e.key === 'Enter' && (e.ctrlKey || e.metaKey) && !empty) {
            e.preventDefault()
            send.mutate()
          }
        }}
      />
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="text-[length:var(--sl-text-min)] text-muted max-sm:hidden">{tr('Ctrl + Entrée pour envoyer · images collées acceptées')}</span>
        <span className="flex gap-2 max-sm:w-full max-sm:justify-end">
          <Button size="sm" variant="ghost" className="max-sm:min-h-11" disabled={upload.isPending} onClick={() => input.current?.click()}>{tr('Joindre un fichier')}</Button>
          <input ref={input} type="file" multiple className="sr-only" aria-label={tr('Fichiers à joindre')} accept={t.extensions.join(',')} onChange={(e) => { pick(e.target.files); e.target.value = '' }} />
          <Button size="sm" variant="primary" className="max-sm:min-h-11" disabled={empty || send.isPending} onClick={() => send.mutate()}>{tr('Envoyer le message')}</Button>
        </span>
      </div>
      <span role="status" className="sr-only">{said}</span>
    </div>
  )
}
