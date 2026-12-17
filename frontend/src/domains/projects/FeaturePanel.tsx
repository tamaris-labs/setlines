/**
 * Panneau d'une feature (0.6.7, maquette validée § 12.38) : « Nouvelle feature » ou « Modifier la
 * feature », en panneau latéral. Intitulé, bénéfice attendu, itération visée, responsable,
 * catalyseur avec son aide, puis les stories rattachées (équipes que la personne voit) et la
 * description sous « Détailler ». On ne relie pas les stories d'ici : on choisit la feature depuis
 * la fiche de la story. Offre Pro (0.6.8) : les quatre notes de priorité, de 1 à 10, quand la
 * licence ouvre la priorité (la route de priorité répond, sinon les champs n'apparaissent pas).
 */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'

import type { ProjectDetail } from '../../api'
import { agileApi, type ContentOut, type FeatureIn, type FeatureOut, type PriorityNotes } from '../../api/agile'
import { organisationApi } from '../../api/organisation'
import { askConfirm } from '../../components/ui/confirm'
import { Detail } from '../../components/ui/Detail'
import { Checkbox, Field, Input, Select, Textarea } from '../../components/ui/Field'
import { FormShell } from '../../components/ui/FormShell'
import { toast } from '../../components/ui/toast'
import { notifyError } from '../../lib/apiError'
import { crewPeople } from '../../lib/crew'
import { day } from '../../lib/format'
import { tr } from '../../lib/i18n'
import { priorityLabel, storiesLabel } from '../../lib/increment'
import { CodeMark } from '../../components/ui/CodeMark'

const STATUS: Record<string, string> = { todo: 'À faire', doing: 'En cours', done: 'Terminée' }
const NOTES: { key: keyof PriorityNotes; label: string }[] = [
  { key: 'value', label: 'Valeur' },
  { key: 'urgency', label: 'Urgence' },
  { key: 'risk_reduction', label: 'Réduction du risque' },
  { key: 'size', label: 'Taille' },
]
const SCALE = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10]

export function FeaturePanel({
  programme: p,
  content: c,
  feature: f,
  onSaved,
  onClose,
}: {
  programme: ProjectDetail
  content: ContentOut
  feature: FeatureOut | null
  onSaved: (out: ContentOut) => void
  onClose: () => void
}) {
  const edit = c.can_edit
  const [form, setForm] = useState<FeatureIn>({
    name: f?.name ?? '',
    benefit: f?.benefit ?? '',
    enabler: f?.enabler ?? false,
    reason: f?.reason ?? '',
    iteration: f?.iteration ?? null,
    owner_id: f?.owner_id ?? null,
    description: f?.description ?? '',
  })
  const set = (patch: Partial<FeatureIn>) => setForm((x) => ({ ...x, ...patch }))
  const qc = useQueryClient()
  const priorityKey = ['scale-priority', p.id, c.increment_id]
  const priority = useQuery({ queryKey: priorityKey, queryFn: () => agileApi.scale.priority(p.id, c.increment_id), retry: false })
  const notesOpen = Boolean(priority.data)
  const [notes, setNotes] = useState<PriorityNotes>({ value: f?.value ?? null, urgency: f?.urgency ?? null, risk_reduction: f?.risk_reduction ?? null, size: f?.size ?? null })
  const detail = useQuery({ queryKey: ['feature', f?.id], queryFn: () => agileApi.scale.feature(f!.id), enabled: Boolean(f) })
  const crew = useQuery({ queryKey: ['crew', p.id], queryFn: () => organisationApi.crew.get(p.id), enabled: edit })
  const people = crewPeople(crew.data?.members ?? [])
  if (f?.owner_id && !people.some((x) => x.id === f.owner_id)) people.push({ id: f.owner_id, name: f.owner ?? '…' })
  const done = (out: ContentOut) => {
    onSaved(out)
    onClose()
  }
  const body = (): FeatureIn => ({
    ...form,
    name: form.name.trim(),
    benefit: form.benefit?.trim() || null,
    reason: form.enabler ? form.reason?.trim() || null : null,
    description: form.description?.trim() || null,
  })
  const save = useMutation({
    mutationFn: async () => {
      if (!f) {
        const before = new Set(c.features.map((x) => x.id))
        const out = await agileApi.scale.createFeature(p.id, { ...body(), increment_id: c.increment_id })
        const made = out.features.find((x) => !before.has(x.id))
        const noted = notesOpen && made && NOTES.some((n) => notes[n.key] !== null)
        if (!noted) return out
        try {
          return await agileApi.scale.patchFeature(made.id, notes)
        } catch {
          // La feature existe : on ferme plutôt que de laisser recréer un doublon
          toast.error(tr('Feature créée, mais ses notes n’ont pas été enregistrées : rouvrez-la pour les saisir.'))
          return out
        }
      }
      return agileApi.scale.patchFeature(f.id, notesOpen ? { ...body(), ...notes } : body())
    },
    onSuccess: (out) => {
      if (notesOpen) qc.invalidateQueries({ queryKey: priorityKey })
      toast.success(f ? tr('Feature enregistrée') : tr('Feature créée'))
      done(out)
    },
  })
  const remove = useMutation({
    mutationFn: () => agileApi.scale.deleteFeature(f!.id),
    onSuccess: (out) => {
      toast.success(tr('Feature supprimée'))
      done(out)
    },
  })
  const title = !f ? tr('Nouvelle feature') : edit ? tr('Modifier la feature') : f.name
  const stories = detail.data?.stories ?? []
  return (
    <FormShell
      variant="side"
      open
      onClose={onClose}
      title={title}
      readOnly={!edit}
      validate={() => (form.name.trim().length >= 3 ? [] : [{ field: 'name', text: tr('L’intitulé est à renseigner (trois caractères au moins)') }])}
      onSubmit={() => save.mutateAsync()}
      onDone={() => {}}
      pending={remove.isPending}
      submitLabel={edit ? (f ? tr('Enregistrer la feature') : tr('Créer la feature')) : undefined}
      danger={
        edit && f
          ? {
              label: tr('Supprimer la feature'),
              onClick: async () => {
                if (await askConfirm(tr('Supprimer la feature « {name} » ?', { name: f.name }), tr('Ses stories restent dans le backlog de leur équipe, sans feature.'), tr('Supprimer'))) remove.mutateAsync().catch(notifyError)
              },
            }
          : undefined
      }
    >
          <Field name="name" label={tr('Intitulé')} hint={edit ? tr('3 caractères au moins') : undefined} required>
            {(id, hintId, invalid) => <Input id={id} aria-describedby={hintId} aria-invalid={invalid} aria-required maxLength={200} value={form.name} disabled={!edit} onChange={(e) => set({ name: e.target.value })} />}
          </Field>
          <Field name="benefit" label={tr('Bénéfice attendu')}>
            {(id) => <Textarea id={id} rows={2} maxLength={2000} value={form.benefit ?? ''} disabled={!edit} onChange={(e) => set({ benefit: e.target.value })} />}
          </Field>
          <div className="grid gap-3 sm:grid-cols-2">
            <Field label={tr('Itération visée')}>
              {(id) => (
                <Select id={id} value={form.iteration ?? ''} disabled={!edit} onChange={(e) => set({ iteration: e.target.value ? Number(e.target.value) : null })}>
                  <option value="">{tr('Pas encore')}</option>
                  {c.iterations.map((it) => (
                    <option key={it.number} value={it.number}>
                      {tr('Itération {n} · jusqu’au {date}', { n: it.number, date: day(it.end, false) })}
                    </option>
                  ))}
                </Select>
              )}
            </Field>
            <Field label={tr('Responsable')}>
              {(id) =>
                edit ? (
                  <Select id={id} value={form.owner_id ?? ''} onChange={(e) => set({ owner_id: e.target.value || null })}>
                    <option value="">{tr('Personne')}</option>
                    {people.map((x) => (
                      <option key={x.id} value={x.id}>
                        {x.name}
                      </option>
                    ))}
                  </Select>
                ) : (
                  <Input id={id} disabled value={f?.owner ?? '—'} />
                )
              }
            </Field>
          </div>
          {notesOpen && (
            <fieldset className="m-0 flex flex-col gap-2 border-0 p-0">
              <legend className="mb-1 font-medium">
                {tr('Priorité')} <span className="font-normal text-muted">{`· ${tr('offre Pro')} · ${priorityLabel(f?.priority)}`}</span>
              </legend>
              <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                {NOTES.map((n) => (
                  <Field key={n.key} label={tr(n.label)}>
                    {(id) => (
                      <Select id={id} value={notes[n.key] ?? ''} disabled={!edit} onChange={(e) => setNotes((x) => ({ ...x, [n.key]: e.target.value ? Number(e.target.value) : null }))}>
                        <option value="">—</option>
                        {SCALE.map((v) => (
                          <option key={v} value={v}>
                            {v}
                          </option>
                        ))}
                      </Select>
                    )}
                  </Field>
                ))}
              </div>
              <span className="text-[length:var(--sl-text-small)] text-muted">{tr('Priorité = (valeur + urgence + réduction du risque) ÷ taille. Elle éclaire la décision sans rien réordonner.')}</span>
            </fieldset>
          )}
          <Checkbox
            name="enabler"
            label={tr('Catalyseur')}
            hint={tr('Travail technique sans valeur directe pour l’usager : architecture, sécurité, exploitation, dette.')}
            checked={Boolean(form.enabler)}
            disabled={!edit}
            onChange={(enabler) => set({ enabler })}
          />
          {form.enabler && (
            <Field label={tr('Motif')} hint={tr('Par exemple : sécurité, exploitation, dette.')}>
              {(id, hint) => <Input id={id} aria-describedby={hint} maxLength={60} value={form.reason ?? ''} disabled={!edit} onChange={(e) => set({ reason: e.target.value })} />}
            </Field>
          )}
          {f && (
            <section className="flex flex-col gap-2">
              <h3 className="m-0 text-[length:var(--sl-text-small)] font-semibold">
                {tr('Stories rattachées · {n} terminées', { n: storiesLabel(f) })} <span className="font-normal text-muted">{tr('(équipes que vous voyez)')}</span>
              </h3>
              {detail.isPending ? (
                <p className="m-0 text-muted">{tr('Chargement…')}</p>
              ) : stories.length === 0 ? (
                <p className="m-0 text-muted">{tr('Aucune story rattachée pour l’instant.')}</p>
              ) : (
                <ul className="m-0 flex list-none flex-col p-0">
                  {stories.map((s) => (
                    <li key={s.id} className="flex justify-between gap-2 border-b border-line py-1.5">
                      <span>
                        <CodeMark code={s.code} />{s.title}
                        <span className="block text-[length:var(--sl-text-min)] text-muted">{s.team}</span>
                      </span>
                      <span className="text-muted">{tr(STATUS[s.status])}</span>
                    </li>
                  ))}
                </ul>
              )}
              <p className="m-0 text-[length:var(--sl-text-small)] text-muted">{tr('Les stories restent dans le backlog de leur équipe ; on choisit la feature depuis la fiche de la story.')}</p>
            </section>
          )}
          <Detail>
            <Field label={tr('Description')}>
              {(id) => <Textarea id={id} rows={3} maxLength={10000} value={form.description ?? ''} disabled={!edit} onChange={(e) => set({ description: e.target.value })} />}
            </Field>
          </Detail>
    </FormShell>
  )
}
