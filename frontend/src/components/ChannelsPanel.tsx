import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'

import { api, type Channel, type ChannelEvent, type ChannelInput } from '../api'
import { dateTime } from '../lib/format'
import { Badge } from './ui/Badge'
import { Button } from './ui/Button'
import { askConfirm } from './ui/confirm'
import { Card, CardHeader } from './ui/Card'
import { Input, Select } from './ui/Field'
import { toast } from './ui/toast'
import { tr } from '../lib/i18n'

const eventLabel: Record<ChannelEvent, string> = {
  weather: 'Changement de météo',
  decision: tr('Décision hors séance'),
  report: tr('Compte rendu validé'),
  milestone: tr('Date protégée menacée'),
  project: tr('Nouveau projet'),
}

/**
 * Canaux Teams et Slack d'un projet (responsable) ou de l'organisation (administration).
 * Un canal reçoit un fait, un titre et un lien : jamais de montant, de risque ni de commentaire.
 */
export function ChannelsPanel({ projectId, restricted = false }: { projectId?: string; restricted?: boolean }) {
  const qc = useQueryClient()
  const key = ['channels', projectId ?? 'org']
  const query = useQuery({ queryKey: key, queryFn: () => (projectId ? api.channels.project(projectId) : api.channels.org()) })
  const events: ChannelEvent[] = projectId ? ['weather', 'decision', 'report', 'milestone'] : ['project', 'weather', 'decision', 'report', 'milestone']
  const [form, setForm] = useState<ChannelInput>({ kind: 'teams', name: '', url: '', events: events.slice(0, 3) })
  const [open, setOpen] = useState(false)
  const onError = (e: Error) => toast.error(e.message)
  const add = useMutation({
    mutationFn: () => (projectId ? api.channels.addProject(projectId, form) : api.channels.addOrg(form)),
    onSuccess: (list) => {
      qc.setQueryData(key, list)
      setForm({ ...form, name: '', url: '' })
      setOpen(false)
      toast.success(tr('Canal ajouté : envoyez un message de test'))
    },
    onError,
  })
  const refresh = () => qc.invalidateQueries({ queryKey: key })
  const test = useMutation({
    mutationFn: api.channels.test,
    onSuccess: (c) => {
      refresh()
      if (c.last_error) toast.error(c.last_error)
      else toast.success(tr('Message de test envoyé'))
    },
    onError,
  })
  const patch = useMutation({ mutationFn: ({ id, body }: { id: string; body: Parameters<typeof api.channels.patch>[1] }) => api.channels.patch(id, body), onSuccess: refresh, onError })
  const remove = useMutation({ mutationFn: api.channels.remove, onSuccess: refresh, onError })

  const submit = (e: FormEvent) => {
    e.preventDefault()
    if (form.name.trim().length >= 2 && form.url.trim() && form.events.length) add.mutate()
  }
  const toggle = (c: Channel, ev: ChannelEvent) => {
    const next = c.events.includes(ev) ? c.events.filter((x) => x !== ev) : [...c.events, ev]
    if (next.length) patch.mutate({ id: c.id, body: { events: next } })
  }

  return (
    <Card>
      <CardHeader
        title={tr('Teams et Slack')}
        subtitle={projectId ? tr('Les nouvelles du projet dans le canal de l’équipe.') : tr('Les nouvelles des projets ouverts dans un canal de l’organisation.')}
        actions={
          !open ? (
            <Button size="sm" variant="secondary" onClick={() => setOpen(true)}>{tr('Ajouter un canal')}</Button>
          ) : undefined
        }
      />
      <p className="m-0 border-b border-line px-5 py-2.5 text-[length:var(--sl-text-small)] text-muted">{tr('Toute personne du canal lira ces messages : un fait, le nom du projet et un lien, jamais de montant ni de risque.')}{restricted && tr(' Ce projet est restreint : vérifiez que les membres du canal peuvent le connaître.')}
        {!projectId && tr(' Les projets restreints et confidentiels n’y apparaissent jamais.')}
      </p>
      {open && (
        <form onSubmit={submit} className="flex flex-col gap-3 border-b border-line px-5 py-4">
          <div className="flex flex-wrap gap-2">
            <Select aria-label={tr('Outil')} value={form.kind} onChange={(e) => setForm({ ...form, kind: e.target.value as ChannelInput['kind'] })} className="w-auto">
              <option value="teams">{tr('Microsoft Teams')}</option>
              <option value="slack">{tr('Slack')}</option>
            </Select>
            <div className="min-w-[10rem] flex-1">
              <Input aria-label={tr('Nom du canal')} placeholder={form.kind === 'slack' ? '#projet-m365' : tr('Équipe DSI · Projets')} value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />
            </div>
          </div>
          <Input
            aria-label={tr('Adresse du webhook')}
            type="url"
            autoComplete="off"
            placeholder={form.kind === 'slack' ? 'https://hooks.slack.com/services/…' : 'https://…logic.azure.com/workflows/… (workflow « Publier dans un canal »)'}
            value={form.url}
            onChange={(e) => setForm({ ...form, url: e.target.value })}
          />
          <fieldset className="m-0 flex flex-wrap gap-x-4 gap-y-1.5 border-0 p-0">
            <legend className="mb-1 font-medium">{tr('Ce que le canal reçoit')}</legend>
            {events.map((ev) => (
              <label key={ev} className="flex items-center gap-1.5">
                <input
                  type="checkbox"
                  checked={form.events.includes(ev)}
                  onChange={(e) => setForm({ ...form, events: e.target.checked ? [...form.events, ev] : form.events.filter((x) => x !== ev) })}
                />
                {eventLabel[ev]}
              </label>
            ))}
          </fieldset>
          <div className="flex gap-2">
            <Button type="submit" variant="primary" disabled={add.isPending || form.name.trim().length < 2 || !form.url.trim() || !form.events.length}>{tr('Ajouter le canal')}</Button>
            <Button variant="ghost" onClick={() => setOpen(false)}>{tr('Annuler')}</Button>
          </div>
        </form>
      )}
      {query.data?.length === 0 && !open && <p className="m-0 px-5 py-4 text-muted">{tr('Aucun canal.')}</p>}
      <ul className="m-0 flex list-none flex-col p-0">
        {query.data?.map((c) => (
          <li key={c.id} className="flex flex-col gap-2 border-b border-line px-5 py-3 last:border-b-0">
            <div className="flex flex-wrap items-center gap-2">
              <Badge tone="accent">{c.kind === 'teams' ? 'Teams' : 'Slack'}</Badge>
              <span className="font-semibold">{c.name}</span>
              <span className="text-[length:var(--sl-text-small)] text-muted">{c.host}</span>
              {!c.active && <Badge>{tr('en pause')}</Badge>}
              {c.last_error ? <Badge tone="rough">{c.last_error}</Badge> : c.last_sent_at ? <span className="text-[length:var(--sl-text-small)] text-muted">{tr('dernier envoi {dateTime}', { dateTime: dateTime(c.last_sent_at) })}</span> : null}
            </div>
            <div className="flex flex-wrap gap-x-4 gap-y-1">
              {events.map((ev) => (
                <label key={ev} className="flex items-center gap-1.5 text-[length:var(--sl-text-small)]">
                  <input type="checkbox" checked={c.events.includes(ev)} onChange={() => toggle(c, ev)} />
                  {eventLabel[ev]}
                </label>
              ))}
            </div>
            <div className="flex flex-wrap gap-2">
              <Button size="sm" variant="secondary" disabled={test.isPending} onClick={() => test.mutate(c.id)}>{tr('Envoyer un test')}</Button>
              <Button size="sm" variant="ghost" onClick={() => patch.mutate({ id: c.id, body: { active: !c.active } })}>
                {c.active ? tr('Mettre en pause') : tr('Reprendre')}
              </Button>
              <Button size="sm" variant="ghost" onClick={async () => (await askConfirm(tr('Retirer le canal « {name} » ?', { name: c.name }), tr('Plus aucune notification n’y sera envoyée. C’est définitif : il faudra recoller l’adresse pour le rétablir.'), tr('Retirer'))) && remove.mutate(c.id)}>{tr('Retirer')}</Button>
            </div>
          </li>
        ))}
      </ul>
    </Card>
  )
}
