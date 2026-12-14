import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'

import { api, type HostingGrant, type HostingScope, type HostingView } from '../../api'
import { dateTime } from '../../lib/format'
import { tr } from '../../lib/i18n'
import { Badge } from '../../components/ui/Badge'
import { Button } from '../../components/ui/Button'
import { Card, CardHeader } from '../../components/ui/Card'
import { askConfirm } from '../../components/ui/confirm'
import { toast } from '../../components/ui/toast'

export const hostingQuery = { queryKey: ['hosting'], queryFn: api.hosting.view, retry: false }

const SCOPE_TITLE: Record<HostingScope, string> = {
  observer: tr('Observer'),
  alerter: tr('Alerter'),
  assister: tr('Assister'),
  operer: tr('Opérer'),
}
const SCOPE_TEXT: Record<HostingScope, string> = {
  observer: tr('Version, santé, nombre d’organisations, antivirus'),
  alerter: tr('Recevoir les alertes de l’instance (sauvegarde, antivirus)'),
  assister: tr('Agrégats d’activité, bandeau de maintenance'),
  operer: tr('Sauvegarde, mise à jour, redémarrage, restauration'),
}
const STATE: Record<HostingGrant['state'], { label: string; tone: 'neutral' | 'accent' | 'calm' | 'swell' | 'rough' }> = {
  none: { label: tr('Non accordée'), tone: 'neutral' },
  requested: { label: tr('Demandée'), tone: 'swell' },
  granted: { label: tr('Accordée'), tone: 'calm' },
  refused: { label: tr('Refusée'), tone: 'neutral' },
  revoked: { label: tr('Retirée'), tone: 'neutral' },
  config: { label: tr('Accordée par la configuration'), tone: 'accent' },
}
const KIND: Record<string, string> = {
  request: tr('Demande'),
  grant: tr('Accord'),
  refuse: tr('Refus'),
  revoke: tr('Retrait'),
  token: tr('Jeton'),
  token_revoked: tr('Jeton retiré'),
  action: tr('Action'),
  notice: tr('Bandeau'),
  denied: tr('Appel refusé'),
}

/**
 * Réglages, onglet Hébergement (rc.22, lot CD) : ce que l'hébergeur peut voir et faire de cette
 * installation, portée par portée. Rien n'est accordé par défaut ; chaque demande, accord,
 * retrait et action entre au journal ci-dessous. Couper l'agent de la machine suffit aussi.
 */
export function HostingPanel() {
  const qc = useQueryClient()
  const query = useQuery(hostingQuery)
  const [token, setToken] = useState<string | null>(null)
  const set = (v: HostingView) => qc.setQueryData(['hosting'], v)
  const onError = (e: Error) => toast.error(e.message)
  const create = useMutation({
    mutationFn: api.hosting.createToken,
    onSuccess: (r) => {
      set(r.hosting)
      setToken(r.token)
    },
    onError,
  })
  const revoke = useMutation({
    mutationFn: api.hosting.revokeToken,
    onSuccess: (v) => {
      set(v)
      setToken(null)
      toast.success(tr('Jeton retiré : la connexion de gestion est coupée'))
    },
    onError,
  })
  const decide = useMutation({
    mutationFn: ({ scope, decision }: { scope: HostingScope; decision: 'grant' | 'refuse' | 'revoke' }) => api.hosting.decide(scope, decision),
    onSuccess: set,
    onError,
  })
  const v = query.data
  if (query.isError) return <p className="m-0 text-muted">{(query.error as Error).message}</p>
  if (!v) return <p className="m-0 text-muted">{tr('Chargement…')}</p>
  const pending = v.scopes.filter((g) => g.state === 'requested').length

  async function newToken() {
    if (v?.token.active && !(await askConfirm(tr('Remplacer le jeton ?'), tr('L’ancien jeton cesse aussitôt de valoir : l’agent de la machine devra recevoir le nouveau.'), tr('Remplacer')))) return
    create.mutate()
  }

  return (
    <div className="flex flex-col gap-4">
      <Card>
        <CardHeader
          title={tr('Connexion de gestion')}
          subtitle={tr('Ce que votre hébergeur peut voir et faire de cette installation, par l’agent de la machine. Jamais un projet, un message ni un fichier : des versions, des nombres et des actions nommées. Rien sans votre accord ; révocable à tout moment.')}
        />
        <div className="flex flex-col gap-3 px-5 pb-5">
          <div className="flex flex-wrap items-center gap-3">
            <Badge tone={v.token.active ? 'calm' : 'neutral'}>{v.token.active ? tr('Jeton actif') : tr('Aucun jeton')}</Badge>
            {v.token.from_config && (
              <span className="text-[length:var(--sl-text-small)] text-muted">
                {tr('Jeton posé dans la configuration du serveur : le retirer ici le désactive.')}
              </span>
            )}
            {v.token.active && v.token.created_at && (
              <span className="text-[length:var(--sl-text-small)] text-muted">
                {tr('Créé le {date}', { date: dateTime(v.token.created_at) })}
                {v.token.created_by && ` · ${v.token.created_by}`}
                {' · '}
                {v.token.last_used_at ? tr('dernier appel le {date}', { date: dateTime(v.token.last_used_at) }) : tr('jamais utilisé')}
              </span>
            )}
            <span className="flex-1" />
            <Button size="sm" variant={v.token.active ? 'secondary' : 'primary'} disabled={create.isPending} onClick={newToken}>
              {v.token.active ? tr('Remplacer le jeton') : tr('Créer le jeton')}
            </Button>
            {v.token.active && (
              <Button size="sm" variant="secondary" disabled={revoke.isPending} onClick={async () => (await askConfirm(tr('Retirer le jeton ?'), tr('L’agent de la machine ne pourra plus relever cette instance tant qu’un nouveau jeton ne lui est pas remis.'), tr('Retirer'))) && revoke.mutate()}>{tr('Retirer le jeton')}</Button>
            )}
          </div>
          {token && (
            <div role="status" className="flex flex-col gap-2 rounded-ui border border-accent/40 bg-accent-soft px-4 py-3">
              <strong>{tr('Jeton à donner à l’agent de la machine : il ne sera plus montré.')}</strong>
              <code className="break-all rounded-ui bg-surface px-3 py-2 text-[length:var(--sl-text-small)]">{token}</code>
              <div className="flex gap-2">
                <Button size="sm" variant="secondary" onClick={() => navigator.clipboard?.writeText(token).then(() => toast.success(tr('Jeton copié')))}>{tr('Copier')}</Button>
                <Button size="sm" variant="ghost" onClick={() => setToken(null)}>{tr('Masquer')}</Button>
              </div>
            </div>
          )}
        </div>
      </Card>

      <Card>
        <CardHeader
          title={tr('Portées')}
          subtitle={pending ? tr('{n} demande(s) de votre hébergeur en attente de votre décision.', { n: pending }) : tr('Accordez seulement ce dont vous avez besoin : chaque portée se retire d’un clic.')}
        />
        <ul className="m-0 list-none p-0">
          {v.scopes.map((g) => {
            const state = STATE[g.state]
            const busy = decide.isPending
            return (
              <li key={g.scope} className="flex flex-wrap items-center gap-x-4 gap-y-2 border-t border-line px-5 py-3">
                <div className="flex min-w-0 flex-1 flex-col gap-0.5">
                  <span className="flex flex-wrap items-center gap-2 font-medium">
                    {SCOPE_TITLE[g.scope]}
                    <Badge tone={state.tone}>{state.label}</Badge>
                  </span>
                  <span className="text-[length:var(--sl-text-small)] text-muted">{SCOPE_TEXT[g.scope]}</span>
                  {g.state === 'requested' && g.note && (
                    <span className="text-[length:var(--sl-text-small)]">{tr('Motif : {note}', { note: g.note })}</span>
                  )}
                  {g.decided_at && g.state !== 'requested' && g.state !== 'config' && (
                    <span className="text-[length:var(--sl-text-min)] text-muted">{tr('Le {date}', { date: dateTime(g.decided_at) })}{g.decided_by && ` · ${g.decided_by}`}</span>
                  )}
                </div>
                <div className="flex gap-2">
                  {g.state === 'requested' && (
                    <Button size="sm" variant="secondary" disabled={busy} onClick={() => decide.mutate({ scope: g.scope, decision: 'refuse' })}>{tr('Refuser')}</Button>
                  )}
                  {['none', 'requested', 'refused', 'revoked'].includes(g.state) && (
                    <Button size="sm" variant={g.state === 'requested' ? 'primary' : 'secondary'} disabled={busy} onClick={() => decide.mutate({ scope: g.scope, decision: 'grant' })}>{tr('Accorder')}</Button>
                  )}
                  {g.state === 'granted' && (
                    <Button size="sm" variant="secondary" disabled={busy} onClick={() => decide.mutate({ scope: g.scope, decision: 'revoke' })}>{tr('Retirer')}</Button>
                  )}
                </div>
              </li>
            )
          })}
        </ul>
      </Card>

      <Card>
        <CardHeader title={tr('Journal de la connexion')} subtitle={tr('Les 100 derniers événements : demandes, décisions, jetons, actions de l’hébergeur et appels refusés.')} />
        {v.journal.length === 0 ? (
          <p className="m-0 px-5 pb-5 text-muted">{tr('Rien pour l’instant.')}</p>
        ) : (
          <ul className="m-0 list-none p-0">
            {v.journal.map((e, i) => (
              <li key={`${e.at}-${i}`} className="flex flex-wrap items-baseline gap-x-3 gap-y-0.5 border-t border-line px-5 py-2">
                <span className="w-36 shrink-0 text-[length:var(--sl-text-min)] text-muted">{dateTime(e.at)}</span>
                <Badge tone={e.kind === 'denied' ? 'swell' : 'neutral'}>{KIND[e.kind] ?? e.kind}</Badge>
                <span className="min-w-0 flex-1">
                  {e.detail}
                  {e.scope && <span className="text-muted"> · {SCOPE_TITLE[e.scope as HostingScope] ?? e.scope}</span>}
                  {e.by && <span className="text-muted"> · {e.by}</span>}
                </span>
              </li>
            ))}
          </ul>
        )}
      </Card>
    </div>
  )
}
