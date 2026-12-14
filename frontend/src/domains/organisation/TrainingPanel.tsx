import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'

import { api, type TrainingLink, type TrainingProfile, type TrainingState } from '../../api'
import { tr } from '../../lib/i18n'
import { Badge } from '../../components/ui/Badge'
import { Button } from '../../components/ui/Button'
import { askConfirm } from '../../components/ui/confirm'
import { Card, CardHeader } from '../../components/ui/Card'
import { Input, Select } from '../../components/ui/Field'
import { toast } from '../../components/ui/toast'

const key = ['training']
const PROFILES: TrainingProfile[] = ['reader', 'contributor', 'manager']
const profileLabel: Record<TrainingProfile, string> = { reader: tr('Lecteur'), contributor: tr('Contributeur'), manager: tr('Responsable') }

/**
 * Formation (0.3.1, E39) : plusieurs comptes de stagiaires par profil pour une session. Les liens
 * de connexion ne s'affichent qu'une fois, à la création ou à la réinitialisation ; la fin de la
 * session efface les comptes avec leurs données personnelles.
 */
export function TrainingPanel() {
  const qc = useQueryClient()
  const query = useQuery({ queryKey: key, queryFn: api.training.list, retry: false })
  const [name, setName] = useState('')
  const [counts, setCounts] = useState<Record<TrainingProfile, number>>({ reader: 0, contributor: 4, manager: 2 })
  const [links, setLinks] = useState<TrainingLink[]>([])
  // Projet d’entraînement : exigé dès qu’un stagiaire écrit (vérification 0.3.1)
  const projects = useQuery({ queryKey: ['projects'], queryFn: api.projects })
  const [projectId, setProjectId] = useState('')
  const done = (s: TrainingState) => {
    qc.setQueryData(key, s)
    if (s.links.length) setLinks(s.links)
  }
  const onError = (e: Error) => toast.error(e.message)
  const create = useMutation({
    mutationFn: () => api.training.create({ session_name: name.trim(), groups: PROFILES.filter((p) => counts[p] > 0).map((p) => ({ role: p, count: counts[p] })), project_id: projectId || null }),
    onSuccess: (s) => {
      done(s)
      setName('')
      toast.success(tr('Comptes créés : remettez à chacun son lien de connexion'))
    },
    onError,
  })
  const reset = useMutation({ mutationFn: api.training.reset, onSuccess: done, onError })
  const remove = useMutation({ mutationFn: api.training.remove, onSuccess: (s) => { done(s); setLinks([]) }, onError })
  const close = useMutation({ mutationFn: api.training.close, onSuccess: (s) => { done(s); setLinks([]) }, onError })
  const sessions = query.data?.sessions ?? []
  const total = PROFILES.reduce((n, p) => n + counts[p], 0)
  const writes = counts.contributor + counts.manager > 0
  const ready = name.trim().length >= 2 && total > 0 && (!writes || projectId !== '')
  const submit = (e: FormEvent) => {
    e.preventDefault()
    if (ready) create.mutate()
  }
  const copy = async (text: string) => {
    try {
      await navigator.clipboard.writeText(text)
      toast.success(tr('Copié'))
    } catch {
      toast.error(tr('Copie impossible : sélectionnez le lien'))
    }
  }
  return (
    <Card>
      <CardHeader title={tr('Formation')} subtitle={tr('Des comptes de stagiaires par profil, pour une session ; effacés avec leurs données à la fin.')} />
      <form onSubmit={submit} className="flex flex-col gap-3 border-b border-line px-5 py-4">
        <Input aria-label={tr('Nom de la session')} placeholder={tr('Nom de la session (par exemple : Prise en main, 12 décembre)')} value={name} onChange={(e) => setName(e.target.value)} />
        <div className="flex flex-wrap gap-4">
          {PROFILES.map((p) => (
            <label key={p} className="flex items-center gap-2">
              {profileLabel[p]}
              <Input aria-label={tr('Nombre de comptes {profil}', { profil: profileLabel[p] })} type="number" min={0} max={60} value={counts[p]} onChange={(e) => setCounts({ ...counts, [p]: Math.max(0, Math.min(60, Number(e.target.value) || 0)) })} className="w-20" />
            </label>
          ))}
        </div>
        <Select aria-label={tr('Projet d’entraînement')} value={projectId} onChange={(e) => setProjectId(e.target.value)} className="w-auto">
          <option value="">{writes ? tr('Choisissez un projet d’entraînement…') : tr('Toute l’organisation, en lecture')}</option>
          {(projects.data ?? []).map((p) => (
            <option key={p.id} value={p.id}>{p.name}</option>
          ))}
        </Select>
        {writes && <p className="m-0 text-[length:var(--sl-text-small)] text-muted">{tr('Les contributeurs et responsables n’écrivent que dans ce projet.')}</p>}
        <div>
          <Button type="submit" variant="primary" disabled={create.isPending || !ready}>{tr('Créer {n} comptes', { n: total })}</Button>
        </div>
      </form>
      {links.length > 0 && (
        <div className="flex flex-col gap-2 border-b border-line bg-sunken px-5 py-4">
          <p className="m-0 font-semibold">{tr('Liens de connexion : à remettre maintenant, ils ne s’affichent qu’une fois')}</p>
          <ul className="m-0 flex list-none flex-col gap-1 p-0">
            {links.map((l) => (
              <li key={l.account_id} className="flex flex-wrap items-center gap-2">
                <span className="min-w-[12rem]">{l.name}</span>
                <Button size="sm" variant="secondary" onClick={() => void copy(l.link)}>{tr('Copier le lien')}</Button>
              </li>
            ))}
          </ul>
          <div>
            <Button size="sm" variant="ghost" onClick={() => setLinks([])}>{tr('J’ai remis les liens')}</Button>
          </div>
        </div>
      )}
      {sessions.length === 0 && <p className="m-0 px-5 py-4 text-muted">{tr('Aucune session de formation.')}</p>}
      {sessions.map((s) => (
        <section key={s.name} className="border-b border-line last:border-b-0">
          <div className="flex flex-wrap items-center gap-2 px-5 py-3">
            <span className="font-semibold">{s.name}</span>
            <Badge>{s.accounts.length > 1 ? tr('{n} comptes', { n: s.accounts.length }) : tr('1 compte')}</Badge>
            <Button
              size="sm"
              variant="ghost"
              className="ml-auto"
              onClick={async () => (await askConfirm(tr('Terminer la session « {name} » ?', { name: s.name }), tr('Tous ses comptes sont effacés avec leurs données personnelles. Cela ne se défait pas.'), tr('Effacer les comptes'))) && close.mutate(s.name)}
            >
              {tr('Terminer la session')}
            </Button>
          </div>
          <ul className="m-0 flex list-none flex-col p-0">
            {s.accounts.map((a) => (
              <li key={a.id} className="flex flex-wrap items-center gap-2 px-5 py-1.5">
                <span className="min-w-0 flex-1 truncate">{a.name}</span>
                <Badge tone="accent">{profileLabel[a.role]}</Badge>
                <Button size="sm" variant="ghost" disabled={reset.isPending} onClick={async () => (await askConfirm(tr('Réinitialiser « {name} » ?', { name: a.name }), tr('Ses sessions ouvertes sont fermées, sa prise en main repart de zéro et un nouveau lien de connexion est remis.'), tr('Réinitialiser'))) && reset.mutate(a.id)}>{tr('Réinitialiser')}</Button>
                <Button size="sm" variant="ghost" onClick={async () => (await askConfirm(tr('Effacer « {name} » ?', { name: a.name }), tr('Le compte est effacé avec ses données personnelles.'), tr('Effacer'))) && remove.mutate(a.id)}>{tr('Effacer')}</Button>
              </li>
            ))}
          </ul>
        </section>
      ))}
    </Card>
  )
}
