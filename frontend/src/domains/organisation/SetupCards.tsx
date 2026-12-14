import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useState } from 'react'
import { day } from '../../lib/format'
import { api, type PlanSettings, type SponsorSettings, type TermMilestone } from '../../api'
import { Button } from '../../components/ui/Button'
import { Card, CardHeader } from '../../components/ui/Card'
import { EditableText } from '../../components/ui/Editable'
import { Field, Input, Select } from '../../components/ui/Field'
import { toast } from '../../components/ui/toast'
import { useMe } from '../../lib/session'
import { tr } from '../../lib/i18n'

export function PlanCard() {
  const qc = useQueryClient()
  const plan = useQuery({ queryKey: ['roadmap'], queryFn: () => api.roadmap.get() })
  const settings = plan.data?.plan
  const [name, setName] = useState('')
  const [start, setStart] = useState('')
  const [end, setEnd] = useState('')
  useEffect(() => {
    if (settings) {
      setName(settings.name)
      setStart(settings.start)
      setEnd(settings.end)
    }
  }, [settings])
  const save = useMutation({
    mutationFn: (body: { name?: string | null; start?: string | null; end?: string | null }) => api.roadmap.set(body),
    onSuccess: (s) => {
      qc.invalidateQueries({ queryKey: ['roadmap'] })
      toast.success(tr('Plan enregistré : {name}', { name: s.name }))
    },
    onError: (e: Error) => toast.error(e.message),
  })
  return (
    <Card className="lg:col-span-2">
      <CardHeader
        title={tr('Plan pluriannuel')}
        subtitle={tr('Plan de mandat ou plan stratégique : son nom et sa période cadrent Plan pluriannuel.')}
      />
      <form
        className="flex flex-wrap items-end gap-3 px-5 py-4"
        onSubmit={(e) => {
          e.preventDefault()
          save.mutate({ name: name.trim() || null, start: start || null, end: end || null })
        }}
      >
        <Field label={tr('Nom du plan')}>{(id) => <Input id={id} value={name} onChange={(e) => setName(e.target.value)} className="w-72" />}</Field>
        <Field label={tr('Début')}>{(id) => <Input id={id} type="date" value={start} onChange={(e) => setStart(e.target.value)} className="w-40" />}</Field>
        <Field label={tr('Fin')}>{(id) => <Input id={id} type="date" value={end} onChange={(e) => setEnd(e.target.value)} className="w-40" />}</Field>
        <Button type="submit" disabled={save.isPending || !start || !end}>{tr('Enregistrer')}</Button>
        {settings && !settings.default && (
          <Button type="button" variant="ghost" onClick={() => save.mutate({ name: null, start: null, end: null })}>{tr('Revenir au plan par défaut')}</Button>
        )}
        {settings?.default && <span className="text-[length:var(--sl-text-small)] text-muted">{tr('Par défaut : six ans dans le public, quatre dans le privé.')}</span>}
      </form>
      {settings && <TermMilestones settings={settings} />}
    </Card>
  )
}

/** Jalons du mandat ou du plan (lot CN) : sur la frise du plan pluriannuel ; mi-mandat calculé. */
function TermMilestones({ settings }: { settings: PlanSettings }) {
  const qc = useQueryClient()
  const saved = (settings.milestones ?? []).filter((m) => !m.computed)
  const computed = (settings.milestones ?? []).filter((m) => m.computed)
  const [date, setDate] = useState('')
  const [label, setLabel] = useState('')
  const save = useMutation({
    mutationFn: (milestones: TermMilestone[]) => api.roadmap.set({ milestones }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['roadmap'] })
      setDate('')
      setLabel('')
    },
    onError: (e: Error) => toast.error(e.message),
  })
  return (
    <div className="flex flex-col gap-2 border-t border-line px-5 py-4">
      <p className="m-0 font-semibold">{settings.sector === 'private' ? tr('Jalons du plan') : tr('Jalons du mandat')}</p>
      <ul className="m-0 flex list-none flex-col gap-1 p-0">
        {computed.map((m) => (
          <li key={m.date} className="text-muted">{tr('{day} · {label} (calculé)', { day: day(m.date), label: m.label })}</li>
        ))}
        {saved.map((m) => (
          <li key={`${m.date}-${m.label}`} className="flex items-center gap-2">
            <span>
              {day(m.date)} · {m.label}
            </span>
            <Button size="sm" variant="ghost" aria-label={tr('Retirer le jalon {label}', { label: m.label })} onClick={() => save.mutate(saved.filter((x) => x !== m))}>{tr('Retirer')}</Button>
          </li>
        ))}
      </ul>
      <form
        className="flex flex-wrap items-end gap-2"
        onSubmit={(e) => {
          e.preventDefault()
          if (date && label.trim().length >= 2) save.mutate([...saved, { date, label: label.trim() }])
        }}
      >
        <Input type="date" value={date} onChange={(e) => setDate(e.target.value)} aria-label={tr('Date du jalon')} className="w-44" />
        <Input value={label} maxLength={80} onChange={(e) => setLabel(e.target.value)} placeholder={tr('Vote du budget, élections…')} aria-label={tr('Libellé du jalon')} className="w-72" />
        <Button type="submit" variant="secondary" disabled={!date || label.trim().length < 2 || save.isPending}>{tr('Ajouter le jalon')}</Button>
      </form>
    </div>
  )
}

type ProposedStyle = 'registre' | 'pilotage' | 'editorial' | 'tech'

/** Style proposé par l'organisation (0.1.2) : le style par défaut de chacun, qui peut toujours
 *  choisir le sien dans Affichage. */
/** Accord du commanditaire au-delà d'un seuil d'écart à la référence (0.1.2, #164) */
export function SponsorCard() {
  const qc = useQueryClient()
  const query = useQuery({ queryKey: ['sponsor-settings'], queryFn: api.sponsor.settings })
  const [draft, setDraft] = useState<SponsorSettings | null>(null)
  const save = useMutation({
    mutationFn: api.sponsor.setSettings,
    onSuccess: (s) => {
      qc.setQueryData(['sponsor-settings'], s)
      setDraft(null)
      toast.success(tr('Réglage enregistré'))
    },
    onError: (e: Error) => toast.error(e.message),
  })
  const current = draft ?? query.data
  if (!current) return null
  const set = (patch: Partial<SponsorSettings>) => setDraft({ ...current, ...patch })
  return (
    <Card>
      <CardHeader
        title={tr('Accord du commanditaire')}
        subtitle={tr('Un projet lancé qui s’écarte de sa référence au-delà du seuil ouvre de lui-même une demande d’arbitrage à son commanditaire (à défaut, au pilote au-dessus). Le changement reste appliqué. Désactivé par défaut.')}
      />
      <div className="flex flex-col gap-3 px-5 pb-5">
        <label className="flex items-center gap-2">
          <input type="checkbox" className="shrink-0" checked={current.enabled} onChange={(e) => set({ enabled: e.target.checked })} />
          {tr('Demander l’accord du commanditaire')}
        </label>
        <div className="flex flex-wrap items-center gap-2">
          <span>{tr('Au-delà de')}</span>
          <Input type="number" min={1} max={365} className="w-20" aria-label={tr('Jours de recul de la fin ou d’un jalon')} value={current.days} onChange={(e) => set({ days: Number(e.target.value) })} />
          <span>{tr('jours de recul de la fin ou d’un jalon, ou de')}</span>
          <Input type="number" min={1} max={100} className="w-20" aria-label={tr('Hausse du budget prévu, en %')} value={current.budget_pct} onChange={(e) => set({ budget_pct: Number(e.target.value) })} />
          <span>{tr('% de hausse du budget prévu.')}</span>
        </div>
        {draft && (
          <div>
            <Button size="sm" disabled={save.isPending} onClick={() => save.mutate(draft)}>{tr('Enregistrer')}</Button>
          </div>
        )}
      </div>
    </Card>
  )
}

export function StyleCard() {
  const qc = useQueryClient()
  const me = useMe().data
  const save = useMutation({
    mutationFn: (style: ProposedStyle | null) => api.modules.setStyle(style),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['me'], exact: true })
      toast.success(tr('Style proposé enregistré'))
    },
    onError: (e: Error) => toast.error(e.message),
  })
  const current = me?.proposed_style ?? null
  const options: [ProposedStyle | null, string][] = [
    [null, tr('Celui de l’application (Registre)')],
    ['registre', tr('Registre')],
    ['pilotage', tr('Pilotage')],
    ['editorial', tr('Éditorial')],
    ['tech', tr('Tech')],
  ]
  return (
    <Card>
      <CardHeader title={tr('Style proposé')} subtitle={tr('Le style par défaut des personnes de l’organisation ; chacun peut choisir le sien dans Affichage.')} />
      <div className="flex flex-col gap-2 px-5 py-4">
        {me?.demo_organisation && <p className="m-0 text-muted">{tr('Démonstration : chaque visiteur choisit son style dans Affichage.')}</p>}
        {options.map(([value, label]) => (
          <label key={value ?? 'aucun'} className="flex items-center gap-2">
            <input type="radio" name="proposed-style" className="shrink-0" checked={current === value} disabled={me?.demo_organisation || save.isPending} onChange={() => save.mutate(value)} />
            {label}
          </label>
        ))}
      </div>
    </Card>
  )
}

/** Nom de l'organisation (D17, 0.1.20) : une installation ne reste pas « Mon organisation ». */
export function OrganisationCard() {
  const qc = useQueryClient()
  const me = useMe().data
  const save = async (name: string) => {
    if (name.trim().length < 2 || name.trim() === me?.tenant) return
    try {
      await api.setup.renameOrganisation(name.trim())
      qc.invalidateQueries({ queryKey: ['me'] })
      toast.success(tr('Organisation renommée'))
    } catch (e) {
      toast.error((e as Error).message)
    }
  }
  return (
    <Card className="lg:col-span-2">
      <CardHeader title={tr('Organisation')} subtitle={tr('Son nom, tel que chacun le lit dans l’en-tête et les courriels.')} />
      <div className="px-5 py-4">
        <EditableText label={tr('Nom de l’organisation')} value={me?.tenant ?? ''} onSave={(name) => void save(name)} />
      </div>
    </Card>
  )
}

export function SectorCard() {
  const qc = useQueryClient()
  const meta = useQuery({ queryKey: ['meta'], queryFn: api.meta })
  const save = useMutation({
    mutationFn: (v: { sector: 'public' | 'private'; currency?: string }) => api.procurement.setSector(v.sector, v.currency),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['meta'] })
      qc.invalidateQueries({ queryKey: ['me'], exact: true })
      qc.invalidateQueries({ queryKey: ['budget'] })
      qc.invalidateQueries({ queryKey: ['procurement'] })
      toast.success(tr('Type d’organisation enregistré'))
    },
    onError: (e: Error) => toast.error(e.message),
  })
  const sector = meta.data?.sector ?? 'public'
  const currency = meta.data?.currency ?? 'EUR'
  return (
    <Card className="lg:col-span-2">
      <CardHeader title={tr('Type d’organisation')} subtitle={tr('Il fixe le vocabulaire du budget et la nature des montants.')} />
      <div className="flex flex-col gap-2 px-5 py-4">
        <label className="flex items-start gap-2">
          <input type="radio" name="sector" checked={sector === 'public'} onChange={() => save.mutate({ sector: 'public' })} className="mt-1" />
          <span>
            <span className="font-semibold">{tr('Secteur public')}</span>
            <span className="block text-muted">{tr('Collectivité, établissement public : investissement et fonctionnement, montants TTC.')}</span>
          </span>
        </label>
        <label className="flex items-start gap-2">
          <input type="radio" name="sector" checked={sector === 'private'} onChange={() => save.mutate({ sector: 'private' })} className="mt-1" />
          <span>
            <span className="font-semibold">{tr('Secteur privé')}</span>
            <span className="block text-muted">{tr('Entreprise : CAPEX et OPEX, montants HT, filiales et business units, projets clients avec chiffre d’affaires et marge.')}</span>
          </span>
        </label>
        <label className="mt-2 flex flex-wrap items-center gap-2">
          <span>{tr('Devise des montants')}</span>
          <Select value={currency} aria-label={tr('Devise des montants')} onChange={(e) => save.mutate({ sector, currency: e.target.value })} className="w-28">
            {['EUR', 'USD', 'GBP', 'CHF', 'CAD'].map((c) => (
              <option key={c} value={c}>
                {c}
              </option>
            ))}
          </Select>
          <span className="text-muted">{tr('Affichage seulement, sans conversion.')}</span>
        </label>
      </div>
    </Card>
  )
}

/** Seuil d'alerte de surcharge (0.4.2) : 100 % par défaut, un seul pour toute l'organisation. */
export function LoadAlertCard() {
  const qc = useQueryClient()
  const query = useQuery({ queryKey: ['load-alert'], queryFn: api.load.alert })
  const [draft, setDraft] = useState<number | null>(null)
  const save = useMutation({
    mutationFn: api.load.setAlert,
    onSuccess: (s) => {
      qc.setQueryData(['load-alert'], s)
      qc.invalidateQueries({ queryKey: ['load-people'] })
      setDraft(null)
      toast.success(tr('Réglage enregistré'))
    },
    onError: (e: Error) => toast.error(e.message),
  })
  if (!query.data) return null
  const value = draft ?? query.data.load_alert_pct
  return (
    <Card>
      <CardHeader title={tr('Alerte de surcharge')} subtitle={tr('Une personne dont la charge d’une semaine dépasse ce pourcentage de sa capacité est signalée dans Équipes › Par personne. 100 % par défaut.')} />
      <div className="flex flex-wrap items-center gap-2 px-5 pb-5">
        <span>{tr('Au-delà de')}</span>
        <Input type="number" min={50} max={200} step={5} className="w-20" aria-label={tr('Seuil d’alerte de surcharge, en %')} value={value} onChange={(e) => setDraft(Number(e.target.value))} />
        <span>{tr('% de la capacité de la semaine.')}</span>
        {draft !== null && (
          <Button size="sm" disabled={save.isPending || draft < 50 || draft > 200} onClick={() => save.mutate(draft)}>
            {tr('Enregistrer')}
          </Button>
        )}
      </div>
    </Card>
  )
}

/** Contrôle des crédits à la commande (0.5.0, lot 3, maquette validée le 27/11) : avertir par défaut. */
export function CreditControlCard() {
  const qc = useQueryClient()
  const query = useQuery({ queryKey: ['credit-control'], queryFn: api.budget.creditControl })
  const save = useMutation({
    mutationFn: api.budget.setCreditControl,
    onSuccess: (s) => {
      qc.setQueryData(['credit-control'], s)
      qc.invalidateQueries({ queryKey: ['budget'] })
      toast.success(tr('Réglage enregistré'))
    },
    onError: (e: Error) => toast.error(e.message),
  })
  if (!query.data?.available) return null
  const modes = [
    ['off', tr('Aucun'), tr('le disponible reste lisible, aucun message')],
    ['warn', tr('Avertir (par défaut)'), tr('la commande qui dépasse est enregistrée, avec un message')],
    ['block', tr('Bloquer'), tr('la commande qui dépasse est refusée ; personne ne peut passer outre')],
  ] as const
  return (
    <Card className="lg:col-span-2">
      <div className="px-5 py-4">
      <fieldset className="m-0 flex min-w-0 flex-col gap-2 border-0 p-0">
        <legend className="mb-1 p-0 font-semibold">{tr('Contrôle des crédits à la commande')}</legend>
        {modes.map(([mode, label, hint]) => (
          <label key={mode} className="flex items-baseline gap-2.5">
            <input type="radio" name="credit-control" checked={query.data?.mode === mode} onChange={() => !save.isPending && save.mutate(mode)} />
            <span>
              <span className="font-semibold">{label}</span> <span className="text-[length:var(--sl-text-small)] text-muted">— {hint}</span>
            </span>
          </label>
        ))}
      </fieldset>
      </div>
    </Card>
  )
}
