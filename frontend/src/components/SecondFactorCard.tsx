import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'

import { api, type SecondFactorStart, type SecondFactorStatus } from '../api'
import { dateTime } from '../lib/format'
import { groupKey } from '../lib/secondFactor'
import { PasskeysCard } from './PasskeysCard'
import { RecoveryCodes } from './RecoveryCodes'
import { Badge } from './ui/Badge'
import { Button } from './ui/Button'
import { Card, CardHeader } from './ui/Card'
import { Field, Input } from './ui/Field'
import { toast } from './ui/toast'
import { tr } from '../lib/i18n'

/** Écran d'administration fermé tant que la session n'a pas passé le second facteur exigé. */
export function SecondFactorGate({ title }: { title: string }) {
  return (
    <div className="mx-auto flex w-full min-w-0 max-w-[820px] flex-col gap-5">
      <header className="flex flex-col gap-1">
        <h1 className="m-0 text-title font-display-style">{title}</h1>
        <p role="alert" className="m-0 text-swell">{tr('Pour administrer l’organisation, ajoutez une passkey ou activez le double facteur ci-dessous (ou reconnectez-vous avec votre passkey ou votre code s’ils sont déjà en place). Vos projets restent accessibles en attendant.')}</p>
      </header>
      <PasskeysCard />
      <SecondFactorCard />
    </div>
  )
}

/**
 * Double facteur exigé de toute l'organisation (0.2.6) : à la connexion suivante, une personne qui
 * ne l'a pas encore le pose avant tout autre écran. Seule la déconnexion reste possible.
 */
export function SecondFactorEnrollGate({ organisation }: { organisation: string }) {
  return (
    <main className="mx-auto flex w-full min-w-0 max-w-[820px] flex-col gap-5 p-4 sm:p-8">
      <header className="flex flex-col gap-1">
        <p className="m-0 text-muted">{organisation}</p>
        <h1 className="m-0 text-title font-display-style">{tr('Double facteur exigé')}</h1>
        <p role="alert" className="m-0 text-swell">{tr('Votre organisation demande un second facteur en plus du lien de connexion. Ajoutez une passkey (empreinte, visage ou code de votre appareil), ou activez une application d’authentification ; l’application s’ouvre ensuite normalement.')}</p>
      </header>
      <PasskeysCard />
      <SecondFactorCard />
      <Button variant="ghost" className="self-start" onClick={() => void api.auth.logout().catch(() => undefined).finally(() => window.location.reload())}>
        {tr('Se déconnecter')}
      </Button>
    </main>
  )
}

/**
 * Double facteur (lot EK) : application d'authentification, codes de secours, désactivation.
 * Obligatoire pour administrer une organisation hors connexion unique ; facultatif sinon.
 */
export function SecondFactorCard() {
  const qc = useQueryClient()
  const query = useQuery({ queryKey: ['second-factor'], queryFn: api.secondFactor.status })
  const [setup, setSetup] = useState<SecondFactorStart | null>(null)
  const [codes, setCodes] = useState<string[] | null>(null)
  const [code, setCode] = useState('')

  const done = (status: SecondFactorStatus, refreshMe = true) => {
    qc.setQueryData(['second-factor'], status)
    // Après l'activation, l'écran d'administration ne s'ouvre qu'une fois les codes de secours
    // notés : rafraîchir le compte tout de suite démonterait cette carte avec les codes
    if (refreshMe) void qc.invalidateQueries({ queryKey: ['me'] })
    void qc.invalidateQueries({ queryKey: ['security'] })
    setCode('')
  }
  const failed = (e: Error) => {
    toast.error(e.message)
    setCode('')
  }
  const start = useMutation({ mutationFn: api.secondFactor.start, onSuccess: setSetup, onError: failed })
  const confirm = useMutation({
    mutationFn: () => api.secondFactor.confirm(code.trim()),
    onSuccess: (r) => {
      setSetup(null)
      setCodes(r.recovery_codes)
      done(r.status, false)
      toast.success(tr('Double facteur activé'))
    },
    onError: failed,
  })
  const renew = useMutation({
    mutationFn: () => api.secondFactor.renewCodes(code.trim()),
    onSuccess: (r) => {
      setCodes(r.recovery_codes)
      done(r.status)
    },
    onError: failed,
  })
  const disable = useMutation({
    mutationFn: () => api.secondFactor.disable(code.trim()),
    onSuccess: (s) => {
      setCodes(null)
      done(s)
      toast.success(tr('Double facteur désactivé'))
    },
    onError: failed,
  })

  const s = query.data
  const busy = start.isPending || confirm.isPending || renew.isPending || disable.isPending
  const ready = code.trim().length >= 6
  const codeField = (label: string, hint: string) => (
    <Field label={label} hint={hint}>
      {(id, h) => <Input id={id} aria-describedby={h} autoComplete="one-time-code" maxLength={20} value={code} onChange={(e) => setCode(e.target.value)} className="max-w-[16rem]" />}
    </Field>
  )

  return (
    <Card>
      <CardHeader
        title={tr('Double facteur')}
        subtitle={tr('Un code à six chiffres, donné par une application d’authentification, s’ajoute au lien de connexion.')}
        actions={s?.required ? <Badge tone={s.satisfied ? 'calm' : 'swell'}>{tr('Exigé par votre organisation')}</Badge> : undefined}
      />
      <div className="flex flex-col gap-4 px-5 pb-5">
        {query.isError && <p className="m-0 text-muted">{(query.error as Error).message}</p>}
        {!s && !query.isError && <p className="m-0 text-muted">{tr('Chargement…')}</p>}
        {s?.exempt && <p className="m-0 text-muted">{tr('La démonstration ne demande pas de second facteur.')}</p>}

        {codes && (
          <RecoveryCodes
            codes={codes}
            hint={tr('Chacun remplace une seule fois le code de l’application, si vous n’avez plus votre téléphone.')}
            onDone={() => {
              setCodes(null)
              void qc.invalidateQueries({ queryKey: ['me'] })
            }}
          />
        )}

        {s && !s.exempt && !s.enabled && !setup && (
          <div className="flex flex-col gap-3">
            <p className="m-0">
              {s.required
                ? tr('Votre rôle d’administrateur le demande : tant qu’il n’est pas activé, les réglages et la gestion des personnes restent fermés. Vos projets restent accessibles.')
                : tr('Facultatif : il protège votre compte même si quelqu’un accède à votre messagerie.')}
            </p>
            <Button variant="primary" className="self-start" disabled={busy} onClick={() => start.mutate()}>{tr('Activer le double facteur')}</Button>
          </div>
        )}

        {s && setup && (
          <form
            className="flex flex-col gap-4"
            onSubmit={(e: FormEvent) => {
              e.preventDefault()
              if (ready) confirm.mutate()
            }}
          >
            <ol className="m-0 flex flex-col gap-3 pl-5">
              <li>{tr('Dans votre application d’authentification, ajoutez un compte en scannant ce code, ou en saisissant la clé.')}</li>
              <li>{tr('Saisissez le code à six chiffres qu’elle affiche.')}</li>
            </ol>
            <div className="flex flex-wrap items-start gap-5">
              <img src={`data:image/svg+xml;charset=utf-8,${encodeURIComponent(setup.qr_svg)}`} alt={tr('QR code à scanner avec l’application d’authentification')} className="h-44 w-44 rounded-ui-sm border border-line" />
              <div className="flex min-w-0 flex-col gap-1">
                <span className="text-muted">{tr('Clé à saisir')}</span>
                <code className="font-data break-all">{groupKey(setup.secret)}</code>
                <a href={setup.uri} className="text-accent">{tr('Ouvrir dans l’application de cet appareil')}</a>
              </div>
            </div>
            {codeField(tr('Code affiché par l’application'), tr('Le code change toutes les 30 secondes.'))}
            <div className="flex flex-wrap gap-2">
              <Button type="submit" variant="primary" disabled={busy || !ready}>{tr('Vérifier et activer')}</Button>
              <Button variant="ghost" disabled={busy} onClick={() => setSetup(null)}>{tr('Annuler')}</Button>
            </div>
          </form>
        )}

        {s && s.enabled && (
          <div className="flex flex-col gap-3">
            <p className="m-0">
              <Badge tone="calm">{tr('Actif')}</Badge> {s.enabled_at && <span className="text-muted">{tr('depuis le {dateTime}', { dateTime: dateTime(s.enabled_at) })}</span>}
              <span className="text-muted">{tr('· {recovery_left} code{v} de secours restant{v2}', { recovery_left: s.recovery_left, v: s.recovery_left > 1 ? 's' : '', v2: s.recovery_left > 1 ? 's' : '' })}</span>
            </p>
            {s.required && !s.satisfied && (
              <p role="alert" className="m-0 text-swell">{tr('Cette session a été ouverte avant l’activation : reconnectez-vous avec votre code pour administrer.')}</p>
            )}
            {codeField(tr('Code de l’application'), tr('Pour renouveler les codes de secours ou désactiver le double facteur (un code de secours vaut aussi pour désactiver).'))}
            <div className="flex flex-wrap gap-2">
              <Button disabled={busy || !ready} onClick={() => renew.mutate()}>{tr('Nouveaux codes de secours')}</Button>
              <Button variant="ghost" disabled={busy || !ready} onClick={() => disable.mutate()}>{tr('Désactiver')}</Button>
            </div>
          </div>
        )}
      </div>
    </Card>
  )
}
