import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'

import { api, type Exchange, type NotificationItem } from '../../api'
import { cn } from '../../lib/cn'
import { kindLabel, whyText } from '../../lib/exchanges'
import { dateTime } from '../../lib/format'
import { ReplyForm } from './InboxRow'
import { ThreadPanel } from '../../components/ThreadPanel'
import { Badge } from '../../components/ui/Badge'
import { Button, linkButton } from '../../components/ui/Button'
import { Loading } from '../../components/ui/Skeleton'
import { labelColon, tr } from '../../lib/i18n'
import { cardBox } from '../../components/ui/Card'
import { CodeMark } from '../../components/ui/CodeMark'

const exchangesQuery = { queryKey: ['exchanges'], queryFn: api.exchanges, refetchInterval: 60_000 }

/**
 * Mes échanges (lot DK) : les fils où j'ai écrit, où l'on m'a mentionné·e, ou que je suis, du
 * plus récent au plus ancien. Le serveur les recalcule à chaque lecture avec mes droits : un fil
 * devenu illisible disparaît, un projet n'est nommé que s'il est lisible. On répond sur place
 * (par la notification non lue du fil quand il y en a une, sinon dans le fil lui-même).
 */
export function MyExchanges() {
  const qc = useQueryClient()
  const q = useQuery(exchangesQuery)
  const [open, setOpen] = useState<string | null>(null)
  const read = useMutation({
    mutationFn: (ids: string[]) => api.notifications.read(ids),
    onSuccess: (n) => {
      qc.setQueryData(['notifications'], n)
      qc.invalidateQueries({ queryKey: ['exchanges'] })
    },
  })
  if (q.isPending) return <Loading text={<p className="text-muted">{tr('Chargement…')}</p>} lines={4} />
  if (q.isError) return <p className={`m-0 ${cardBox} p-4 text-muted`}>{(q.error as Error).message}</p>
  const items = q.data ?? []
  if (!items.length)
    return (
      <p className={`m-0 ${cardBox} p-4 text-muted`}>{tr('Aucun échange pour l’instant : écrivez dans le fil d’un projet ou d’une tâche, ou mentionnez quelqu’un avec « @ ».')}</p>
    )
  return (
    <ul className={`m-0 list-none overflow-hidden ${cardBox} p-0`} aria-label={tr('Mes échanges')}>
      {items.map((e) => {
        const key = `${e.kind}:${e.target_id}`
        return (
          <ExchangeRow
            key={key}
            e={e}
            open={open === key}
            onToggle={() => {
              const next = open === key ? null : key
              setOpen(next)
              if (next && e.unread_ids.length) read.mutate(e.unread_ids)
            }}
            onDone={() => {
              setOpen(null)
              qc.invalidateQueries({ queryKey: ['exchanges'] })
            }}
          />
        )
      })}
    </ul>
  )
}

function ExchangeRow({ e, open, onToggle, onDone }: { e: Exchange; open: boolean; onToggle: () => void; onDone: () => void }) {
  const unread = e.unread_ids.length > 0
  // Répondre réutilise le formulaire d'« À traiter » quand une notification désigne ce fil
  const viaNotification: NotificationItem | null = unread
    ? { id: e.unread_ids[0], kind: 'mention', title: e.title, body: null, link: e.link, urgent: false, created_at: e.last_at ?? '', read: false, thread_type: e.kind, thread_id: e.target_id, can_reply: e.can_write }
    : null
  return (
    <li className={cn('flex flex-col gap-1.5 border-b border-line px-4 py-3 last:border-0', unread && 'bg-accent-soft/40')} data-exchange>
      <span className="flex flex-wrap items-center gap-2">
        {unread && <span role="img" className="h-2.5 w-2.5 rounded-full bg-accent" aria-label={tr('Non lu')} />}
        <Badge>{kindLabel[e.kind]}</Badge>
        {e.project_name && e.kind !== 'project' && <span className="min-w-0 truncate text-[length:var(--sl-text-min)] text-muted" title={e.project_name}><CodeMark code={e.project_code} />{e.project_name}</span>}
        {e.last_at && <span className="ml-auto text-[length:var(--sl-text-min)] text-muted">{dateTime(e.last_at)}</span>}
      </span>
      <span className={cn('text-ink', unread && 'font-semibold')}><CodeMark code={e.code} />{e.title}</span>
      {e.excerpt ? (
        <span className="line-clamp-2 text-muted">
          {e.last_author && <span className="font-medium text-ink">{labelColon(e.last_author)}</span>}
          {e.excerpt}
        </span>
      ) : (
        <span className="text-muted">{tr('Pas encore de message.')}</span>
      )}
      <span className="text-[length:var(--sl-text-min)] text-muted">
        {whyText(e.why)}
        {e.messages > 0 && tr(' · {messages} message{v}', { messages: e.messages, v: e.messages > 1 ? 's' : '' })}
      </span>
      <span className="flex flex-wrap gap-2">
        <Button size="sm" variant={open ? 'secondary' : 'primary'} aria-expanded={open} onClick={onToggle}>
          {open ? tr('Fermer le fil') : e.can_write ? tr('Ouvrir et répondre') : tr('Ouvrir le fil')}
        </Button>
        <a href={e.link} className={linkButton('ghost', 'sm')}>{tr('Aller à l’élément')}</a>
      </span>
      {open &&
        (viaNotification && e.can_write && e.kind === 'request' ? (
          <ReplyForm item={viaNotification} onDone={onDone} />
        ) : e.kind === 'request' ? (
          <p className="m-0 text-muted">{tr('Le fil d’une demande se lit dans sa fiche.')}</p>
        ) : (
          <div className="-mx-4 border-t border-line">
            <ThreadPanel kind={e.kind} id={e.target_id} projectId={e.project_id ?? undefined} show="comments" />
          </div>
        ))}
    </li>
  )
}
