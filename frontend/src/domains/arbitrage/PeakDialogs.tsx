import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'

import { api, type PeakAction, type PeakBoost, type PeakExtra, type PeakProject, type PeakView } from '../../api'
import { Combobox } from '../../components/ui/Combobox'
import { Field, Input, Select } from '../../components/ui/Field'
import { FormGrid, FormShell } from '../../components/ui/FormShell'
import type { Issue } from '../../lib/apiError'
import { formatCode } from '../../lib/codes'
import { euros } from '../../lib/format'
import { locale, tr } from '../../lib/i18n'
import { peakCandidate } from '../../lib/lineup'


export function SuspendDialog({ project, onDone, onClose }: { project: PeakProject | null; onDone: (a: PeakAction) => void; onClose: () => void }) {
  const [until, setUntil] = useState('')
  return (
    <FormShell
      variant="center"
      open={Boolean(project)}
      onClose={onClose}
      title={tr('Suspendre')}
      description={project ? tr('« {name} » ne consomme plus de capacité jusqu\'à sa reprise.', { name: project.name }) : undefined}
      onSubmit={async () => onDone({ action: 'suspend', until: until || null })}
      submitLabel={tr('Suspendre dans le scénario')}
    >
      <Field name="until" label={tr('Reprise prévue')} hint={tr('Vide : suspendu sans date de reprise')}>
        {(id, hint, invalid) => <Input id={id} aria-describedby={hint} aria-invalid={invalid} type="date" value={until} onChange={(e) => setUntil(e.target.value)} />}
      </Field>
    </FormShell>
  )
}

/** Renfort propre au scénario : des jours en plus pour une équipe, quelques mois, chiffré si l'on veut */
export function BoostDialog({ view, open, onClose, onAdd }: { view: PeakView; open: boolean; onClose: () => void; onAdd: (b: PeakBoost) => void }) {
  const [form, setForm] = useState({ team_id: view.teams.find((t) => !t.aggregate)?.id ?? '', days: 20, months: 3, start: view.months[1]?.slice(0, 7) ?? '', rate: '', label: '' })
  const set = (patch: Partial<typeof form>) => setForm((f) => ({ ...f, ...patch }))
  const team = view.teams.find((t) => t.id === form.team_id)
  const rate = form.rate === '' ? null : Number(form.rate)
  const validate = (): Issue[] => [
    ...(!form.team_id ? [{ field: 'team_id', text: tr('L\'équipe renforcée est à choisir') }] : []),
    ...(form.days <= 0 ? [{ field: 'days', text: tr('Le renfort est à renseigner (un jour par mois au moins)') }] : []),
    ...(!form.start ? [{ field: 'start', text: tr('Le mois de début est à renseigner') }] : []),
  ]
  return (
    <FormShell
      variant="center"
      open={open}
      onClose={onClose}
      title={tr('Ajouter un renfort')}
      description={tr('Des jours en plus pour une équipe, le temps de passer un cap : prestataire, intérim, prêt d\'une autre équipe. Il ne vaut que pour ce scénario.')}
      validate={validate}
      onSubmit={async () =>
        onAdd({
          key: Math.random().toString(36).slice(2, 9),
          team_id: form.team_id,
          start: `${form.start}-01`,
          months: form.months,
          days_per_month: form.days,
          daily_rate: rate,
          label: form.label.trim() || null,
        })
      }
      submitLabel={tr('Ajouter au scénario')}
    >
      <FormGrid>
        <Field name="team_id" label={tr('Équipe renforcée')} hint={team ? tr('Aujourd’hui : {round} jours par mois pour les projets', { round: Math.round(team.capacity) }) : undefined}>
          {(id, hint, invalid) => (
            <Combobox id={id} aria-describedby={hint} aria-invalid={invalid} aria-label={tr('Équipe renforcée')} value={form.team_id} onChange={(v) => set({ team_id: v })} options={view.teams.filter((t) => !t.aggregate).map((t) => ({ id: t.id, label: t.name }))} recentKey="team" />
          )}
        </Field>
        <Field name="days" label={tr('Renfort (jours par mois)')}>{(id, hint, invalid) => <Input id={id} aria-describedby={hint} aria-invalid={invalid} type="number" min={1} value={form.days} onChange={(e) => set({ days: Number(e.target.value) })} />}</Field>
        <Field name="start" label={tr('À partir de')}>{(id, hint, invalid) => <Input id={id} aria-describedby={hint} aria-invalid={invalid} type="month" value={form.start} onChange={(e) => set({ start: e.target.value })} />}</Field>
        <Field name="months" label={tr('Durée (mois)')}>{(id, hint, invalid) => <Input id={id} aria-describedby={hint} aria-invalid={invalid} type="number" min={1} max={24} value={form.months} onChange={(e) => set({ months: Number(e.target.value) })} />}</Field>
        <Field name="rate" label={tr('Taux journalier (€, facultatif)')} hint={rate ? tr('Coût : {toLocaleString} €', { toLocaleString: (rate * form.days * form.months).toLocaleString(locale()) }) : tr('Pour chiffrer le renfort')}>
          {(id, hint, invalid) => <Input id={id} aria-describedby={hint} aria-invalid={invalid} type="number" min={0} value={form.rate} onChange={(e) => set({ rate: e.target.value })} />}
        </Field>
        <Field name="label" label={tr('Libellé (facultatif)')}>{(id, hint, invalid) => <Input id={id} aria-describedby={hint} aria-invalid={invalid} placeholder={tr('Renfort prestataire, marché 2025-014')} value={form.label} maxLength={120} onChange={(e) => set({ label: e.target.value })} />}</Field>
      </FormGrid>
    </FormShell>
  )
}

export function InsertDialog({ view, open, onClose, onAdd, replaces }: { view: PeakView; open: boolean; onClose: () => void; onAdd: (e: PeakExtra) => void; replaces?: PeakProject | null }) {
  const [form, setForm] = useState({ name: '', team_id: view.teams.find((t) => !t.aggregate)?.id ?? '', days: 20, months: 6, start: replaces ? '' : (view.months[1]?.slice(0, 7) ?? ''), rank: replaces?.rank ?? 1, budget: '' })
  const set = (patch: Partial<typeof form>) => setForm((f) => ({ ...f, ...patch }))
  const team = view.teams.find((t) => t.id === form.team_id)
  const validate = (): Issue[] => [
    ...(form.name.trim().length < 2 ? [{ field: 'name', text: tr('Le nom est à renseigner (deux caractères au moins)') }] : []),
    ...(!form.team_id ? [{ field: 'team_id', text: tr('L\'équipe est à choisir') }] : []),
  ]
  return (
    <FormShell
      variant="center"
      open={open}
      onClose={onClose}
      title={replaces ? tr('Remplacer « {name} » par un projet saisi', { name: replaces.name }) : tr('Insérer un projet')}
      description={replaces ? tr('Le projet est arrêté dans ce scénario seulement ; celui-ci prend sa place, à son rang.') : tr('Un projet hypothétique, pour mesurer ce qu\'il coûterait aux autres avant de l\'engager.')}
      validate={validate}
      onSubmit={async () =>
        onAdd({
          key: Math.random().toString(36).slice(2, 9),
          name: form.name.trim(),
          team_id: form.team_id,
          days_per_month: form.days,
          months: form.months,
          start: form.start ? `${form.start}-01` : null,
          rank: form.rank,
          budget: form.budget === '' ? null : Number(form.budget),
          ...(replaces ? { replaces: replaces.id } : {}),
        })
      }
      submitLabel={tr('Insérer dans le scénario')}
    >
      <Field name="name" label={tr('Nom')} required>{(id, hint, invalid) => <Input id={id} aria-describedby={hint} aria-invalid={invalid} aria-required value={form.name} onChange={(e) => set({ name: e.target.value })} />}</Field>
      <FormGrid>
        <Field name="team_id" label={tr('Équipe')} hint={team ? tr('Capacité : {round} jours par mois', { round: Math.round(team.capacity) }) : undefined}>
          {(id, hint, invalid) => (
            <Combobox id={id} aria-describedby={hint} aria-invalid={invalid} aria-label={tr('Équipe')} value={form.team_id} onChange={(v) => set({ team_id: v })} options={view.teams.filter((t) => !t.aggregate).map((t) => ({ id: t.id, label: t.name }))} recentKey="team" />
          )}
        </Field>
        <Field name="days" label={tr('Charge (jours par mois)')}>
          {(id, hint, invalid) => <Input id={id} aria-describedby={hint} aria-invalid={invalid} type="number" min={1} value={form.days} onChange={(e) => set({ days: Number(e.target.value) })} />}
        </Field>
        <Field name="months" label={tr('Durée (mois)')}>
          {(id, hint, invalid) => <Input id={id} aria-describedby={hint} aria-invalid={invalid} type="number" min={1} max={36} value={form.months} onChange={(e) => set({ months: Number(e.target.value) })} />}
        </Field>
        <Field name="start" label={tr('Début souhaité')}>
          {(id, hint, invalid) => <Input id={id} aria-describedby={hint} aria-invalid={invalid} type="month" value={form.start} onChange={(e) => set({ start: e.target.value })} />}
        </Field>
        <Field name="rank" label={tr('Rang')} hint={tr('1 : devant tout le portefeuille ; {v} : en dernier', { v: view.projects.length + 1 })}>
          {(id, hint, invalid) => (
            <Input id={id} aria-describedby={hint} aria-invalid={invalid} type="number" min={1} max={view.projects.length + 1} value={form.rank} onChange={(e) => set({ rank: Number(e.target.value) })} />
          )}
        </Field>
        {/* Budget estimé (0.5.1, P14) : seulement pour qui voit les montants de la vue */}
        {view.budget !== null && (
          <Field name="budget" label={tr('Budget estimé (facultatif)')} hint={tr('Vide : la demande pèse sur la charge seule.')}>
            {(id, hint, invalid) => <Input id={id} aria-describedby={hint} aria-invalid={invalid} type="number" min={0} step="1000" value={form.budget} onChange={(e) => set({ budget: e.target.value })} />}
          </Field>
        )}
      </FormGrid>
    </FormShell>
  )
}

/**
 * « Remplacer par… » (0.5.2, lot 2) : le projet est arrêté dans ce scénario seulement, une demande
 * (ou un projet saisi à la main) prend sa place, à son rang, sur la capacité libérée. Un seul geste
 * au scénario, défait en un geste.
 */
function ReplaceDialog({ project, onClose, onReplace, onManual }: { project: PeakProject | null; onClose: () => void; onReplace: (e: PeakExtra) => void; onManual: () => void }) {
  const requests = useQuery({ queryKey: ['requests'], queryFn: api.requests.list, enabled: Boolean(project), staleTime: 30_000 })
  const [picked, setPicked] = useState('')
  const open = requests.data?.filter((r) => !r.project_id && !['accepted', 'rejected', 'withdrawn'].includes(r.status)) ?? []
  if (!project) return null
  const validate = (): Issue[] => (picked ? [] : [{ field: 'picked', text: tr('La demande ou le projet à mettre à sa place est à choisir') }])
  const submit = async () => {
    if (picked === 'manual') return onManual()
    const extra = peakCandidate(await api.requests.get(picked), project.rank)
    if (!extra) throw new Error(tr('Estimation incomplète : équipe, charge et durée sont nécessaires'))
    onReplace({ ...extra, key: `R-${extra.key}`, start: null, replaces: project.id })
  }
  return (
    <FormShell
      variant="center"
      onClose={onClose}
      title={tr('Remplacer « {name} »', { name: project.name })}
      description={tr('Le projet est arrêté dans ce scénario seulement ; la demande prend sa place, à son rang, dès que la capacité se libère. Rien ne change hors du scénario tant qu’il n’est pas validé.')}
      validate={validate}
      onSubmit={submit}
      submitLabel={tr('Remplacer le projet')}
    >
      <Field name="picked" label={tr('Remplacer « {name} » par', { name: project.name })}>
        {(id, hint, invalid) => (
          <Select id={id} aria-describedby={hint} aria-invalid={invalid} value={picked} onChange={(e) => setPicked(e.target.value)}>
            <option value="">{requests.isPending ? tr('Chargement…') : tr('Choisir une demande…')}</option>
            {open.map((r) => (
              <option key={r.id} value={r.id}>
                {r.estimate_budget ? tr('{code} · {title} (demande, {amount} estimés)', { code: formatCode('request', r.number) ?? '', title: r.title, amount: euros(r.estimate_budget) }) : tr('{code} · {title} (demande)', { code: formatCode('request', r.number) ?? '', title: r.title })}
              </option>
            ))}
            <option value="manual">{tr('Autre projet, saisi à la main…')}</option>
          </Select>
        )}
      </Field>
      {requests.isError && <p className="m-0 text-[length:var(--sl-text-small)] text-muted">{tr('Les demandes ne se lisent pas : saisissez le projet à la main.')}</p>}
      {requests.isSuccess && !open.length && <p className="m-0 text-[length:var(--sl-text-small)] text-muted">{tr('Aucune demande ouverte : saisissez le projet à la main.')}</p>}
    </FormShell>
  )
}

/** « Remplacer par… » : une demande ouverte, ou un projet saisi à la main, à la place du projet. */
export function ReplaceFlow({ view, project, onClose, onAdd }: { view: PeakView; project: PeakProject | null; onClose: () => void; onAdd: (e: PeakExtra) => void }) {
  const [byHand, setByHand] = useState<PeakProject | null>(null)
  return (
    <>
      <ReplaceDialog
        project={project}
        onClose={onClose}
        onReplace={(e) => {
          onAdd(e)
          onClose()
        }}
        onManual={() => {
          setByHand(project)
          onClose()
        }}
      />
      {byHand && (
        <InsertDialog
          view={view}
          open
          replaces={byHand}
          onClose={() => setByHand(null)}
          onAdd={(e) => {
            onAdd(e)
            setByHand(null)
          }}
        />
      )}
    </>
  )
}
