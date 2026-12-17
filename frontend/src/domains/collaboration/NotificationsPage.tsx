import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { api, type NotificationItem, type Notifications } from '../../api'
import { InboxRow, ReplyForm, kindLabel } from './InboxRow'
import { WeatherAlerts } from './WeatherAlerts'
import { Badge } from '../../components/ui/Badge'
import { Button } from '../../components/ui/Button'
import { CodeMark } from '../../components/ui/CodeMark'
import { Field, Textarea } from '../../components/ui/Field'
import { FormShell } from '../../components/ui/FormShell'
import { Card, CardHeader, cardBox } from '../../components/ui/Card'
import { UNDO_MS, notifyWithUndo, toast } from '../../components/ui/toast'
import { deferredRead } from '../../lib/rowGestures'
import { cn } from '../../lib/cn'
import { dateTime, localToday } from '../../lib/format'
import { mondayOf } from '../../lib/timesheet'
import { useMe } from '../../lib/session'
import { EmptyState } from '../../components/ui/EmptyState'
import { QueryState, type QueryLike } from '../../components/ui/QueryState'
import { ScreenHeader } from '../../components/ui/ScreenHeader'
import { useMobile } from '../../lib/breakpoint'
import { groupCount, inboxByProject, isOpen, NO_PROJECT_KEY } from '../../lib/inbox'
import { useState, type ReactNode } from 'react'
import { tr } from '../../lib/i18n'
import { notificationsQuery } from './notificationsQuery'


/**
 * « À traiter » au téléphone (lot DC, P3.1 ; lot DI ; rc.18) : la liste d'abord, groupée par
 * projet sous des en-têtes repliables (nom et nombre ; « Sans projet » à part, en dernier), non
 * lues en tête ; chaque élément se traite sur place : Répondre quand il vient d'un fil d'échanges
 * où l'on peut écrire (feuille du bas, sans quitter la liste), Ouvrir, Marquer lu. Les réglages de courriel suivent, repliés. Même
 * requête et mêmes droits que l'ordinateur : le projet n'est nommé que s'il est lisible.
 */
function MobileInbox({ n, query, onRead, reading, settings }: { n?: Notifications; query: QueryLike<Notifications>; onRead: (ids?: string[]) => void; reading: boolean; settings: ReactNode }) {
  const groups = inboxByProject(n?.items ?? [])
  // Groupes ouverts ou repliés à la main ; sinon, ouverts s'ils ont des non lues
  const [toggled, setToggled] = useState<Map<string, boolean>>(() => new Map())
  const [replying, setReplying] = useState<NotificationItem | null>(null)
  const qc = useQueryClient()
  // Marquer lu par balayage (lot DJ, MG) : la ligne passe lue tout de suite à l'écran ; l'écriture
  // part à la fin du délai d'« Annuler » (l'API n'a pas de « marquer non lu »)
  const setLocalRead = (id: string, read: boolean) =>
    qc.setQueryData<Notifications>(['notifications'], (old) =>
      old && { ...old, unread: Math.max(0, old.unread + (read ? -1 : 1)), items: old.items.map((i) => (i.id === id ? { ...i, read } : i)) },
    )
  const swipeRead = (item: NotificationItem) => {
    setLocalRead(item.id, true)
    const r = deferredRead(
      item.id,
      {
        // Appel direct (pas la mutation de l'écran) : il part même si l'on a quitté l'écran entre-temps
        commit: (ids) => void api.notifications.read(ids).then((fresh) => qc.setQueryData(['notifications'], fresh), (e: Error) => toast.error(e.message)),
        schedule: (fn, ms) => window.setTimeout(fn, ms),
        cancel: (h) => window.clearTimeout(h as number),
      },
      UNDO_MS,
    )
    notifyWithUndo(tr('Lue : {title}', { title: item.title }), () => r.undo() && setLocalRead(item.id, false))
  }
  return (
    <div className="flex flex-col gap-4">
      <ScreenHeader
        title={tr('Notifications')}
        secondary={n && n.unread > 0 ? [{ label: tr('Tout marquer lu'), disabled: reading, onSelect: () => onRead(undefined) }] : []}
        inline={1}
      />
      <QueryState
        query={query}
        shape="list"
        fallback={tr('Les notifications ne se sont pas chargées.')}
        isEmpty={() => !groups.length}
        empty={<EmptyState size="block" className={`${cardBox} p-4`}>{tr('Rien à traiter : aucune notification.')}</EmptyState>}
      >
        {() =>
        groups.map((g) => {
          const open = isOpen(g, toggled)
          return (
            <section key={g.key} aria-label={g.label} className="flex flex-col gap-1" data-inbox-group>
              <h2 className="m-0">
                <button
                  type="button"
                  aria-expanded={open}
                  onClick={() => setToggled(new Map(toggled).set(g.key, !open))}
                  className="flex min-h-[var(--sl-target-min)] w-full items-center gap-2 bg-transparent p-0 text-left text-ink"
                >
                  <span aria-hidden="true" className={cn('inline-block text-muted transition-transform', open && 'rotate-90')}>
                    ›
                  </span>
                  <span className={cn('min-w-0 flex-1 truncate font-semibold', g.key === NO_PROJECT_KEY && 'text-muted')}><CodeMark code={g.code} />{g.label}</span>
                  <span className={cn('shrink-0 font-data text-[length:var(--sl-text-min)]', g.unread ? 'font-semibold text-accent' : 'text-muted')}>{groupCount(g)}</span>
                </button>
              </h2>
              {open && (
                <ul className={`m-0 list-none overflow-hidden ${cardBox} p-0`}>
                  {g.items.map((item) => (
                    <InboxRow key={item.id} item={item} reading={reading} onRead={onRead} onReply={setReplying} onSwipeRead={swipeRead} />
                  ))}
                </ul>
              )}
            </section>
          )
        })
        }
      </QueryState>
      <details className={cardBox}>
        <summary className="cursor-pointer px-5 py-3 font-semibold">{tr('Réglages des courriels')}</summary>
        <p className="m-0 px-5 text-muted">{tr('Par défaut, tout arrive dans un résumé quotidien ; seules les urgences partent aussitôt.')}</p>
        {settings}
      </details>
      {replying && <ReplyDialog item={replying} onClose={() => setReplying(null)} />}
    </div>
  )
}

/** « Répondre » depuis la liste : la coque de saisie, tout l'écran au téléphone ; la réponse part dans le fil */
function ReplyDialog({ item, onClose }: { item: NotificationItem; onClose: () => void }) {
  const qc = useQueryClient()
  const [text, setText] = useState('')
  return (
    <FormShell
      variant="center"
      onClose={onClose}
      title={tr('Répondre')}
      description={item.title}
      submitLabel={tr('Envoyer la réponse')}
      validate={() => (text.trim() ? [] : [{ field: 'text', text: tr('La réponse est à écrire') }])}
      onSubmit={async () => {
        const n = await api.notifications.reply(item.id, text.trim())
        qc.setQueryData(['notifications'], n)
        if (item.thread_type && item.thread_id) qc.invalidateQueries({ queryKey: ['thread', item.thread_type, item.thread_id] })
        toast.success(tr('Réponse envoyée'))
      }}
    >
      <Field label={tr('Votre réponse')} name="text" required>
        {(id, hint, invalid) => (
          <Textarea id={id} aria-describedby={hint} aria-invalid={invalid} value={text} rows={4} maxLength={5000} placeholder={tr('Écrire une réponse…')} onChange={(e) => setText(e.target.value)} />
        )}
      </Field>
    </FormShell>
  )
}

/** Centre de notifications : ce qui me concerne, et ce que je veux recevoir par courriel. */
export function NotificationsPage() {
  const qc = useQueryClient()
  const me = useMe().data
  const query = useQuery(notificationsQuery)
  const set = (n: Notifications) => qc.setQueryData(['notifications'], n)
  const read = useMutation({ mutationFn: (ids?: string[]) => api.notifications.read(ids), onSuccess: set })
  const prefs = useMutation({
    mutationFn: api.notifications.preferences,
    onSuccess: (n) => {
      set(n)
      toast.success(tr('Préférences enregistrées'))
    },
  })
  const watch = useMutation({
    mutationFn: api.notifications.runWatch,
    onSuccess: (r) => {
      qc.invalidateQueries({ queryKey: ['notifications'] })
      toast.success(
        tr('Veille faite : {late_actions} action(s) en retard, {threatened_milestones} date(s) menacée(s), {digests} résumé(s) envoyé(s), {purged_recordings} audio supprimé(s)', { late_actions: r.late_actions, threatened_milestones: r.threatened_milestones, digests: r.digests, purged_recordings: r.purged_recordings }),
      )
    },
    onError: (e: Error) => toast.error(e.message),
  })
  const n = query.data
  // Rappel du lundi (0.4.3) : proposé à qui travaille sur un projet à temps validés, ou l'a coupé
  const monday = mondayOf(localToday())
  const week = useQuery({ queryKey: ['me', 'time', monday], queryFn: () => api.time.week(monday), enabled: Boolean(me?.is_member) })
  const timesheetPref = n?.notify_timesheet === false || Boolean(week.data?.weeks?.length)
  const mobile = useMobile()
  // Sur ordinateur, « Répondre » ouvre un petit champ sous la notification (une à la fois)
  const [replying, setReplying] = useState<string | null>(null)

  // Cases et veille : dans une carte sur ordinateur, à même le volet « Réglages » au téléphone
  const emailChoices = (
        <div className="flex flex-col gap-2 px-5 py-4">
          <label className="flex items-center gap-2">
            <input type="checkbox" className="shrink-0" checked={Boolean(n?.notify_digest)} onChange={(e) => prefs.mutate({ notify_digest: e.target.checked })} />{tr('Un résumé quotidien de mes notifications')}</label>
          <label className="flex items-center gap-2">
            <input type="checkbox" className="shrink-0" checked={Boolean(n?.notify_urgent)} onChange={(e) => prefs.mutate({ notify_urgent: e.target.checked })} />{tr('Les urgences tout de suite (invitations, actions en retard, dates protégées menacées)')}</label>
          {timesheetPref && (
            <div className="flex flex-col gap-0.5">
              <label className="flex items-center gap-2">
                <input type="checkbox" className="shrink-0" checked={n?.notify_timesheet !== false} onChange={(e) => prefs.mutate({ notify_timesheet: e.target.checked })} />{tr('Le lundi, un résumé de ce qui m’attend')}</label>
              <span className="pl-6 text-[length:var(--sl-text-small)] text-muted">{tr('Temps à envoyer, actions en retard, temps à valider. Couper ce résumé ne coupe pas la remontée : votre responsable reste prévenu d’une semaine non envoyée.')}</span>
            </div>
          )}
          {me?.is_member && <WeatherAlerts />}
          {me?.is_admin && (
            <div className="mt-2 flex flex-wrap items-center gap-2 border-t border-line pt-3">
              <Button size="sm" variant="ghost" disabled={watch.isPending} onClick={() => watch.mutate()}>{tr('Lancer la veille maintenant')}</Button>
              <span className="text-[length:var(--sl-text-small)] text-muted">{tr('D\'ordinaire, la veille passe d\'elle-même chaque matin.')}</span>
            </div>
          )}
        </div>
  )
  const emailPrefs = (
      <Card>
        <CardHeader title={tr('Ce que je reçois par courriel')} />
        {emailChoices}
      </Card>
  )

  // Téléphone et tablette (lot DC, P3.1) : une boîte de réception, la liste d'abord
  if (mobile) return <MobileInbox n={n} query={query} onRead={(ids) => read.mutate(ids)} reading={read.isPending} settings={emailChoices} />

  return (
    <div className="flex flex-col gap-5">
      <ScreenHeader
        title={tr('Notifications')}
        note={tr('Par défaut, tout arrive dans un résumé quotidien ; seules les urgences (invitation, action en retard, date protégée menacée) partent aussitôt.')}
        secondary={n && n.unread > 0 ? [{ label: tr('Tout marquer comme lu'), onSelect: () => read.mutate(undefined) }] : []}
        inline={1}
      />

      {emailPrefs}

      <Card>
        <QueryState
          query={query}
          shape="list"
          fallback={tr('Les notifications ne se sont pas chargées.')}
          isEmpty={(d) => !d.items.length}
          empty={<EmptyState size="block" className="p-5">{tr('Rien de nouveau.')}</EmptyState>}
        >
          {(d) => (
          <ul className="m-0 list-none p-0">
            {d.items.map((item) => (
              <li key={item.id} className={cn('border-b border-line last:border-0', !item.read && 'bg-accent-soft/40')}>
                <a
                  href={item.link ?? '#/notifications'}
                  onClick={() => !item.read && read.mutate([item.id])}
                  className="flex flex-col gap-1 px-5 py-3 text-ink no-underline hover:bg-sunken/60"
                >
                  <span className="flex flex-wrap items-center gap-2">
                    {!item.read && <span role="img" className="h-2 w-2 rounded-full bg-accent" aria-label={tr('Non lue')} />}
                    <Badge tone={item.urgent ? 'rough' : 'neutral'}>{kindLabel[item.kind] ?? item.kind}</Badge>
                    <span className={cn(!item.read && 'font-semibold')}>{item.title}</span>
                  </span>
                  {item.body && <span className="text-[length:var(--sl-text-small)] text-muted">{item.body}</span>}
                  <span className="text-[length:var(--sl-text-min)] text-muted">{dateTime(item.created_at)}</span>
                </a>
                {item.can_reply && (
                  <div className="px-5 pb-3">
                    {replying === item.id ? (
                      <ReplyForm item={item} onDone={() => setReplying(null)} />
                    ) : (
                      <Button size="sm" variant="ghost" onClick={() => setReplying(item.id)}>{tr('Répondre')}</Button>
                    )}
                  </div>
                )}
              </li>
            ))}
          </ul>
          )}
        </QueryState>
      </Card>
    </div>
  )
}
