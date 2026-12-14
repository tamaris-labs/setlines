import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'

import { api, type ApiAdminOut, type ApiPolicy, type ApiPolicyIn, type ApiUsageOut } from '../../api'
import { addDays, dateTime, day, localToday } from '../../lib/format'
import { tr } from '../../lib/i18n'
import { Badge } from '../../components/ui/Badge'
import { Button } from '../../components/ui/Button'
import { Card, CardHeader } from '../../components/ui/Card'
import { Input } from '../../components/ui/Field'
import { ProMark } from '../../components/ui/ProMark'
import { askConfirm } from '../../components/ui/confirm'
import { toast } from '../../components/ui/toast'

const key = ['api-access']
const small = 'text-[length:var(--sl-text-small)] text-muted'

/**
 * API publique et assistants extérieurs (0.3.2) : trois clés, toutes nécessaires. L'organisation
 * active, l'administration autorise chaque membre jusqu'à une date (jamais un invité ni un
 * prestataire), la personne accepte la charte et crée ses jetons (Mes sessions). Ici :
 * l'activation, les autorisations, tous les jetons (révocables) et le journal de leur usage.
 */
export function ApiAccessPanel() {
  const qc = useQueryClient()
  const query = useQuery({ queryKey: key, queryFn: api.apiAccess.admin, retry: false })
  const [filter, setFilter] = useState('')
  const [until, setUntil] = useState(() => addDays(localToday(), 90))
  const done = (d: ApiAdminOut) => qc.setQueryData(key, d)
  const onError = (e: Error) => toast.error(e.message)
  const policy = useMutation({ mutationFn: api.apiAccess.setPolicy, onSuccess: done, onError })
  const allow = useMutation({ mutationFn: ({ id, date }: { id: string; date: string | null }) => api.apiAccess.allow(id, date), onSuccess: done, onError })
  const revoke = useMutation({ mutationFn: api.apiAccess.revoke, onSuccess: done, onError })
  const d = query.data
  if (!d?.members) return null
  const needle = filter.trim().toLowerCase()
  const members = d.members.filter((m) => !needle || m.name.toLowerCase().includes(needle))
  const shown = needle ? members : members.slice(0, 30)
  const tokens = d.tokens.filter((t) => t.active)
  return (
    <Card>
      <CardHeader
        title={tr('API et assistants extérieurs')}
        subtitle={tr('Une autre application, ou un assistant extérieur, lit Setlines au nom d’une personne, avec ses droits et rien de plus. Lecture dans le socle ; écriture (action, commentaire, demande) en version Pro.')}
        actions={<ProMark />}
      />
      {!d.available ? (
        <p className="m-0 px-5 py-4 text-muted">{tr('Fermée dans la démonstration : ouverte dans l’essai et dans votre installation.')}</p>
      ) : (
        <PolicySection d={d} pending={policy.isPending} onChange={(body) => policy.mutate(body)} />
      )}
      {d.enabled && <AppsSection d={d} onDone={done} />}
      {d.enabled && (
        <>
          <p className={`m-0 border-b border-line px-5 py-2.5 ${small}`}>
            {tr('Autorisez chaque personne jusqu’à une date (un an au plus) ; elle accepte la charte puis crée ses jetons dans « Mes sessions ». Setlines ne peut pas vérifier quel assistant emploie un jeton : la charte engage la personne à n’en confier qu’aux outils que vous autorisez.')}
          </p>
          <div className="flex flex-wrap items-end gap-3 border-b border-line px-5 py-3">
            <div className="min-w-[12rem] flex-1">
              <Input aria-label={tr('Chercher une personne')} placeholder={tr('Chercher une personne')} value={filter} onChange={(e) => setFilter(e.target.value)} />
            </div>
            <label className="flex items-center gap-2">
              <span className={small}>{tr('Autoriser jusqu’au')}</span>
              <Input type="date" className="w-auto" value={until} min={localToday()} max={addDays(localToday(), 366)} onChange={(e) => setUntil(e.target.value)} />
            </label>
          </div>
          <ul className="m-0 list-none p-0">
            {shown.map((m) => {
              const allowed = m.allowed_until && m.allowed_until >= localToday()
              return (
                <li key={m.user_id} className="flex flex-wrap items-center gap-2 border-b border-line px-5 py-2.5">
                  <span className="min-w-[10rem] flex-1 font-semibold">{m.name}</span>
                  {allowed ? <Badge tone="calm">{tr('autorisé jusqu’au {date}', { date: day(m.allowed_until) })}</Badge> : <span className={small}>{tr('non autorisé')}</span>}
                  {allowed && !m.charter_at && <Badge>{tr('charte à accepter')}</Badge>}
                  {m.tokens > 0 && <span className={small}>{m.tokens > 1 ? tr('{n} jetons actifs', { n: m.tokens }) : tr('1 jeton actif')}</span>}
                  <Button size="sm" variant="secondary" disabled={allow.isPending || !until} onClick={() => allow.mutate({ id: m.user_id, date: until })}>
                    {allowed ? tr('Prolonger') : tr('Autoriser')}
                  </Button>
                  {m.allowed_until && (
                    <Button
                      size="sm"
                      variant="ghost"
                      onClick={async () => (await askConfirm(tr('Retirer l’autorisation de {name} ?', { name: m.name }), tr('Ses jetons sont révoqués aussitôt.'), tr('Retirer'))) && allow.mutate({ id: m.user_id, date: null })}
                    >
                      {tr('Retirer')}
                    </Button>
                  )}
                </li>
              )
            })}
          </ul>
          {!needle && members.length > shown.length && <p className={`m-0 border-b border-line px-5 py-2 ${small}`}>{tr('{n} autres personnes : cherchez par le nom.', { n: members.length - shown.length })}</p>}
        </>
      )}
      {tokens.length > 0 && (
        <>
          <h3 className="m-0 border-b border-line px-5 py-2.5 font-semibold">{tr('Jetons actifs')}</h3>
          <ul className="m-0 list-none p-0">
            {tokens.map((t) => (
              <li key={t.id} className="flex flex-wrap items-center gap-2 border-b border-line px-5 py-2.5">
                <span className="font-semibold">{t.user}</span>
                <span>{t.name}</span>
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
        </>
      )}
      {d.usage.length > 0 && <UsageList usage={d.usage} withUser />}
    </Card>
  )
}

const policies = (): { id: ApiPolicy; label: string; help: string }[] => [
  { id: 'off', label: tr('Interdit'), help: tr('Ni API, ni assistant, ni jeton.') },
  {
    id: 'internal',
    label: tr('Outils de l’entreprise seulement'),
    help: tr('Seules les applications que vous déclarez ci-dessous (Copilot de l’entreprise, assistant hébergé en interne) peuvent demander l’accès.'),
  },
  {
    id: 'external',
    label: tr('Outils externes permis'),
    help: tr('Tout assistant compatible peut demander l’accès ; chaque personne le valide à l’écran de consentement. Vous pouvez bloquer une application.'),
  },
]

/** Politique de l'organisation (0.3.3) et réglages communs. */
function PolicySection({ d, pending, onChange }: { d: ApiAdminOut; pending: boolean; onChange: (body: ApiPolicyIn) => void }) {
  const [networks, setNetworks] = useState(d.networks)
  const [days, setDays] = useState(String(d.max_days))
  return (
    <div className="flex flex-col gap-3 border-b border-line px-5 py-4">
      <fieldset className="m-0 flex flex-col gap-2 border-0 p-0">
        <legend className="mb-1 font-semibold">{tr('Politique de l’organisation')}</legend>
        {policies().map((p) => (
          <label key={p.id} className="flex items-start gap-2">
            <input type="radio" name="api-policy" className="mt-1" checked={d.policy === p.id} disabled={pending} onChange={() => onChange({ policy: p.id })} />
            <span>
              <span className="font-semibold">{p.label}</span>
              <span className={`block ${small}`}>{p.help}</span>
            </span>
          </label>
        ))}
      </fieldset>
      {d.policy !== 'off' && (
        <div className="flex flex-col gap-2">
          <label className="flex items-center gap-2">
            <input type="checkbox" checked={d.read_only} disabled={pending} onChange={(e) => onChange({ read_only: e.target.checked })} />
            {tr('Lecture seule pour tous')}
          </label>
          <label className="flex items-center gap-2">
            <input type="checkbox" checked={d.exclude_confidential} disabled={pending} onChange={(e) => onChange({ exclude_confidential: e.target.checked })} />
            {tr('Exclure les projets confidentiels')}
          </label>
          {d.policy === 'internal' && (
            <label className="flex items-start gap-2">
              <input type="checkbox" className="mt-1" checked={d.internal_tokens} disabled={pending} onChange={(e) => onChange({ internal_tokens: e.target.checked })} />
              <span>
                {tr('Outil interne sans OAuth')}
                <span className={`block ${small}`}>{tr('Jetons personnels copiés, en lecture seule, 30 jours au plus, depuis les réseaux de l’organisation seulement.')}</span>
              </span>
            </label>
          )}
          <div className="flex flex-wrap items-end gap-3">
            <label className="flex items-center gap-2">
              <span className={small}>{tr('Durée maximale d’un accès (jours)')}</span>
              <Input type="number" className="w-20" min={1} max={90} value={days} onChange={(e) => setDays(e.target.value)} onBlur={() => Number(days) !== d.max_days && onChange({ max_days: Math.max(1, Math.min(90, Number(days) || 90)) })} />
            </label>
            <label className="flex min-w-[16rem] flex-1 items-center gap-2">
              <span className={small}>{tr('Réseaux de l’organisation')}</span>
              <Input placeholder={tr('vide : partout (exemple : 10.0.0.0/8)')} value={networks} maxLength={500} onChange={(e) => setNetworks(e.target.value)} onBlur={() => networks !== d.networks && onChange({ networks })} />
            </label>
          </div>
        </div>
      )}
    </div>
  )
}

/** Applications branchées par OAuth : déclarées par l'organisation, ou enregistrées seules (bloquables). */
function AppsSection({ d, onDone }: { d: ApiAdminOut; onDone: (d: ApiAdminOut) => void }) {
  const [form, setForm] = useState({ name: '', uris: '', confidential: true })
  const [created, setCreated] = useState<{ client_id: string; client_secret: string | null } | null>(null)
  const onError = (e: Error) => toast.error(e.message)
  const declare = useMutation({
    mutationFn: () => api.apiAccess.declareApp({ name: form.name.trim(), redirect_uris: form.uris.split(/\s+/).filter(Boolean), confidential: form.confidential }),
    onSuccess: (r) => {
      onDone(r.admin)
      setCreated({ client_id: r.client_id, client_secret: r.client_secret })
      setForm({ name: '', uris: '', confidential: true })
    },
    onError,
  })
  const remove = useMutation({ mutationFn: api.apiAccess.removeApp, onSuccess: onDone, onError })
  const block = useMutation({ mutationFn: ({ id, blocked }: { id: string; blocked: boolean }) => api.apiAccess.blockApp(id, blocked), onSuccess: onDone, onError })
  const approve = useMutation({ mutationFn: ({ id, approved }: { id: string; approved: boolean }) => api.apiAccess.approveApp(id, approved), onSuccess: onDone, onError })
  const revoke = useMutation({ mutationFn: api.apiAccess.revokeGrant, onSuccess: onDone, onError })
  const grants = d.grants.filter((g) => g.active)
  const submit = (e: FormEvent) => {
    e.preventDefault()
    if (form.name.trim().length >= 2 && form.uris.trim()) declare.mutate()
  }
  return (
    <>
      <h3 className="m-0 border-b border-line px-5 py-2.5 font-semibold">{tr('Applications')}</h3>
      {created && (
        <div className="flex flex-col gap-1 border-b border-line bg-accent-soft px-5 py-3">
          <p className="m-0 font-semibold">{tr('À recopier dans l’application, montré cette fois seulement :')}</p>
          <span>
            {tr('Identifiant')} <code className="break-all">{created.client_id}</code>
          </span>
          {created.client_secret && (
            <span>
              {tr('Secret')} <code className="break-all">{created.client_secret}</code>
            </span>
          )}
          <div>
            <Button size="sm" variant="ghost" onClick={() => setCreated(null)}>{tr('C’est fait')}</Button>
          </div>
        </div>
      )}
      {d.apps.length > 0 && (
        <ul className="m-0 list-none p-0">
          {d.apps.map((a) => (
            <li key={a.id} className="flex flex-wrap items-center gap-2 border-b border-line px-5 py-2.5">
              <span className="font-semibold">{a.name}</span>
              {a.kind === 'declared' ? <Badge tone="calm">{tr('déclarée')}</Badge> : <Badge>{tr('enregistrée seule, nom non vérifié')}</Badge>}
              {a.blocked && <Badge tone="rough">{tr('bloquée')}</Badge>}
              {!a.blocked && a.approval === 'pending' && <Badge tone="swell">{tr('à approuver')}</Badge>}
              {!a.blocked && a.approval === 'approved' && <Badge tone="calm">{tr('approuvée')}</Badge>}
              <span className={small}>{a.redirect_uris.map((u) => hostOf(u)).join(', ')}</span>
              <span className={small}>{a.users > 1 ? tr('{n} personnes', { n: a.users }) : a.users === 1 ? tr('1 personne') : tr('aucune personne')}</span>
              {a.kind === 'declared' && <code className={small}>{a.client_id}</code>}
              {a.kind === 'declared' ? (
                <Button size="sm" variant="ghost" onClick={async () => (await askConfirm(tr('Retirer l’application « {name} » ?', { name: a.name }), tr('Ses accès tombent aussitôt.'), tr('Retirer'))) && remove.mutate(a.id)}>
                  {tr('Retirer')}
                </Button>
              ) : (
                <>
                  {/* À approuver (1.0.4, M4) ; approuvée, elle se coupe par « Bloquer » */}
                  {!a.blocked && a.approval === 'pending' && (
                    <Button size="sm" variant="secondary" busy={approve.isPending} onClick={() => approve.mutate({ id: a.id, approved: true })}>
                      {tr('Autoriser l’accès')}
                    </Button>
                  )}
                  <Button size="sm" variant="ghost" disabled={block.isPending} onClick={() => block.mutate({ id: a.id, blocked: !a.blocked })}>
                    {a.blocked ? tr('Débloquer') : tr('Bloquer')}
                  </Button>
                </>
              )}
            </li>
          ))}
        </ul>
      )}
      <details className="border-b border-line px-5 py-3">
        <summary className="cursor-pointer font-semibold">{tr('Déclarer une application')}</summary>
        <form onSubmit={submit} className="mt-2 flex flex-col gap-2">
          <p className={`m-0 ${small}`}>{tr('Pour le Copilot de l’entreprise, LibreChat ou un assistant interne : son nom et ses adresses de retour exactes (une par ligne). Setlines donne un identifiant et, pour une application serveur, un secret.')}</p>
          <Input aria-label={tr('Nom de l’application')} placeholder={tr('Nom de l’application')} maxLength={80} value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />
          <textarea
            aria-label={tr('Adresses de retour')}
            placeholder={tr('Adresses de retour (https://…)')}
            rows={2}
            className="rounded-ui-sm border border-line bg-surface p-2"
            value={form.uris}
            onChange={(e) => setForm({ ...form, uris: e.target.value })}
          />
          <label className="flex items-center gap-2">
            <input type="checkbox" checked={form.confidential} onChange={(e) => setForm({ ...form, confidential: e.target.checked })} />
            {tr('Application serveur, avec un secret')}
          </label>
          <div>
            <Button type="submit" variant="primary" disabled={declare.isPending || form.name.trim().length < 2 || !form.uris.trim()}>{tr('Déclarer l’application')}</Button>
          </div>
        </form>
      </details>
      {grants.length > 0 && (
        <>
          <h3 className="m-0 border-b border-line px-5 py-2.5 font-semibold">{tr('Accès donnés aux applications')}</h3>
          <ul className="m-0 list-none p-0">
            {grants.map((g) => (
              <li key={g.id} className="flex flex-wrap items-center gap-2 border-b border-line px-5 py-2.5">
                <span className="font-semibold">{g.user}</span>
                <span>{g.app}</span>
                {g.scope === 'write' ? <Badge tone="accent">{tr('lecture et écriture')}</Badge> : <Badge>{tr('lecture')}</Badge>}
                <span className={small}>{tr('jusqu’au {date}', { date: day(g.expires_at) })}</span>
                <span className={small}>{g.last_used_at ? tr('utilisé le {date}', { date: dateTime(g.last_used_at) }) : tr('jamais utilisé')}</span>
                <Button size="sm" variant="ghost" onClick={async () => (await askConfirm(tr('Retirer l’accès de « {name} » ?', { name: g.app }), tr('L’application perd l’accès aussitôt ; il faudra l’autoriser de nouveau.'), tr('Retirer'))) && revoke.mutate(g.id)}>
                  {tr('Retirer l’accès')}
                </Button>
              </li>
            ))}
          </ul>
        </>
      )}
    </>
  )
}

function hostOf(uri: string): string {
  try {
    const u = new URL(uri)
    return u.hostname || `${u.protocol}//`
  } catch {
    return uri
  }
}

/** Journal d'usage des jetons : le plus récent d'abord, refus compris. */
export function UsageList({ usage, withUser = false, limit = 30 }: { usage: ApiUsageOut[]; withUser?: boolean; limit?: number }) {
  return (
    <details className="px-5 py-3">
      <summary className="cursor-pointer font-semibold">{tr('Journal d’usage ({n} dernières requêtes)', { n: usage.length })}</summary>
      <ul className="m-0 mt-2 flex list-none flex-col gap-1 p-0">
        {usage.slice(0, limit).map((u, i) => (
          <li key={`${u.at}-${i}`} className={`flex flex-wrap gap-x-2 ${small}`}>
            <span>{dateTime(u.at)}</span>
            {withUser && <span className="text-ink">{u.user}</span>}
            <span>{u.token}</span>
            <span>{u.channel === 'mcp' ? tr('assistant') : tr('API')}</span>
            <code>{u.tool ?? `${u.method} ${u.path}`}</code>
            {u.refused && <Badge tone="rough">{u.refused}</Badge>}
          </li>
        ))}
      </ul>
    </details>
  )
}
