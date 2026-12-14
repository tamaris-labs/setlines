import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'

import { api, type NotificationItem, type Notifications } from '../../api'
import { cn } from '../../lib/cn'
import { dateTime } from '../../lib/format'
import { Badge } from '../../components/ui/Badge'
import { Button, linkButton } from '../../components/ui/Button'
import { toast } from '../../components/ui/toast'
import { SwipeRow } from '../../components/ui/SwipeRow'
import { gestureLabel } from '../../lib/rowGestures'
import { IconCornerUpLeft, IconMailOpened } from '@tabler/icons-react'
import { tr } from '../../lib/i18n'

export const kindLabel: Record<string, string> = {
  invitation: tr('Invitation'),
  action: tr('Action'),
  'action-late': tr('Action en retard'),
  'milestone-risk': tr('Date menacée'),
  report: tr('Compte rendu'),
  request: tr('Demande'),
  mention: tr('Mention'),
  message: tr('Message'),
  task: tr('Tâche'),
  arbitration: tr('Arbitrage'),
  'sponsor-alert': tr('Alerte commanditaire'),
  'weather-alert': tr('Alerte météo'),
}

/**
 * Répondre à une notification (lot DI) : le message part dans le fil d'échanges de l'élément,
 * par la route de la notification, qui reprend les fonctions et les droits des échanges ; la
 * notification est alors marquée lue et l'on reste dans la liste.
 */
export function ReplyForm({ item, onDone, autoFocus = true }: { item: NotificationItem; onDone: () => void; autoFocus?: boolean }) {
  const qc = useQueryClient()
  const [text, setText] = useState('')
  const send = useMutation({
    mutationFn: () => api.notifications.reply(item.id, text.trim()),
    onSuccess: (n: Notifications) => {
      qc.setQueryData(['notifications'], n)
      if (item.thread_type && item.thread_id) qc.invalidateQueries({ queryKey: ['thread', item.thread_type, item.thread_id] })
      toast.success(tr('Réponse envoyée'))
      setText('')
      onDone()
    },
    onError: (e: Error) => toast.error(e.message),
  })
  return (
    <form
      className="flex flex-col gap-2"
      onSubmit={(e) => {
        e.preventDefault()
        if (text.trim()) send.mutate()
      }}
    >
      <textarea
        value={text}
        rows={3}
        maxLength={5000}
        autoFocus={autoFocus}
        aria-label={tr('Votre réponse')}
        placeholder={tr('Écrire une réponse…')}
        onChange={(e) => setText(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === 'Enter' && (e.ctrlKey || e.metaKey) && text.trim()) {
            e.preventDefault()
            send.mutate()
          }
        }}
        className="w-full resize-y rounded-ui-sm border border-line-strong bg-surface px-3 py-2 text-ink placeholder:text-muted focus-visible:border-focus"
      />
      <span className="flex flex-wrap items-center justify-end gap-2">
        <Button size="sm" variant="ghost" onClick={onDone}>{tr('Annuler')}</Button>
        <Button size="sm" variant="primary" type="submit" disabled={!text.trim() || send.isPending}>{tr('Envoyer la réponse')}</Button>
      </span>
    </form>
  )
}

/**
 * Ligne d'« À traiter » au téléphone et sur tablette : l'en-tête (non lue, type, heure), le
 * titre, le détail, puis les actions en boutons simples (Répondre, Ouvrir, Marquer lu). La
 * racine est l'élément de liste. Balayage (lot DJ, MG) : vers la gauche « Marquer lu » (avec
 * « Annuler », par `onSwipeRead`), vers la droite « Répondre » quand la notification le permet ;
 * chaque geste double le bouton visible de la ligne.
 */
export function InboxRow({
  item,
  reading,
  onRead,
  onReply,
  onSwipeRead,
  className,
}: {
  item: NotificationItem
  reading: boolean
  onRead: (ids: string[]) => void
  onReply?: (item: NotificationItem) => void
  /** Marquer lu par balayage : l'appelant propose « Annuler » */
  onSwipeRead?: (item: NotificationItem) => void
  className?: string
}) {
  const canReply = Boolean(item.can_reply && onReply)
  return (
    <SwipeRow
      className={cn('border-b border-line last:border-0', className)}
      data-inbox-item
      left={!item.read && onSwipeRead ? { label: gestureLabel.read, tone: 'accent', icon: <IconMailOpened size={20} aria-hidden="true" />, onCommit: () => onSwipeRead(item) } : null}
      right={canReply ? { label: gestureLabel.reply, tone: 'calm', icon: <IconCornerUpLeft size={20} aria-hidden="true" />, onCommit: () => onReply?.(item) } : null}
    >
    <div className={cn('flex flex-col gap-2 px-4 py-3', !item.read && 'bg-accent-soft/40')}>
      <span className="flex flex-wrap items-center gap-2">
        {!item.read && <span role="img" className="h-2.5 w-2.5 rounded-full bg-accent" aria-label={tr('Non lue')} />}
        <Badge tone={item.urgent ? 'rough' : 'neutral'}>{kindLabel[item.kind] ?? item.kind}</Badge>
        <span className="text-[length:var(--sl-text-min)] text-muted">{dateTime(item.created_at)}</span>
      </span>
      <span className={cn('text-ink', !item.read && 'font-semibold')}>{item.title}</span>
      {item.body && <span className="text-muted">{item.body}</span>}
      <span className="flex gap-2" data-inbox-actions>
        {canReply && (
          <Button size="sm" variant="secondary" className="flex-1 justify-center" onClick={() => onReply?.(item)}>{tr('Répondre')}</Button>
        )}
        {item.link && (
          <a href={item.link} onClick={() => !item.read && onRead([item.id])} className={cn(linkButton('secondary', 'sm'), 'flex-1 justify-center')}>{tr('Ouvrir')}</a>
        )}
        {!item.read && (
          <Button size="sm" variant="ghost" className="flex-1 justify-center" disabled={reading} onClick={() => onRead([item.id])}>{tr('Marquer lu')}</Button>
        )}
      </span>
    </div>
    </SwipeRow>
  )
}
