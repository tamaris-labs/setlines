import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'

import { api, type PlatformMaintenanceNotice } from '../../api'
import { Badge } from '../../components/ui/Badge'
import { Button } from '../../components/ui/Button'
import { askConfirm } from '../../components/ui/confirm'
import { Card, CardHeader } from '../../components/ui/Card'
import { Field, Input } from '../../components/ui/Field'
import { toast } from '../../components/ui/toast'
import { tr } from '../../lib/i18n'
import { when } from '../../components/MaintenanceBanner'

/** Console de la plateforme : annoncer une maintenance, la retirer (rc.21.1, lot SF). */
export function ConsoleMaintenance() {
  const qc = useQueryClient()
  const q = useQuery({ queryKey: ['platform', 'maintenance'], queryFn: api.platform.maintenanceNotices })
  const [message, setMessage] = useState('')
  const [english, setEnglish] = useState('')
  const [start, setStart] = useState('')
  const [end, setEnd] = useState('')
  const done = (rows: PlatformMaintenanceNotice[]) => {
    qc.setQueryData(['platform', 'maintenance'], rows)
    void qc.invalidateQueries({ queryKey: ['maintenance'] })
  }
  const add = useMutation({
    mutationFn: () => api.platform.addMaintenance({ message, message_en: english || null, starts_at: new Date(start).toISOString(), ends_at: new Date(end).toISOString() }),
    onSuccess: (rows) => {
      done(rows)
      setMessage('')
      setEnglish('')
      toast.success(tr('Bandeau affiché dans toutes les organisations'))
    },
    onError: (e: Error) => toast.error(e.message),
  })
  const remove = useMutation({ mutationFn: api.platform.removeMaintenance, onSuccess: done, onError: (e: Error) => toast.error(e.message) })
  const rows = q.data ?? []
  return (
    <Card>
      <CardHeader title={tr('Bandeau de maintenance')} subtitle={tr('Affiché en haut de l’application dans toutes les organisations, et sur l’écran de connexion, dès maintenant et jusqu’à la fin annoncée.')} />
      <form
        className="grid gap-2 border-t border-line px-5 py-3 sm:grid-cols-2"
        onSubmit={(e) => {
          e.preventDefault()
          add.mutate()
        }}
      >
        <Field label={tr('Début')}>
          {(id, hint) => <Input id={id} aria-describedby={hint} type="datetime-local" required value={start} onChange={(e) => setStart(e.target.value)} />}
        </Field>
        <Field label={tr('Fin')}>
          {(id, hint) => <Input id={id} aria-describedby={hint} type="datetime-local" required value={end} onChange={(e) => setEnd(e.target.value)} />}
        </Field>
        <div className="sm:col-span-2">
        <Field label={tr('Message')}>
          {(id, hint) => <Input id={id} aria-describedby={hint} required minLength={5} maxLength={300} placeholder={tr('Mise à jour de Setlines : coupure de 10 minutes.')} value={message} onChange={(e) => setMessage(e.target.value)} />}
        </Field>
        </div>
        <div className="sm:col-span-2">
        <Field label={tr('En anglais (facultatif)')}>
          {(id, hint) => <Input id={id} aria-describedby={hint} maxLength={300} value={english} onChange={(e) => setEnglish(e.target.value)} />}
        </Field>
        </div>
        <div className="sm:col-span-2">
          <Button type="submit" variant="primary" size="sm" disabled={add.isPending || message.length < 5 || !start || !end}>
            {tr('Afficher le bandeau')}
          </Button>
        </div>
      </form>
      <ul className="m-0 flex list-none flex-col p-0">
        {rows.map((n) => (
          <li key={n.id} className="flex flex-wrap items-center gap-x-3 gap-y-1 border-t border-line px-5 py-2">
            <Badge tone={n.ongoing ? 'swell' : 'neutral'}>{n.ongoing ? tr('En cours') : tr('Annoncée')}</Badge>
            <span className="min-w-0 flex-1 basis-48">
              {n.message}
              <span className="block text-[length:var(--sl-text-small)] text-muted">{tr('du {start} au {end}', { start: when(n.starts_at), end: when(n.ends_at) })}{n.author ? ` · ${n.author}` : ''}</span>
            </span>
            <Button size="sm" variant="ghost" disabled={remove.isPending} onClick={async () => (await askConfirm(tr('Retirer cette annonce de maintenance ?'), tr('Le bandeau disparaît pour toutes les organisations. C’est définitif.'), tr('Retirer'))) && remove.mutate(n.id)}>
              {tr('Retirer')}
            </Button>
          </li>
        ))}
      </ul>
    </Card>
  )
}
