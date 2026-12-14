import { useMutation, useQuery } from '@tanstack/react-query'
import { useState } from 'react'

import { api, type AuthorizeRequest } from '../../api'
import { Badge } from '../../components/ui/Badge'
import { Button } from '../../components/ui/Button'
import { day } from '../../lib/format'
import { tr } from '../../lib/i18n'
import { hashParam } from '../../lib/router'
import { cardBox } from '../../components/ui/Card'

const small = 'text-[length:var(--sl-text-small)] text-muted'

/** Demande d'autorisation lue dans l'adresse (« #/autoriser?client_id=…&redirect_uri=… »). */
function authorizeRequest(hash = window.location.hash): AuthorizeRequest | null {
  const client_id = hashParam('client_id', hash)
  const redirect_uri = hashParam('redirect_uri', hash)
  const code_challenge = hashParam('code_challenge', hash)
  if (!client_id || !redirect_uri || !code_challenge) return null
  return {
    client_id,
    redirect_uri,
    code_challenge,
    state: hashParam('state', hash),
    scope: hashParam('scope', hash),
    resource: hashParam('resource', hash),
  }
}

/**
 * Autoriser une application (0.3.3, etudes/oauth-assistants.md § 3) : un assistant demande à lire
 * Setlines au nom de la personne. L'écran dit qui demande (nom déclaré, non vérifié pour une
 * application enregistrée seule, et surtout le domaine où l'accès sera envoyé), pour quelle
 * organisation, quoi (lecture, ou lecture et écriture) et combien de temps. « Refuser » est aussi
 * visible qu'« Autoriser » ; rien ne se donne sans un clic.
 */
export function ConsentPage() {
  const request = authorizeRequest()
  const error = hashParam('erreur')
  const query = useQuery({
    queryKey: ['oauth-consent', request],
    queryFn: () => api.apiAccess.consent(request as AuthorizeRequest),
    enabled: request !== null,
    retry: false,
  })
  const [write, setWrite] = useState(false)
  const decide = useMutation({
    mutationFn: (allow: boolean) => api.apiAccess.decide({ ...(request as AuthorizeRequest), allow, write }),
    onSuccess: (r) => window.location.assign(r.redirect),
  })
  const d = query.data
  const failure = error || query.error || decide.error
  return (
    <main className="mx-auto flex min-h-screen max-w-lg flex-col justify-center gap-4 p-6">
      <h1 className="m-0 text-[length:var(--sl-page-title)] font-display-style">{tr('Autoriser une application')}</h1>
      {failure && (
        <p role="alert" className="m-0 rounded-ui-sm border border-line bg-sunken p-3">
          {error || !request
            ? tr('Cette demande d’autorisation n’est pas valable : application ou adresse de retour inconnue. Recommencez depuis l’application.')
            : (decide.error ?? query.error)?.message}
        </p>
      )}
      {!request && !error && <p className="m-0 text-muted">{tr('Aucune demande d’autorisation en cours.')}</p>}
      {d && (
        <>
          <section className={`flex flex-col gap-2 ${cardBox} p-4`}>
            <p className="m-0">
              <span className="font-semibold">{d.app.name}</span>{' '}
              {d.app.kind === 'declared' ? <Badge tone="calm">{tr('déclarée par votre organisation')}</Badge> : <Badge>{tr('nom non vérifié')}</Badge>}
            </p>
            <p className="m-0">
              {tr('L’accès sera envoyé à')} <strong>{d.app.redirect_host}</strong>
            </p>
            <p className={`m-0 ${small}`}>
              {tr('Connue depuis le {date}', { date: day(d.app.first_seen) })}
              {' · '}
              {d.app.users > 1
                ? tr('déjà autorisée par {n} personnes de votre organisation', { n: d.app.users })
                : d.app.users === 1
                  ? tr('déjà autorisée par 1 personne de votre organisation')
                  : tr('jamais autorisée dans votre organisation')}
            </p>
          </section>
          <ul className="m-0 flex list-disc flex-col gap-1 pl-5">
            <li>{tr('Elle agira en votre nom, avec vos droits et rien de plus, dans l’organisation « {name} ».', { name: d.organisation })}</li>
            <li>{d.scope === 'write' && write ? tr('Lecture, et écriture : créer une action, commenter un projet, déposer une demande.') : tr('Lecture seulement.')}</li>
            <li>{tr('Pendant {n} jours au plus ; vous pouvez retirer l’accès à tout moment dans « Mes sessions ».', { n: d.days })}</li>
            {d.other_organisations > 0 && <li>{tr('Pour une autre de vos organisations, changez d’organisation puis recommencez.')}</li>}
          </ul>
          {d.write_allowed && (
            <label className="flex items-center gap-2">
              <input type="checkbox" checked={write} onChange={(e) => setWrite(e.target.checked)} />
              {tr('Permettre aussi l’écriture (version Pro)')}
            </label>
          )}
          {d.refusal ? (
            <p role="alert" className="m-0 rounded-ui-sm border border-line bg-sunken p-3">{d.refusal}</p>
          ) : null}
          <div className="flex flex-wrap gap-3">
            <Button variant="secondary" disabled={decide.isPending} onClick={() => decide.mutate(false)}>{tr('Refuser l’accès')}</Button>
            <Button variant="primary" disabled={decide.isPending || d.refusal !== null} onClick={() => decide.mutate(true)}>{tr('Autoriser l’accès')}</Button>
          </div>
          <p className={`m-0 ${small}`}>{tr('Ce que l’application lit quitte Setlines et suit les conditions de son fournisseur.')}</p>
        </>
      )}
    </main>
  )
}
