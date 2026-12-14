import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useState } from 'react'

import { api } from '../../api'
import { notifyError } from '../../lib/apiError'
import { tr } from '../../lib/i18n'
import { hashParam } from '../../lib/router'
import { Badge } from '../../components/ui/Badge'
import { Button, linkButton } from '../../components/ui/Button'
import { askConfirm } from '../../components/ui/confirm'
import { Card, CardHeader } from '../../components/ui/Card'
import { Field, Input } from '../../components/ui/Field'
import { toast } from '../../components/ui/toast'

/**
 * Mon compte chez le stockage de l'entreprise (1.0.2) : Setlines lit et écrit les dossiers des
 * projets avec mon identité, jamais celle d'un autre ; je peux le délier à tout moment.
 * Serveur WebDAV sans OAuth (1.0.7) : j'y entre mon identifiant et un mot de passe
 * d'application, vérifiés par le serveur puis gardés chiffrés, jamais réaffichés.
 */
export function MyStorageCard() {
  const qc = useQueryClient()
  const query = useQuery({ queryKey: ['my-storage'], queryFn: api.storage.mine })
  const disconnect = useMutation({
    mutationFn: api.storage.disconnect,
    onSuccess: (s) => {
      qc.setQueryData(['my-storage'], s)
      qc.invalidateQueries({ queryKey: ['storage'] })
    },
    onError: (e: Error) => notifyError(e),
  })
  const [login, setLogin] = useState({ account: '', password: '' })
  const connect = useMutation({
    mutationFn: () => api.storage.connectPassword(login.account.trim(), login.password),
    onSuccess: (s) => {
      setLogin({ account: '', password: '' })
      qc.setQueryData(['my-storage'], s)
      qc.invalidateQueries({ queryKey: ['storage'] })
      toast.success(tr('Réglage enregistré'))
    },
    onError: (e: Error) => notifyError(e),
  })
  useEffect(() => {
    const outcome = hashParam('stockage')
    // Relié : la pastille le dit
    // Venue d'un projet vers un serveur WebDAV : le formulaire est ici
    if (outcome === 'motdepasse') toast.info(tr('Entrez votre identifiant et un mot de passe d’application pour relier votre compte.'))
    else if (outcome && !['relie', 'annule'].includes(outcome)) toast.error(tr('La connexion au stockage n’a pas abouti. Réessayez.'))
  }, [])
  const s = query.data
  if (query.isError) return <p className="m-0 text-[length:var(--sl-text-small)] text-muted">{(query.error as Error).message}</p>
  if (!s?.kind) return null
  const label = s.label ?? tr('Stockage')
  return (
    <Card>
      <CardHeader
        title={tr('Stockage des fichiers : {label}', { label })}
        subtitle={tr('Les dossiers des projets s’ouvrent avec votre compte : vous n’y voyez que ce que {label} vous permet de voir.', { label })}
        actions={<Badge tone={s.connected ? 'calm' : 'neutral'}>{s.connected ? tr('Relié') : tr('Non relié')}</Badge>}
      />
      <div className="flex flex-wrap items-center gap-2 px-5 py-4">
        {s.connected ? (
          <>
            <span className="text-muted">{tr('Compte {name}', { name: s.account_name ?? '' })}</span>
            <Button
              size="sm"
              variant="ghost"
              busy={disconnect.isPending}
              aria-label={tr('Délier mon compte')}
              onClick={async () => (await askConfirm(tr('Délier votre compte {label} ?', { label }), tr('Les fichiers restent dans {label}. Les dossiers des projets ne s’affichent plus tant que vous ne le reliez pas.', { label }), tr('Délier'))) && disconnect.mutate()}
            >
              {tr('Délier')}
            </Button>
          </>
        ) : s.password ? (
          <form
            className="flex w-full flex-wrap items-end gap-2"
            onSubmit={(e) => {
              e.preventDefault()
              if (login.account.trim() && login.password) connect.mutate()
            }}
          >
            <div className="grid min-w-0 flex-1 gap-3 sm:grid-cols-2">
              <Field label={tr('Identifiant')}>
                {(id, d) => <Input id={id} aria-describedby={d} autoComplete="username" value={login.account} onChange={(e) => setLogin({ ...login, account: e.target.value })} />}
              </Field>
              <Field label={tr('Mot de passe d’application')} hint={tr('Créez-en un dans votre espace {label} plutôt que d’utiliser votre mot de passe habituel.', { label })}>
                {(id, d) => <Input id={id} aria-describedby={d} type="password" autoComplete="new-password" value={login.password} onChange={(e) => setLogin({ ...login, password: e.target.value })} />}
              </Field>
            </div>
            <Button type="submit" size="sm" variant="primary" busy={connect.isPending} disabled={!login.account.trim() || !login.password} title={tr('Identifiant et mot de passe sont nécessaires')}>{tr('Relier mon compte {label}', { label })}</Button>
          </form>
        ) : (
          <a href={api.storage.connectUrl()} className={linkButton('primary', 'sm')}>{tr('Relier mon compte {label}', { label })}</a>
        )}
      </div>
    </Card>
  )
}
