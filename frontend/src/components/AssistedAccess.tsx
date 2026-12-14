/**
 * Accès accompagné temporaire (0.2.6) : l'administrateur accorde à une personne nommée de
 * l'assistance un compte ordinaire de l'organisation, lecteur ou contributeur, pour une durée
 * d'une heure à sept jours ; il le retire quand il veut. Jamais par défaut ; tracé au journal.
 */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'

import { api, type Me } from '../api'
import { dateTime } from '../lib/format'
import { tr } from '../lib/i18n'
import { Badge } from './ui/Badge'
import { Button } from './ui/Button'
import { Card, CardHeader } from './ui/Card'
import { Field, Input, Select } from './ui/Field'
import { askConfirm } from './ui/confirm'
import { toast } from './ui/toast'

/** Bandeau : aux administrateurs tant qu'un accès est ouvert, à la personne accompagnée. */
export function AssistedBanner({ me }: { me: Me }) {
  const own = me.assisted_until
  const open = me.assisted_open ?? []
  if (!own && open.length === 0) return null
  return (
    <div role="status" className="flex flex-col gap-0.5 border-b border-swell/40 bg-swell/10 px-gutter py-2 text-ink">
      {own ? (
        <p className="m-0">{tr('Accès accompagné, accordé par l’administrateur de l’organisation, jusqu’au {date}.', { date: dateTime(own) })}</p>
      ) : (
        open.map((a) => (
          <p key={a.name} className="m-0">
            <a href="#/parametrage?onglet=securite" className="text-ink">
              {tr('Accès accompagné ouvert : {name}, jusqu’au {date}.', { name: a.name, date: dateTime(a.until) })}
            </a>
          </p>
        ))
      )}
    </div>
  )
}

const DURATIONS = [1, 4, 24, 72, 168]

function durationLabel(hours: number): string {
  if (hours < 24) return tr(hours > 1 ? '{n} heures' : '{n} heure', { n: hours })
  const days = hours / 24
  return tr(days > 1 ? '{n} jours' : '{n} jour', { n: days })
}

/** Carte des Réglages, Sécurité : accorder, voir, retirer. */
export function AssistedAccessCard() {
  const qc = useQueryClient()
  const q = useQuery({ queryKey: ['assisted-access'], queryFn: api.assistedAccess.list })
  const [name, setName] = useState('')
  const [email, setEmail] = useState('')
  const [hours, setHours] = useState(24)
  const [role, setRole] = useState<'reader' | 'contributor'>('reader')
  const refresh = (rows: Awaited<ReturnType<typeof api.assistedAccess.list>>) => {
    qc.setQueryData(['assisted-access'], rows)
    void qc.invalidateQueries({ queryKey: ['me'] })
  }
  const grant = useMutation({
    mutationFn: () => api.assistedAccess.grant({ name: name.trim(), email: email.trim(), hours, role }),
    onSuccess: (rows) => {
      refresh(rows)
      setName('')
      setEmail('')
      toast.success(tr('Accès accompagné accordé : la personne demande son lien de connexion avec cette adresse'))
    },
    onError: (e: Error) => toast.error(e.message),
  })
  const revoke = useMutation({
    mutationFn: api.assistedAccess.revoke,
    onSuccess: (rows) => {
      refresh(rows)
      toast.success(tr('Accès accompagné retiré'))
    },
    onError: (e: Error) => toast.error(e.message),
  })
  const submit = (e: FormEvent) => {
    e.preventDefault()
    grant.mutate()
  }
  const rows = q.data ?? []
  return (
    <Card>
      <CardHeader
        title={tr('Accès accompagné')}
        subtitle={tr('Pour être aidé sur vos données, vous pouvez ouvrir un accès temporaire à une personne de l’assistance : un compte ordinaire de l’organisation, avec le rôle choisi, qui se ferme seul à la fin de la durée. Rien n’est ouvert par défaut ; l’octroi, le retrait et ses actions entrent au journal.')}
      />
      <div className="flex flex-col gap-4 px-5 pb-5">
        <form onSubmit={submit} className="grid gap-3 sm:grid-cols-2">
          <Field label={tr('Nom')}>{(id) => <Input id={id} value={name} onChange={(e) => setName(e.target.value)} required minLength={2} />}</Field>
          <Field label={tr('Courriel')}>{(id) => <Input id={id} type="email" value={email} onChange={(e) => setEmail(e.target.value)} required />}</Field>
          <Field label={tr('Rôle')}>
            {(id) => (
              <Select id={id} value={role} onChange={(e) => setRole(e.target.value as 'reader' | 'contributor')}>
                <option value="reader">{tr('Lecteur')}</option>
                <option value="contributor">{tr('Contributeur')}</option>
              </Select>
            )}
          </Field>
          <Field label={tr('Durée')}>
            {(id) => (
              <Select id={id} value={hours} onChange={(e) => setHours(Number(e.target.value))}>
                {DURATIONS.map((h) => (
                  <option key={h} value={h}>{durationLabel(h)}</option>
                ))}
              </Select>
            )}
          </Field>
          <Button type="submit" className="self-start max-sm:w-full" disabled={grant.isPending}>{tr('Accorder l’accès')}</Button>
        </form>
        {rows.length > 0 && (
          <ul className="m-0 flex list-none flex-col gap-2 p-0">
            {rows.map((a) => (
              <li key={a.membership_id} className="flex flex-wrap items-center gap-2">
                <Badge tone={a.open ? 'swell' : 'neutral'}>{a.open ? tr('Ouvert') : tr('Fermé')}</Badge>
                <span className="font-medium">{a.name}</span>
                <span className="min-w-0 break-all text-muted">{a.email}</span>
                <span className="text-muted">{a.open ? tr('jusqu’au {date}', { date: dateTime(a.until) }) : tr('fermé le {date}', { date: dateTime(a.until) })}</span>
                {a.open && (
                  <Button
                    size="sm"
                    variant="secondary"
                    disabled={revoke.isPending}
                    onClick={async () => {
                      if (await askConfirm(tr('Retirer l’accès accompagné ?'), tr('{name} perd l’accès tout de suite : ses sessions sont fermées.', { name: a.name }), tr('Retirer'))) revoke.mutate(a.membership_id)
                    }}
                  >{tr('Retirer')}</Button>
                )}
              </li>
            ))}
          </ul>
        )}
      </div>
    </Card>
  )
}
