import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useRef, useState, type FormEvent } from 'react'

import { api, type PasskeyItem, type PasskeysView } from '../api'
import { notifyError } from '../lib/apiError'
import { dateTime } from '../lib/format'
import { tr } from '../lib/i18n'
import { device } from '../lib/security'
import { cancelled, create, reason, supported } from '../lib/webauthn'
import { LoadFailure } from './AccessDenied'
import { RecoveryCodes } from './RecoveryCodes'
import { Button } from './ui/Button'
import { Card, CardHeader } from './ui/Card'
import { EmptyState } from './ui/EmptyState'
import { Field, Input } from './ui/Field'
import { askConfirm } from './ui/confirm'
import { Loading } from './ui/Skeleton'
import { toast } from './ui/toast'

/** Nom proposé d'après le navigateur (« Chrome sur Windows »), modifiable ; repli « Cet appareil » */
function suggestedName(): string {
  const name = typeof navigator === 'undefined' ? '' : device(navigator.userAgent)
  return (name && name !== '—' ? name : tr('Cet appareil')).slice(0, 80)
}

/**
 * Passkeys de la personne (0.7.0) : se connecter d'un geste (empreinte, visage ou code de
 * l'appareil), sans lien ni code ; une passkey vaut double facteur. Ajouter ou retirer demande une
 * session qui a passé le second facteur quand la personne en a déjà un.
 */
export function PasskeysCard() {
  const qc = useQueryClient()
  const query = useQuery({ queryKey: ['passkeys'], queryFn: api.passkeys.list })
  const [name, setName] = useState('')
  const [adding, setAdding] = useState(false)
  const [codes, setCodes] = useState<string[] | null>(null)
  const [problem, setProblem] = useState('')
  // Annulation par la personne : message neutre, pas une erreur (panel d'avant codage)
  const [info, setInfo] = useState('')
  const addButton = useRef<HTMLButtonElement>(null)
  const canWebAuthn = supported()

  const refreshed = (view: PasskeysView) => {
    qc.setQueryData(['passkeys'], view)
    void qc.invalidateQueries({ queryKey: ['second-factor'] })
    void qc.invalidateQueries({ queryKey: ['security'] })
  }
  const add = useMutation({
    mutationFn: async () => {
      const options = await api.passkeys.options()
      const credential = await create(options.publicKey)
      return api.passkeys.register({ challenge_id: options.challenge_id, name: name.trim(), credential })
    },
    onSuccess: (r) => {
      setAdding(false)
      setProblem('')
      setInfo('')
      refreshed(r.passkeys)
      toast.success(tr('Passkey ajoutée'))
      // Codes à noter d'abord : le compte (et l'écran qui exigeait un second facteur) se
      // rafraîchit à « C'est noté »
      if (r.recovery_codes.length) setCodes(r.recovery_codes)
      else {
        void qc.invalidateQueries({ queryKey: ['me'] })
        // Le formulaire disparaît : le focus revient au bouton d'ajout
        setTimeout(() => addButton.current?.focus(), 0)
      }
    },
    onError: (e: unknown) => {
      setInfo(cancelled(e) ? tr('Ajout annulé. Vous pouvez réessayer.') : '')
      setProblem(cancelled(e) ? '' : tr(reason(e)))
    },
  })
  const remove = useMutation({
    mutationFn: (p: PasskeyItem) => api.passkeys.remove(p.id),
    onSuccess: (r) => {
      refreshed(r.passkeys)
      void qc.invalidateQueries({ queryKey: ['me'] })
      toast.success(tr('Passkey retirée'))
      addButton.current?.focus()
    },
    onError: (e: Error) => notifyError(e),
  })
  const askRemove = async (p: PasskeyItem, last: boolean) => {
    const ok = await askConfirm(
      tr('Retirer la passkey « {name} » ?', { name: p.name }),
      last
        ? tr('Cet appareil ne pourra plus vous connecter, et vos codes de secours ne vaudront plus. Vous pourrez toujours utiliser le lien de connexion.')
        : tr('Cet appareil ne pourra plus vous connecter, et ses sessions ouvertes par passkey seront fermées. Vous pourrez toujours utiliser le lien de connexion.'),
      tr('Retirer'),
    )
    if (ok) remove.mutate(p)
  }

  const v = query.data
  const full = v ? v.items.length >= v.maximum : false
  // Jamais grisé sans motif (cahier 0.7, § 3.3) : la raison se lit sous le bouton
  const stale = tr('Reconnectez-vous d’abord avec votre passkey ou votre code.')
  const fullReason = tr('{n} passkeys au plus : retirez-en une avant d’en ajouter.', { n: v?.maximum ?? 10 })
  return (
    <Card>
      <CardHeader
        title={tr('Passkeys')}
        subtitle={tr('Une passkey (ou clé d’accès) vous connecte avec l’empreinte, le visage ou le code de déverrouillage de votre téléphone ou de votre ordinateur : pas de lien à attendre, pas de code à recopier. Elle vaut double facteur.')}
      />
      <div className="flex flex-col gap-4 px-5 pb-5">
        {query.isError && <LoadFailure error={query.error} fallback={tr('Les passkeys n’ont pas pu être lues.')} onRetry={() => void query.refetch()} />}
        {!v && !query.isError && <Loading text={tr('Chargement…')} lines={2} />}

        {codes && (
          <RecoveryCodes
            codes={codes}
            hint={tr('Si vous perdez l’appareil qui porte votre passkey, chacun de ces codes vous reconnecte une seule fois, après le lien de connexion.')}
            onDone={() => {
              setCodes(null)
              void qc.invalidateQueries({ queryKey: ['me'] })
            }}
          />
        )}

        {v && v.items.length === 0 && v.available && (
          <EmptyState>{tr('Aucune passkey. Ajoutez celle de cet appareil pour vous connecter en un geste.')}</EmptyState>
        )}
        {v && !v.available && <p className="m-0 text-muted">{tr('Les passkeys ne s’appliquent pas à la démonstration.')}</p>}

        {v && v.available && !v.fresh && (
          <div role="alert" className="flex flex-col gap-2">
            <p className="m-0 text-swell">{tr('Pour modifier vos passkeys, reconnectez-vous avec votre passkey ou votre code : cette session n’a pas passé le second facteur.')}</p>
            <Button size="sm" variant="secondary" className="self-start" onClick={() => void api.auth.logout().then(() => window.location.reload(), notifyError)}>
              {tr('Se reconnecter')}
            </Button>
          </div>
        )}

        {v && v.items.length > 0 && (
          <ul className="m-0 flex list-none flex-col p-0">
            {v.items.map((p) => (
              <li key={p.id} className="flex flex-wrap items-center gap-x-4 gap-y-1 border-t border-line py-2.5">
                <div className="flex min-w-0 flex-1 flex-col">
                  <span className="font-medium break-words">{p.name}</span>
                  <span className="text-[length:var(--sl-text-small)] text-muted">
                    {tr('Ajoutée le {dateTime}', { dateTime: dateTime(p.created_at) })}
                    {' · '}
                    {p.last_used_at ? tr('utilisée le {dateTime}', { dateTime: dateTime(p.last_used_at) }) : tr('jamais utilisée')}
                  </span>
                </div>
                <Button size="sm" variant="secondary" busy={remove.isPending && remove.variables?.id === p.id} blocked={!v.fresh ? stale : remove.isPending || add.isPending ? tr('Une autre opération sur les passkeys est en cours.') : undefined} aria-label={tr('Retirer la passkey {name}', { name: p.name })} onClick={() => void askRemove(p, v.items.length === 1)}>
                  {tr('Retirer')}
                </Button>
              </li>
            ))}
          </ul>
        )}

        {v && v.available && v.fresh && !canWebAuthn && (
          <p className="m-0 text-muted">{tr('Ce navigateur ne gère pas les passkeys. Utilisez un navigateur récent, ou le lien de connexion.')}</p>
        )}

        {v && v.available && v.fresh && canWebAuthn && !adding && (
          <Button
            ref={addButton}
            variant={v.items.length ? 'secondary' : 'primary'}
            className="self-start"
            blocked={full ? fullReason : undefined}
            onClick={() => {
              setName(suggestedName())
              setProblem('')
              setInfo('')
              setAdding(true)
            }}
          >{tr('Ajouter une passkey')}</Button>
        )}

        {v && adding && (
          <form
            className="flex flex-col gap-3"
            onSubmit={(e: FormEvent) => {
              e.preventDefault()
              if (name.trim()) add.mutate()
            }}
          >
            <Field label={tr('Nom de l’appareil')} hint={tr('Pour la reconnaître dans la liste, par exemple « Téléphone de Marie ».')}>
              {(id, h) => <Input id={id} aria-describedby={h} autoFocus maxLength={80} value={name} onChange={(e) => setName(e.target.value)} className="max-w-[24rem]" />}
            </Field>
            {add.isPending && <p role="status" className="m-0 text-muted">{tr('Validation avec votre appareil en cours…')}</p>}
            {info && <p role="status" className="m-0 text-muted">{info}</p>}
            {problem && <p role="alert" className="m-0 text-swell">{problem}</p>}
            <div className="flex flex-wrap gap-2">
              <Button type="submit" variant="primary" busy={add.isPending} blocked={name.trim() ? undefined : tr('Donnez un nom à l’appareil.')}>{tr('Créer la passkey')}</Button>
              <Button variant="ghost" blocked={add.isPending ? tr('Création de la passkey en cours.') : undefined} onClick={() => setAdding(false)}>{tr('Annuler')}</Button>
            </div>
          </form>
        )}
      </div>
    </Card>
  )
}
