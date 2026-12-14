import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'

import { api, type CalendarFeed, type CalendarFeedScope } from '../api'
import { HOW_TO } from '../lib/agenda'
import { dateTime } from '../lib/format'
import { Button } from './ui/Button'
import { Dialog, DialogContent } from './ui/Dialog'
import { Segmented } from './ui/Tabs'
import { askConfirm } from './ui/confirm'
import { toast } from './ui/toast'
import { tr } from '../lib/i18n'

const CONTENT: readonly (readonly [CalendarFeedScope, string])[] = [
  ['mine', tr('Mes échéances seulement')],
  ['projects', tr('Tous mes projets')],
]

/**
 * « Synchroniser mon agenda » (lot DL) : un lien personnel secret, en lecture seule, que
 * l'agenda de la personne relit seul. Le lien n'est montré qu'une fois ; on le régénère (l'ancien
 * cesse de fonctionner) ou on le révoque. Le contenu suit les droits au moment de chaque lecture.
 */
export function CalendarSync({ open, onOpenChange }: { open: boolean; onOpenChange: (open: boolean) => void }) {
  const qc = useQueryClient()
  const feed = useQuery({ queryKey: ['calendar-feed'], queryFn: api.agenda.feed, enabled: open })
  const [shown, setShown] = useState<string | null>(null)
  const [choice, setChoice] = useState<CalendarFeedScope>('mine')
  const done = (f: CalendarFeed) => qc.setQueryData(['calendar-feed'], f)
  const create = useMutation({
    mutationFn: api.agenda.createFeed,
    onSuccess: (f) => {
      done(f)
      setShown(f.url)
    },
    onError: (e: Error) => toast.error(e.message),
  })
  const change = useMutation({
    mutationFn: api.agenda.changeFeed,
    onSuccess: (f) => {
      done(f)
      toast.success(tr('Contenu de l’abonnement changé'))
    },
    onError: (e: Error) => toast.error(e.message),
  })
  const revoke = useMutation({
    mutationFn: api.agenda.revokeFeed,
    onSuccess: (f) => {
      done(f)
      setShown(null)
      toast.success(tr('Lien révoqué : votre agenda ne le relira plus'))
    },
    onError: (e: Error) => toast.error(e.message),
  })
  const f = feed.data
  const scope = f?.scope ?? choice
  const close = (o: boolean) => {
    if (!o) setShown(null)
    onOpenChange(o)
  }
  const regenerate = async () => {
    if (await askConfirm(tr('Régénérer le lien ?'), tr('L’ancien lien cessera aussitôt de fonctionner : il faudra coller le nouveau dans votre agenda.'), tr('Régénérer')))
      create.mutate(scope)
  }

  return (
    <Dialog open={open} onOpenChange={close}>
      <DialogContent
        title={tr('Synchroniser mon agenda')}
        description={tr('Un lien personnel, en lecture seule : Outlook, Google Agenda ou Apple Calendrier le relisent seuls. Il ne contient que ce que vous pouvez lire, ni montant ni risque.')}
      >
        {!f ? (
          <p className="m-0 text-muted">{feed.isError ? (feed.error as Error).message : tr('Chargement…')}</p>
        ) : !f.allowed ? (
          <p className="m-0 rounded-ui-sm bg-sunken px-3 py-2 text-muted">{tr('Votre organisation n’autorise pas l’abonnement aux agendas. L’administration peut le permettre dans Réglages › Fonctions.')}</p>
        ) : (
          <div className="flex flex-col gap-4">
            <div className="flex flex-col gap-1.5">
              <span className="font-medium">{tr('Contenu')}</span>
              <Segmented
                label={tr('Contenu de l’abonnement')}
                value={scope}
                options={CONTENT}
                onChange={(s) => (f.active ? change.mutate(s) : setChoice(s))}
              />
              <span className="text-[length:var(--sl-text-small)] text-muted">
                {scope === 'mine' ? tr('Vos tâches, actions et jalons, et les séances où vous êtes convié.') : tr('En plus : les jalons, séances et sprints des projets où vous avez un rôle.')}
              </span>
            </div>

            {shown ? (
              <div className="flex flex-col gap-2 rounded-ui-sm border border-accent bg-accent-soft p-3">
                <span className="font-semibold">{tr('Votre lien d’abonnement')}</span>
                <span className="text-[length:var(--sl-text-small)] text-muted">{tr('Copiez-le maintenant : il ne sera plus affiché. Gardez-le pour vous, comme un mot de passe.')}</span>
                <input readOnly value={shown} aria-label={tr('Lien d’abonnement')} onFocus={(e) => e.currentTarget.select()} className="h-control w-full min-w-0 rounded-ui-sm border border-line bg-surface px-3 font-data text-[length:var(--sl-text-min)]" />
                <div className="flex flex-wrap gap-2">
                  <Button
                    size="sm"
                    variant="primary"
                    onClick={() =>
                      navigator.clipboard?.writeText(shown).then(
                        () => toast.success(tr('Lien copié')),
                        () => toast.error(tr('Copie impossible : sélectionnez le lien')),
                      )
                    }
                  >{tr('Copier le lien')}</Button>
                  <a className="inline-flex items-center px-2 text-accent" href={shown.replace(/^https?:/, 'webcal:')}>{tr('Ouvrir dans l’agenda de cet appareil')}</a>
                </div>
              </div>
            ) : f.active ? (
              <p className="m-0 text-muted">{tr('Lien actif depuis le {dateTime}{v}.', { dateTime: dateTime(f.created_at!), v: f.last_read_at ? tr(', relu par votre agenda le {dateTime}', { dateTime: dateTime(f.last_read_at) }) : tr(', pas encore relu par un agenda') })}</p>
            ) : null}

            <div className="flex flex-wrap gap-2">
              {!f.active ? (
                <Button variant="primary" disabled={create.isPending} onClick={() => create.mutate(scope)}>{tr('Créer mon lien')}</Button>
              ) : (
                <>
                  <Button variant="secondary" disabled={create.isPending} onClick={() => void regenerate()}>{tr('Régénérer le lien')}</Button>
                  <Button variant="danger" disabled={revoke.isPending} onClick={async () => (await askConfirm(tr('Révoquer le lien d’abonnement ?'), tr('Votre agenda cessera aussitôt de recevoir les échéances ; il faudra créer un nouveau lien.'), tr('Révoquer'))) && revoke.mutate()}>{tr('Révoquer')}</Button>
                </>
              )}
            </div>

            <details className="rounded-ui-sm border border-line px-3 py-2">
              <summary className="cursor-pointer font-medium">{tr('Mode d’emploi')}</summary>
              <dl className="m-0 mt-2 flex flex-col gap-2">
                {HOW_TO.map((h) => (
                  <div key={h.app}>
                    <dt className="font-semibold">{h.app}</dt>
                    <dd className="m-0 text-muted">{h.steps}</dd>
                  </div>
                ))}
              </dl>
              <p className="m-0 mt-2 text-[length:var(--sl-text-small)] text-muted">{tr('Votre agenda relit le lien de lui-même, souvent toutes les quelques heures : un changement n’y apparaît pas à la minute. Les modifications se font dans Setlines.')}</p>
            </details>
          </div>
        )}
      </DialogContent>
    </Dialog>
  )
}
