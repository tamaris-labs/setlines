import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState, type FormEvent, type ReactNode } from 'react'
import { LabelChip, LabelDialog, IconPicker, labelsQuery } from '../../components/Marks'
import { askConfirm } from '../../components/ui/confirm'
import { api, type Labels, type LabelTone, type ProposedSetupItem, type Setup, type SetupItem, type SetupKind, type EntityKind, type CapacitySource } from '../../api'
import { aiStatusQuery } from '../../components/AssistantPanel'
import { Badge } from '../../components/ui/Badge'
import { Button } from '../../components/ui/Button'
import { useMobile } from '../../lib/breakpoint'
import { Card, CardHeader } from '../../components/ui/Card'
import { CodeMark } from '../../components/ui/CodeMark'
import { EditableNumber, EditableSelect, EditableText } from '../../components/ui/Editable'
import { Field, Input, Select, Textarea } from '../../components/ui/Field'
import { toast } from '../../components/ui/toast'
import { useMe } from '../../lib/session'
import { gestionOn, sizeOf, useHidden } from '../../lib/modules'
import { tr } from '../../lib/i18n'
import { OrganisationCard, SectorCard, StyleCard } from './SetupCards'

const sections: { kind: SetupKind; title: string; subtitle: string; placeholder: string }[] = [
  { kind: 'org_units', title: tr('Directions et services'), subtitle: tr('L’organisation : elle porte les portefeuilles et les équipes.'), placeholder: tr('Direction des mobilités') },
  { kind: 'portfolios', title: tr('Portefeuilles'), subtitle: tr('Les ensembles de projets pilotés et arbitrés ensemble.'), placeholder: tr('Mobilités 2027') },
  { kind: 'teams', title: tr('Équipes et capacités'), subtitle: tr('Jours disponibles par mois et réserve pour l’imprévu : la base de l’arbitrage.'), placeholder: tr('Voirie') },
  { kind: 'types', title: tr('Types de projet'), subtitle: tr('Travaux, numérique, étude…'), placeholder: tr('Étude') },
  { kind: 'themes', title: tr('Thèmes'), subtitle: tr('Politiques publiques ou axes stratégiques.'), placeholder: tr('Transition écologique') },
]

/** Textes selon le secteur et la taille (0.2.1, E1 et E2) : ni « politiques publiques » dans une
 * entreprise, ni arbitrage dans une petite équipe qui n'en a pas */
const PRIVATE_TEXT: Partial<Record<SetupKind, { subtitle: string; placeholder?: string }>> = {
  themes: { subtitle: tr('Axes stratégiques, marchés ou lignes de produits.'), placeholder: tr('Performance industrielle') },
}
const SMALL_TEXT: Partial<Record<SetupKind, { subtitle: string }>> = {
  portfolios: { subtitle: tr('Les ensembles de projets suivis ensemble.') },
  teams: { subtitle: tr('Jours disponibles par mois et réserve pour l’imprévu : la charge de chacun.') },
}

/** Secteur privé (lot PB, rc.20) : l'axe des directions devient celui des entités */
const ENTITIES = {
  title: tr('Entités'),
  subtitle: tr('Filiales et business units : elles portent les portefeuilles, les équipes et les droits.'),
}
const ENTITY_KINDS = [
  ['', tr('Direction ou service')],
  ['subsidiary', tr('Filiale')],
  ['business_unit', tr('Business unit')],
] as const

/**
 * Revue du design (0.1.18) : les Réglages se lisent d'abord. À l'ordinateur, une liste déroulante
 * d'une ligne n'a ni cadre ni fond au repos ; ils reviennent au survol et au clavier.
 */
const QUIET = 'lg:border-transparent lg:bg-transparent lg:font-normal lg:hover:border-line-strong lg:hover:bg-sunken lg:focus-visible:border-line-strong lg:focus-visible:bg-sunken'

const kindLabel: Record<SetupKind, string> = {
  org_units: tr('Direction'),
  portfolios: tr('Portefeuille'),
  teams: tr('Équipe'),
  types: tr('Type'),
  themes: tr('Thème'),
}

function useSetup() {
  const qc = useQueryClient()
  const query = useQuery({ queryKey: ['setup'], queryFn: api.setup.get })
  const set = (s: Setup) => {
    qc.setQueryData(['setup'], s)
    qc.invalidateQueries({ queryKey: ['meta'] })
    qc.invalidateQueries({ queryKey: ['create-options'] })
    qc.invalidateQueries({ queryKey: ['onboarding'] })
  }
  return { query, set }
}

/** Étiquettes de l'organisation (lot CH) : posées sur les tâches, cartes et stories. */
export function LabelsCard() {
  const qc = useQueryClient()
  const q = useQuery(labelsQuery)
  const set = (d: Labels) => qc.setQueryData(['labels'], d)
  const onError = (e: Error) => toast.error(e.message)
  const update = useMutation({ mutationFn: ({ id, body }: { id: string; body: { name?: string; tone?: LabelTone } }) => api.labels.update(id, body), onSuccess: set, onError })
  const remove = useMutation({ mutationFn: (id: string) => api.labels.remove(id), onSuccess: set, onError })
  const [adding, setAdding] = useState(false)
  return (
    <Card>
      <CardHeader
        title={tr('Étiquettes')}
        subtitle={tr('Sur les tâches, cartes et stories ; filtres du Kanban, du backlog et des lots. Les responsables de projet peuvent aussi en créer.')}
        actions={
          <Button size="sm" variant="secondary" onClick={() => setAdding(true)}>{tr('Ajouter')}</Button>
        }
      />
      <ul className="m-0 flex list-none flex-col p-0">
        {q.data?.labels.length === 0 && <li className="px-5 py-3 text-muted">{tr('Aucune pour l’instant.')}</li>}
        {q.data?.labels.map((l) => (
          <li key={l.id} className="flex flex-wrap items-center gap-x-4 gap-y-1.5 border-b border-line px-5 py-2 last:border-b-0">
            <LabelChip label={l} />
            <span className="min-w-[8rem] flex-1">
              <EditableText value={l.name} label={tr('Renommer l’étiquette {name}', { name: l.name })} onSave={(name) => name && update.mutate({ id: l.id, body: { name } })} />
            </span>
            <select value={l.tone} aria-label={tr('Couleur de {name}', { name: l.name })} onChange={(e) => update.mutate({ id: l.id, body: { tone: e.target.value as LabelTone } })} className="h-8 rounded-ui-sm border border-line bg-surface px-2">
              <option value="neutral">{tr('Neutre')}</option>
              <option value="accent">{tr('Bleu')}</option>
              <option value="calm">{tr('Vert')}</option>
              <option value="swell">{tr('Orange')}</option>
              <option value="rough">{tr('Rouge')}</option>
            </select>
            <Button
              size="sm"
              variant="ghost"
              aria-label={tr('Supprimer l’étiquette {name}', { name: l.name })}
              onClick={async () => {
                if (await askConfirm(tr('Supprimer l’étiquette « {name} » ?', { name: l.name }), tr('Elle sera retirée des tâches et stories qui la portent.'))) remove.mutate(l.id)
              }}
            >{tr('Supprimer')}</Button>
          </li>
        ))}
      </ul>
      {adding && <LabelDialog title={tr('Créez une étiquette, puis enregistrez.')} value={[]} onClose={() => setAdding(false)} />}
    </Card>
  )
}

/** Listes des référentiels : repliées au téléphone, où elles tenaient près de sept écrans (rc.17). */
function FoldOnPhone({ title, subtitle, count, children }: { title: string; subtitle?: string; count: number; children: ReactNode }) {
  const mobile = useMobile()
  if (!mobile)
    return (
      <>
        <CardHeader title={title} subtitle={subtitle} />
        {children}
      </>
    )
  return (
    <details>
      <summary className="flex min-h-row cursor-pointer items-center justify-between gap-3 px-1 font-semibold">
        <span>{title}</span>
        <span className="font-data font-normal text-muted">{count}</span>
      </summary>
      {children}
    </details>
  )
}

export function Referentials() {
  const { query } = useSetup()
  const me = useMe().data
  const hidden = useHidden(me)
  if (!query.data) return <p className="m-0 text-muted">{tr('Chargement…')}</p>
  // Les cartes d'un module vivent sous son interrupteur (Fonctions). Elles ne restent ici que si
  // ce module est éteint alors que d'autres fonctions en dépendent encore : rien ne disparaît.
  return (
    <div className="grid gap-4 lg:grid-cols-2 [&>*]:min-w-0">
      <OrganisationCard />
      {sections
        .map((sec) => (
          <SetupSectionCard key={sec.kind} sec={sec} />
        ))}
      {hidden.has('budget_detail') && <SectorCard />}
      <StyleCard />
      {hidden.has('work') && gestionOn(hidden) && <LabelsCard />}
    </div>
  )
}

/** Une liste de référentiel (directions, portefeuilles, équipes, types, thèmes) */
function SetupSectionCard({ sec }: { sec: (typeof sections)[number] }) {
  const { query, set } = useSetup()
  const onError = (e: Error) => toast.error(e.message)
  const patch = useMutation({
    mutationFn: ({ kind, id, body }: { kind: SetupKind; id: string; body: Parameters<typeof api.setup.patch>[2] }) => api.setup.patch(kind, id, body),
    onSuccess: set,
    onError,
  })
  const remove = useMutation({ mutationFn: ({ kind, id }: { kind: SetupKind; id: string }) => api.setup.remove(kind, id), onSuccess: set, onError })
  const setup = query.data
  const me = useMe().data
  const hidden = useHidden(me)
  const privateSector = me?.sector === 'private'
  const small = sizeOf(hidden) === 'equipe'
  const subtitle = (privateSector && sec.kind === 'org_units' ? ENTITIES.subtitle : null)
    ?? (privateSector ? PRIVATE_TEXT[sec.kind]?.subtitle : null)
    ?? (small ? SMALL_TEXT[sec.kind]?.subtitle : null)
    ?? sec.subtitle
  if (!setup) return null
  const units = setup.org_units
  const unitOptions = [['', '—'] as const, ...units.map((u) => [u.id, u.name] as const)]
  return (
    <Card className={sec.kind === 'teams' ? 'lg:col-span-2' : undefined}>
      <FoldOnPhone
        title={privateSector && sec.kind === 'org_units' ? ENTITIES.title : sec.title}
        subtitle={subtitle}
        count={setup[sec.kind].length}
      >
      <ul className="m-0 flex list-none flex-col p-0">
        {setup[sec.kind].length === 0 && <li className="px-5 py-3 text-muted">{tr('Aucun pour l’instant.')}</li>}
        {setup[sec.kind].map((item) => (
          <li key={item.id} className="flex flex-wrap items-center gap-x-4 gap-y-1.5 border-b border-line px-5 py-2.5 last:border-b-0">
            {(sec.kind === 'org_units' || sec.kind === 'themes') && (
              <IconPicker value={item.icon} label={item.name} onPick={(icon) => patch.mutate({ kind: sec.kind, id: item.id, body: { icon } })} />
            )}
            <span className="flex min-w-[10rem] flex-1 items-center gap-1.5">
              <CodeMark code={item.code} fixed />
              <span className="min-w-0 flex-1">
                <EditableText
                  value={item.name}
                  label={tr('Renommer {name}', { name: item.name })}
                  onSave={(name) => patch.mutate({ kind: sec.kind, id: item.id, body: { name } })}
                />
              </span>
            </span>
            {(sec.kind === 'portfolios' || sec.kind === 'teams') && (
              <EditableSelect
                className={QUIET}
                label={tr('Direction de {name}', { name: item.name })}
                value={item.org_unit_id ?? ''}
                options={unitOptions}
                onSave={(v) => patch.mutate({ kind: sec.kind, id: item.id, body: { org_unit_id: v || null } })}
              />
            )}
            {sec.kind === 'org_units' && (privateSector || item.kind) && (
              <EditableSelect
                className={QUIET}
                label={tr('Nature de {name}', { name: item.name })}
                value={item.kind ?? ''}
                options={ENTITY_KINDS}
                onSave={(v) => patch.mutate({ kind: sec.kind, id: item.id, body: { kind: (v || null) as EntityKind | null } })}
              />
            )}
            {sec.kind === 'org_units' && (
              <EditableSelect
                className={QUIET}
                label={tr('{v} parente de {name}', { v: privateSector ? tr('Entité') : tr('Direction'), name: item.name })}
                value={item.parent_id ?? ''}
                options={unitOptions.filter(([v]) => v !== item.id)}
                onSave={(v) => patch.mutate({ kind: sec.kind, id: item.id, body: { parent_id: v || null } })}
              />
            )}
            {sec.kind === 'portfolios' && <span className="text-muted">{item.fiscal_year}</span>}
            {/* Capacité (P6, 0.7.3) : seulement si les équipes, l'arbitrage ou l'agilité à l'échelle s'en servent */}
            {sec.kind === 'teams' && (!hidden.has('teams') || !hidden.has('peak') || !hidden.has('agile_scale')) && <TeamCapacity item={item} onSave={(body) => patch.mutate({ kind: 'teams', id: item.id, body })} />}
            <span className="text-[length:var(--sl-text-small)] text-muted" title={item.used ? tr('Utilisé : renommez-le plutôt') : undefined}>{item.used ? tr('utilisé {used} fois', { used: item.used }) : tr('inutilisé')}</span>
            {item.used === 0 && <Button
              size="sm"
              variant="ghost"
              disabled={remove.isPending}
              onClick={async () => (await askConfirm(tr('Supprimer « {name} » ?', { name: item.name }), tr('Inutilisé, il disparaît des listes de choix. C’est définitif.'))) && remove.mutate({ kind: sec.kind, id: item.id })}
              aria-label={tr('Supprimer {name}', { name: item.name })}
            >{tr('Supprimer')}</Button>}
          </li>
        ))}
      </ul>
      <AddItem kind={sec.kind} placeholder={(privateSector ? PRIVATE_TEXT[sec.kind]?.placeholder : null) ?? sec.placeholder} units={units} onAdded={set} empty={setup[sec.kind].length === 0} />
      </FoldOnPhone>
    </Card>
  )
}




function TeamCapacity({ item, onSave }: { item: SetupItem; onSave: (body: { monthly_capacity_days?: number; reserve_pct?: number; recurring_days?: number; capacity_source?: CapacitySource }) => void }) {
  const gross = item.monthly_capacity_days ?? 0
  const source: CapacitySource = item.capacity_source ?? 'flat'
  const reserve = item.reserve_pct ?? 0
  const recurring = item.recurring_days ?? 0
  return (
    <span className="flex flex-wrap items-baseline gap-3 font-data">
      {/* 0.1.17 (N1) : au forfait, ou calculée depuis les membres (jours ouvrés, quotités, absences) */}
      <EditableSelect
                className={QUIET}
        label={tr('Calcul de la capacité de {name}', { name: item.name })}
        value={source}
        options={[['flat', tr('au forfait')], ['people', tr('depuis les personnes')]] as const}
        onSave={(v) => onSave({ capacity_source: v })}
      />
      {source === 'flat' ? (
        <EditableNumber label={tr('Capacité de {name}', { name: item.name })} value={gross} max={10000} suffix={tr(' j/mois')} onSave={(v) => onSave({ monthly_capacity_days: v })} />
      ) : (
        <span className="text-muted">{tr('jours ouvrés × quotités, absences déduites ; le forfait de {gross} j/mois sert si l’équipe n’a pas de membre', { gross })}</span>
      )}
      <span className="text-muted">{tr('réserve')}</span>
      <EditableNumber label={tr('Réserve de {name}', { name: item.name })} value={reserve} max={90} suffix=" %" onSave={(v) => onSave({ reserve_pct: v })} />
      {/* Maintenance et demandes récurrentes des progiciels, à part de la réserve (E11) */}
      <span className="text-muted">{tr('récurrent')}</span>
      <EditableNumber label={tr('Maintenance et demandes récurrentes de {name}, en jours par mois', { name: item.name })} value={recurring} max={10000} suffix={tr(' j/mois')} onSave={(v) => onSave({ recurring_days: v })} />
      {source === 'flat' && <span className="text-muted">{tr('= {round} j planifiables', { round: Math.max(0, Math.round(gross * (1 - reserve / 100) - recurring)) })}</span>}
    </span>
  )
}

function AddItem({ kind, placeholder, units, onAdded, empty }: { kind: SetupKind; placeholder: string; units: SetupItem[]; onAdded: (s: Setup) => void; /** Liste vide : le formulaire est ouvert d'emblée (premier démarrage) */ empty: boolean }) {
  const [open, setOpen] = useState(false)
  const [name, setName] = useState('')
  const [unit, setUnit] = useState('')
  const [days, setDays] = useState(40)
  const add = useMutation({
    mutationFn: () =>
      api.setup.create(kind, {
        name: name.trim(),
        ...(kind === 'portfolios' || kind === 'teams' ? { org_unit_id: unit || null } : {}),
        ...(kind === 'org_units' ? { parent_id: unit || null } : {}),
        ...(kind === 'teams' ? { monthly_capacity_days: days } : {}),
      }),
    onSuccess: (s) => {
      onAdded(s)
      toast.success(tr('Ajout au référentiel : {kindLabel} « {trim} »', { kindLabel: kindLabel[kind], trim: name.trim() }))
      setName('')
    },
    onError: (e: Error) => toast.error(e.message),
  })
  const submit = (e: FormEvent) => {
    e.preventDefault()
    if (name.trim()) add.mutate()
  }
  if (!open && !empty)
    return (
      <div className="border-t border-line px-5 py-1.5">
        <Button size="sm" variant="link" className="-ml-2" aria-label={tr('Ajouter : {kindLabel}', { kindLabel: kindLabel[kind] })} onClick={() => setOpen(true)}>
          {tr('+ Ajouter')}
        </Button>
      </div>
    )
  return (
    <form onSubmit={submit} className="flex flex-wrap items-end gap-2 border-t border-line px-5 py-3">
      <div className="min-w-[10rem] flex-1">
        <Input autoFocus={open} value={name} onChange={(e) => setName(e.target.value)} placeholder={placeholder} aria-label={tr('Nouveau : {kindLabel}', { kindLabel: kindLabel[kind] })} />
      </div>
      {kind !== 'types' && kind !== 'themes' && units.length > 0 && (
        <Select value={unit} onChange={(e) => setUnit(e.target.value)} aria-label={kind === 'org_units' ? tr('Direction parente') : tr('Direction')} className="w-auto">
          <option value="">{kind === 'org_units' ? tr('Sans parent') : tr('Sans direction')}</option>
          {units.map((u) => (
            <option key={u.id} value={u.id}>
              {u.name}
            </option>
          ))}
        </Select>
      )}
      {kind === 'teams' && (
        <Input type="number" min={0} value={days} onChange={(e) => setDays(Number(e.target.value))} aria-label={tr('Jours par mois')} className="w-24" />
      )}
      <Button type="submit" variant="secondary" disabled={!name.trim() || add.isPending}>{tr('Ajouter')}</Button>
      {open && <Button variant="ghost" onClick={() => setOpen(false)}>{tr('Fermer')}</Button>}
    </form>
  )
}

export function Propose({ onDone }: { onDone: () => void }) {
  const ai = useQuery(aiStatusQuery)
  const { set } = useSetup()
  const [description, setDescription] = useState('')
  const [items, setItems] = useState<(ProposedSetupItem & { keep: boolean })[]>([])
  const [notes, setNotes] = useState<string | null>(null)
  const propose = useMutation({
    mutationFn: () => api.ai.proposeSetup(description),
    onSuccess: (r) => {
      setItems(r.items.map((i) => ({ ...i, keep: true })))
      setNotes(r.notes)
      if (!r.items.length) toast.error(tr('L’IA n’a rien proposé : décrivez davantage votre organisation'))
    },
    onError: (e: Error) => toast.error(e.message),
  })
  const apply = useMutation({
    mutationFn: () => api.setup.apply(items.filter((i) => i.keep).map(({ keep: _keep, ...i }) => i)),
    onSuccess: (r) => {
      set(r.setup)
      toast.success(tr('{created} élément(s) créé(s){v}', { created: r.created, v: r.skipped.length ? tr(', {length} écarté(s)', { length: r.skipped.length }) : '' }))
      setItems([])
      onDone()
    },
    onError: (e: Error) => toast.error(e.message),
  })

  if (ai.data && !ai.data.enabled) {
    return (
      <Card className="flex flex-col gap-2 px-5 py-4">
        <span>{tr('L’IA n’est pas activée : renseignez les référentiels à la main, ou choisissez un fournisseur dans l’onglet Intelligence artificielle.')}</span>
      </Card>
    )
  }
  return (
    <div className="flex flex-col gap-4">
      <Card className="flex flex-col gap-3 px-5 py-4">
        <Field label={tr('Décrivez votre organisation')} hint={tr('Taille, directions, équipes et effectifs, types de projets, priorités. L’IA propose ; vous choisissez ce qui est créé.')}>
          {(id, d) => (
<Textarea id={id} aria-describedby={d}
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            rows={5}
            maxLength={6000}
            placeholder={tr('Commune de 25 000 habitants. Services techniques (12 agents : voirie, bâtiments), DSI (5), direction de l’éducation…')}
          />
)}
        </Field>
        <div>
          <Button variant={items.length > 0 ? 'secondary' : 'primary'} disabled={description.trim().length < 10 || propose.isPending} onClick={() => propose.mutate()}>
            {propose.isPending ? tr('Proposition en cours…') : tr('Proposer un paramétrage')}
          </Button>
        </div>
      </Card>
      {items.length > 0 && (
        <Card>
          <CardHeader title={tr('Proposition à valider')} subtitle={notes ?? tr('Décochez ce que vous ne voulez pas. L’existant n’est jamais modifié.')} />
          <ul className="m-0 flex list-none flex-col p-0">
            {items.map((it, i) => (
              <li key={i} className="flex flex-wrap items-center gap-3 border-b border-line px-5 py-2 last:border-b-0">
                <input
                  type="checkbox"
                  checked={it.keep}
                  aria-label={tr('Garder {name}', { name: it.name })}
                  onChange={(e) => setItems((xs) => xs.map((x, j) => (j === i ? { ...x, keep: e.target.checked } : x)))}
                />
                <Badge>{kindLabel[it.kind]}</Badge>
                <span className="font-semibold">{it.name}</span>
                {it.parent && <span className="text-muted">{tr('dans {parent}', { parent: it.parent })}</span>}
                {it.monthly_capacity_days != null && <span className="font-data text-muted">{tr('{monthly_capacity_days} j/mois', { monthly_capacity_days: it.monthly_capacity_days })}</span>}
              </li>
            ))}
          </ul>
          <div className="flex gap-2 border-t border-line px-5 py-3">
            <Button variant="primary" disabled={!items.some((i) => i.keep) || apply.isPending} onClick={() => apply.mutate()}>{tr('Créer les {length} élément(s) retenus', { length: items.filter((i) => i.keep).length })}</Button>
            <Button variant="ghost" onClick={() => setItems([])}>{tr('Abandonner la proposition')}</Button>
          </div>
        </Card>
      )}
    </div>
  )
}

