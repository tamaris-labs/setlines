import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'

import { api, type ApiScope, type MyApiOut } from '../../api'
import { dateTime, day, localToday } from '../../lib/format'
import { tr } from '../../lib/i18n'
import { UsageList } from './ApiAccessPanel'
import { Badge } from '../../components/ui/Badge'
import { Button } from '../../components/ui/Button'
import { Card, CardHeader } from '../../components/ui/Card'
import { Input, Select } from '../../components/ui/Field'
import { askConfirm } from '../../components/ui/confirm'
import { toast } from '../../components/ui/toast'
import { NewTabHint } from '../../components/ui/NewTabHint'

const key = ['my-api']
const small = 'text-[length:var(--sl-text-small)] text-muted'

/**
 * Mes jetons d'accès (0.3.2) : une application ou un assistant extérieur lit Setlines en mon nom,
 * avec mes droits. Ouverts quand l'organisation a activé l'API et que l'administration m'a
 * autorisé ; la charte d'abord, puis des jetons montrés une seule fois, révocables.
 */
export function MyApiCard() {
  const qc = useQueryClient()
  const query = useQuery({ queryKey: key, queryFn: api.apiAccess.mine, retry: false })
  const [form, setForm] = useState({ name: '', scope: 'read' as ApiScope, days: 30 })
  const [shown, setShown] = useState<string | null>(null)
  const done = (d: MyApiOut) => qc.setQueryData(key, d)
  const onError = (e: Error) => toast.error(e.message)
  const accept = useMutation({ mutationFn: api.apiAccess.acceptCharter, onSuccess: done, onError })
  const revoke = useMutation({ mutationFn: api.apiAccess.revokeMine, onSuccess: done, onError })
  const revokeGrant = useMutation({ mutationFn: api.apiAccess.revokeMyGrant, onSuccess: done, onError })
  const create = useMutation({
    mutationFn: () => api.apiAccess.create({ name: form.name.trim(), scope: form.scope, days: form.days }),
    onSuccess: (r) => {
      setShown(r.token)
      setForm({ ...form, name: '' })
      void qc.invalidateQueries({ queryKey: key })
    },
    onError,
  })
  const d = query.data
  // Rien à montrer à qui n'a ni API ouverte ni jeton (invités, prestataires, API coupée)
  if (!d?.tokens || (!d.enabled && d.tokens.length === 0)) return null
  const allowed = d.allowed_until !== null && d.allowed_until >= localToday()
  const charterNeeded = d.enabled && allowed && !d.charter_at
  const submit = (e: FormEvent) => {
    e.preventDefault()
    if (form.name.trim().length >= 2) create.mutate()
  }
  const tokens = d.tokens.filter((t) => t.active)
  const grants = (d.grants ?? []).filter((g) => g.active)
  return (
    <Card>
      <CardHeader
        title={tr('Accès par API et assistants extérieurs')}
        subtitle={tr('Un jeton permet à une application ou à un assistant extérieur de lire Setlines en votre nom, avec vos droits et rien de plus. Chaque usage est inscrit au journal.')}
      />
      {d.blocked && !charterNeeded && (
        <p className="m-0 border-b border-line px-5 py-3 text-muted">
          {d.blocked}
          {d.enabled && !allowed && ` ${tr('— demandez-la à l’administration.')}`}
        </p>
      )}
      {charterNeeded && (
        <div className="flex flex-col gap-3 border-b border-line px-5 py-4">
          <p className="m-0 font-semibold">{tr('Charte d’usage')}</p>
          <p className="m-0 whitespace-pre-line">{d.charter}</p>
          <div>
            <Button variant="primary" disabled={accept.isPending} onClick={() => accept.mutate()}>{tr('J’accepte la charte')}</Button>
          </div>
        </div>
      )}
      {shown && (
        <div className="flex flex-col gap-2 border-b border-line bg-accent-soft px-5 py-4">
          <p className="m-0 font-semibold">{tr('Votre jeton, montré cette fois seulement : copiez-le maintenant.')}</p>
          <code className="break-all">{shown}</code>
          <div className="flex gap-2">
            <Button size="sm" variant="secondary" onClick={() => void navigator.clipboard?.writeText(shown).then(() => toast.success(tr('Jeton copié')))}>{tr('Copier')}</Button>
            <Button size="sm" variant="ghost" onClick={() => setShown(null)}>{tr('C’est fait')}</Button>
          </div>
        </div>
      )}
      {!d.blocked && d.personal_blocked && <p className={`m-0 border-b border-line px-5 py-3 ${small}`}>{d.personal_blocked}</p>}
      {!d.blocked && !d.personal_blocked && (
        <form onSubmit={submit} className="flex flex-wrap items-end gap-2 border-b border-line px-5 py-3">
          <div className="min-w-[12rem] flex-1">
            <Input aria-label={tr('Nom du jeton')} placeholder={tr('Nom du jeton (par exemple : assistant du poste)')} maxLength={80} value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />
          </div>
          <Select aria-label={tr('Portée')} className="w-auto" value={form.scope} onChange={(e) => setForm({ ...form, scope: e.target.value as ApiScope })}>
            <option value="read">{tr('Lecture')}</option>
            {d.write_allowed !== false && <option value="write">{tr('Lecture et écriture (Pro)')}</option>}
          </Select>
          <label className="flex items-center gap-2">
            <span className={small}>{tr('Jours')}</span>
            <Input type="number" className="w-20" min={1} max={d.max_days} value={form.days} onChange={(e) => setForm({ ...form, days: Math.max(1, Math.min(d.max_days, Number(e.target.value) || 1)) })} />
          </label>
          <Button type="submit" variant="primary" disabled={create.isPending || form.name.trim().length < 2}>{tr('Créer un jeton')}</Button>
        </form>
      )}
      {!d.blocked && <ConnectAssistant />}
      {tokens.length > 0 && (
        <ul className="m-0 list-none p-0">
          {tokens.map((t) => (
            <li key={t.id} className="flex flex-wrap items-center gap-2 border-b border-line px-5 py-2.5">
              <span className="font-semibold">{t.name}</span>
              <code className={small}>{t.prefix}…</code>
              {t.scope === 'write' ? <Badge tone="accent">{tr('lecture et écriture')}</Badge> : <Badge>{tr('lecture')}</Badge>}
              <span className={small}>{tr('expire le {date}', { date: day(t.expires_at) })}</span>
              <span className={small}>{t.last_used_at ? tr('utilisé le {date}', { date: dateTime(t.last_used_at) }) : tr('jamais utilisé')}</span>
              <Button
                size="sm"
                variant="ghost"
                onClick={async () => (await askConfirm(tr('Révoquer le jeton « {name} » ?', { name: t.name }), tr('L’application ou l’assistant qui s’en sert perd l’accès aussitôt.'), tr('Révoquer'))) && revoke.mutate(t.id)}
              >
                {tr('Révoquer')}
              </Button>
            </li>
          ))}
        </ul>
      )}
      {grants.length > 0 && (
        <>
          <h3 className="m-0 border-b border-line px-5 py-2.5 font-semibold">{tr('Applications autorisées')}</h3>
          <ul className="m-0 list-none p-0">
            {grants.map((g) => (
              <li key={g.id} className="flex flex-wrap items-center gap-2 border-b border-line px-5 py-2.5">
                <span className="font-semibold">{g.app}</span>
                {g.scope === 'write' ? <Badge tone="accent">{tr('lecture et écriture')}</Badge> : <Badge>{tr('lecture')}</Badge>}
                <span className={small}>{tr('jusqu’au {date}', { date: day(g.expires_at) })}</span>
                <span className={small}>{g.last_used_at ? tr('utilisé le {date}', { date: dateTime(g.last_used_at) }) : tr('jamais utilisé')}</span>
                <Button
                  size="sm"
                  variant="ghost"
                  onClick={async () => (await askConfirm(tr('Retirer l’accès de « {name} » ?', { name: g.app }), tr('L’application perd l’accès aussitôt ; il faudra l’autoriser de nouveau.'), tr('Retirer'))) && revokeGrant.mutate(g.id)}
                >
                  {tr('Retirer l’accès')}
                </Button>
              </li>
            ))}
          </ul>
        </>
      )}
      {d.usage.length > 0 && <UsageList usage={d.usage} limit={15} />}
    </Card>
  )
}

/**
 * Connecter un assistant (0.3.2) : l'adresse du serveur MCP de l'instance et la configuration à
 * coller dans l'assistant, avec le jeton personnel. La référence de l'API v1 pour les applications.
 */
function ConnectAssistant() {
  const origin = typeof window === 'undefined' ? '' : window.location.origin
  const config = JSON.stringify(
    { mcpServers: { setlines: { type: 'http', url: `${origin}/mcp`, headers: { Authorization: 'Bearer stl_…' } } } },
    null,
    2,
  )
  return (
    <details className="border-b border-line px-5 py-3">
      <summary className="cursor-pointer font-semibold">{tr('Connecter un assistant')}</summary>
      <div className="mt-2 flex flex-col gap-2">
        <p className="m-0">
          {tr('Le plus simple : dans l’assistant, ajoutez un connecteur à cette adresse. Il vous demandera de vous connecter à Setlines et d’autoriser l’accès ; aucun jeton à copier.')}
        </p>
        <code className="break-all">{`${origin}/mcp`}</code>
        <p className="m-0">
          {tr('Pour un outil qui ne sait pas se connecter ainsi, ajoutez un serveur MCP distant (HTTP) à la même adresse, avec un jeton en en-tête Authorization :')}
        </p>
        <p className={`m-0 ${small}`}>{tr('Exemple de configuration, à adapter à l’assistant :')}</p>
        <pre className="m-0 overflow-x-auto rounded-ui-sm bg-sunken p-3 text-[length:var(--sl-text-small)]">{config}</pre>
        <p className={`m-0 ${small}`}>
          {tr('Un jeton en lecture ne propose que la lecture ; les gestes d’écriture (action, commentaire, demande) demandent un jeton en lecture et écriture. Pour une application, la référence de l’API :')}{' '}
          <a href="/api/v1/docs" target="_blank" rel="noopener" className="text-accent underline">{'/api/v1/docs'}<NewTabHint /></a>
        </p>
      </div>
    </details>
  )
}
