import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useState, type FormEvent } from 'react'

import { api, type MailboxInput, type MailboxSetup } from '../../api'
import { dateTime } from '../../lib/format'
import { Badge } from '../../components/ui/Badge'
import { Button } from '../../components/ui/Button'
import { askConfirm } from '../../components/ui/confirm'
import { Card, CardHeader } from '../../components/ui/Card'
import { Field, Input } from '../../components/ui/Field'
import { toast } from '../../components/ui/toast'
import { tr } from '../../lib/i18n'

const empty: MailboxInput = { address: '', host: '', port: 993, username: '', password: '', folder: 'INBOX', enabled: false }

const fromSetup = (s: MailboxSetup): MailboxInput => ({
  address: s.address,
  host: s.host,
  port: s.port,
  username: s.username,
  password: '',
  folder: s.folder,
  enabled: s.enabled,
})

/**
 * Réponses par courriel (administration) : Setlines relève une boîte existante de l'organisation.
 * Le mot de passe s'enregistre chiffré et n'est jamais réaffiché.
 */
export function MailboxPanel() {
  const qc = useQueryClient()
  const query = useQuery({ queryKey: ['mailbox'], queryFn: api.mailbox.get })
  const [form, setForm] = useState<MailboxInput>(empty)
  useEffect(() => {
    if (query.data?.configured) setForm(fromSetup(query.data))
  }, [query.data])
  const onError = (e: Error) => toast.error(e.message)
  const save = useMutation({
    mutationFn: () => api.mailbox.save(form),
    onSuccess: (s) => {
      qc.setQueryData(['mailbox'], s)
      toast.success(s.enabled ? tr('Boîte enregistrée : testez la connexion') : tr('Boîte enregistrée, relevé désactivé'))
    },
    onError,
  })
  const test = useMutation({
    mutationFn: api.mailbox.test,
    onSuccess: (r) => (r.ok ? toast.success(r.message) : toast.error(r.message)),
    onError,
  })
  const remove = useMutation({
    mutationFn: api.mailbox.remove,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['mailbox'] })
      setForm(empty)
      toast.success(tr('Boîte retirée'))
    },
    onError,
  })
  const s = query.data
  const set = (patch: Partial<MailboxInput>) => setForm({ ...form, ...patch })
  const ready = form.address.includes('@') && form.host.trim() && form.username.trim() && (form.password || s?.password_set || !form.enabled)
  const submit = (e: FormEvent) => {
    e.preventDefault()
    if (ready) save.mutate()
  }

  return (
    <Card>
      <CardHeader
        title={tr('Réponses par courriel')}
        subtitle={tr('Répondre au courriel d’une mention ajoute la réponse au fil, depuis une boîte que l’organisation a déjà.')}
        actions={s?.configured ? <Badge tone={s.enabled ? 'calm' : 'neutral'}>{s.enabled ? tr('Relevé actif') : tr('Désactivé')}</Badge> : undefined}
      />
      <p className="m-0 border-b border-line px-5 py-2.5 text-[length:var(--sl-text-small)] text-muted">{tr('Les courriels de mention proposent de répondre à cette boîte (adresse en « + »). Setlines la relève chaque minute en IMAP chiffré (TLS, certificat vérifié) et range les messages lus dans le dossier Setlines. Gmail : créez un mot de passe d’application. Microsoft 365 n’accepte plus l’IMAP par mot de passe : pas encore pris en charge.')}</p>
      <form onSubmit={submit} className="flex flex-col gap-3 px-5 py-4">
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label={tr('Adresse de la boîte')}>
            {(id, d) => <Input id={id} aria-describedby={d} type="email" autoComplete="off" placeholder="setlines@exemple.fr" value={form.address} onChange={(e) => set({ address: e.target.value })} />}
          </Field>
          <Field label={tr('Identifiant')}>
            {(id, d) => <Input id={id} aria-describedby={d} autoComplete="off" placeholder="setlines@exemple.fr" value={form.username} onChange={(e) => set({ username: e.target.value })} />}
          </Field>
          <Field label={tr('Serveur IMAP')}>
            {(id, d) => <Input id={id} aria-describedby={d} autoComplete="off" placeholder="imap.exemple.fr" value={form.host} onChange={(e) => set({ host: e.target.value })} />}
          </Field>
          <Field label={tr('Port (TLS)')} hint={tr('993 en général')}>
            {(id, d) => <Input id={id} aria-describedby={d} type="number" min={1} max={65535} value={form.port} onChange={(e) => set({ port: Number(e.target.value) || 993 })} />}
          </Field>
          <Field label={tr('Mot de passe')} hint={s?.password_set ? tr('Enregistré : laissez vide pour le garder') : undefined}>
            {(id, d) => <Input id={id} aria-describedby={d} type="password" autoComplete="new-password" value={form.password} onChange={(e) => set({ password: e.target.value })} />}
          </Field>
          <Field label={tr('Dossier relevé')}>
            {(id, d) => <Input id={id} aria-describedby={d} value={form.folder} onChange={(e) => set({ folder: e.target.value })} />}
          </Field>
        </div>
        <label className="flex items-center gap-1.5">
          <input type="checkbox" checked={form.enabled} onChange={(e) => set({ enabled: e.target.checked })} />{tr('Relever cette boîte')}</label>
        <div className="flex flex-wrap gap-2">
          <Button type="submit" variant="primary" disabled={save.isPending || !ready}>{tr('Enregistrer la boîte')}</Button>
          {s?.configured && (
            <>
              <Button variant="secondary" disabled={test.isPending} onClick={() => test.mutate()}>{tr('Tester la connexion')}</Button>
              <Button variant="ghost" onClick={async () => (await askConfirm(tr('Retirer la boîte aux lettres ?'), tr('Ses réglages de connexion sont effacés. Il faudra la reconfigurer pour la rétablir.'), tr('Retirer'))) && remove.mutate()}>{tr('Retirer')}</Button>
            </>
          )}
        </div>
        {s?.configured && (s.last_polled_at || s.last_error) && (
          <div className="flex flex-wrap items-center gap-2 text-[length:var(--sl-text-small)] text-muted">
            {s.last_polled_at && <span>{tr('Dernier relevé {dateTime}{v}', { dateTime: dateTime(s.last_polled_at), v: s.last_summary ? ` · ${s.last_summary}` : '' })}</span>}
            {s.last_error && <Badge tone="rough">{s.last_error}</Badge>}
          </div>
        )}
      </form>
    </Card>
  )
}
