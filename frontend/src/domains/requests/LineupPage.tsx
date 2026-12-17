import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useMemo, useState } from 'react'

import {
  api,
  type Criterion,
  type LineupOptions,
  type RequestDetail,
  type RequestPatch,
  type RequestStatus,
  type Urgency,
} from '../../api'
import { Badge } from '../../components/ui/Badge'
import { CodedName, CodeMark } from '../../components/ui/CodeMark'
import { Button, linkButton } from '../../components/ui/Button'
import { Card, CardHeader } from '../../components/ui/Card'
import { DataTable, type Column } from '../../components/ui/DataTable'
import { ContextTrail } from '../../components/ContextTrail'
import { RequestBenefits } from '../../components/BenefitsPanel'
import { RequestFeed } from './RequestFeed'
import { RequestForm } from './RequestForm'
import { ToComplete } from '../../components/ToComplete'
import { FormShell } from '../../components/ui/FormShell'
import type { Issue } from '../../lib/apiError'
import { EditableText } from '../../components/ui/Editable'
import { Checkbox, Field, Input, Select, Textarea } from '../../components/ui/Field'
import { draftOf, patchOf, validate, type EstimateDraft, type EstimateValues } from '../../lib/estimate'
import { Segmented } from '../../components/ui/Tabs'
import { toast } from '../../components/ui/toast'
import { cn } from '../../lib/cn'
import { day, euros, localToday, localDay } from '../../lib/format'
import {
  explainScore,
  filterQueue,
  needsComment,
  requestPath,
  scoreOf,
  sortQueue,
  statusLabel,
  statusTone,
  unsavedWarning,
  urgencyLabel,
  type Filter,
  type Unsaved,
} from '../../lib/lineup'
import { projectPath } from '../../lib/router'
import { profileOf } from '../../lib/nav'
import { useMe } from '../../lib/session'
import { csvBlob, download } from '../../lib/download'
import { fileName, stem, toCsv } from '../../lib/exports'
import type { RequestRow } from '../../api'
import { Related } from '../../components/Related'
import { QueryState } from '../../components/ui/QueryState'
import { ScreenHeader } from '../../components/ui/ScreenHeader'
import type { PageAction } from '../../lib/pageActions'
import { decisionLabel, requestActions, type RequestKey, type ScreenAction } from '../../lib/screenActions'
import { useHidden } from '../../lib/modules'
import { formatCode } from '../../lib/codes'
import { tr } from '../../lib/i18n'
import { plainText } from '../../lib/richText'
import { RichText } from '../../components/ui/RichText'
import { EmptyState } from '../../components/ui/EmptyState'

const urgencyTone: Record<Urgency, 'neutral' | 'swell' | 'rough'> = {
  low: 'neutral',
  normal: 'neutral',
  high: 'swell',
  critical: 'rough',
}

/**
 * Score dans la file. Une notation incomplète est dite « provisoire » à côté du chiffre et
 * dessinée en pointillés : 100 sur un seul critère ne se lit pas comme 80 sur cinq (FUN-003).
 */
function ScoreBar({ score, scored, total }: { score: number | null; scored: number; total: number }) {
  if (score === null) return <span className="text-muted">{tr('À noter')}</span>
  const partial = scored < total
  return (
    <span
      className="flex items-center gap-2"
      title={partial ? tr('Score provisoire : {scored} critère(s) noté(s) sur {total}', { scored, total }) : tr('Tous les critères sont notés ({total})', { total })}
    >
      <span className={cn('h-1.5 w-16 overflow-hidden rounded-full bg-sunken', partial && 'border border-dashed border-line-strong bg-transparent')}>
        <span className={cn('block h-full rounded-full', partial ? 'bg-muted/50' : 'bg-accent')} style={{ width: `${score}%` }} />
      </span>
      <span className={cn('font-data', partial ? 'text-muted' : 'font-semibold')}>{score}</span>
      {partial && (
        <Badge>{tr('Provisoire · {scored}/{total}', { scored, total })}</Badge>
      )}
    </span>
  )
}

// --- File des demandes ---

export function LineupPage() {
  // Préréglage Équipe ou Structure (lot V) : demandes simples, sans notation ni score
  const me = useMe().data
  const scoring = !useHidden(me).has('scoring')
  // 0.1.17 (N13) : le titre reprend le menu, « Mes demandes » pour un lecteur
  const reader = me ? profileOf(me) === 'reader' : false
  const list = useQuery({ queryKey: ['requests'], queryFn: api.requests.list })
  const opts = useQuery({ queryKey: ['requests', 'options'], queryFn: api.requests.options })
  const [filter, setFilter] = useState<Filter | null>(null)
  const [text, setText] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [configuring, setConfiguring] = useState(false)

  const active = filter ?? (opts.data?.instructs ? 'todo' : 'mine')
  const total = opts.data?.criteria.filter((c) => c.active).length ?? 0
  const rows = useMemo(() => sortQueue(filterQueue(list.data ?? [], active, text), total), [list.data, active, text, total])

  type Row = (typeof rows)[number]
  const columns: Column<Row>[] = [
    {
      key: 'request',
      header: tr('Demande'),
      primary: true,
      cell: (r) => (
        // Nom court « Ouvrir D-12 titre » (0.7.4) : la ligne de contexte n'allonge pas le lien lu
        <a href={requestPath(r.id)} aria-label={tr('Ouvrir {name}', { name: `${formatCode('request', r.number)} ${r.title}` })} className="flex flex-col text-ink no-underline">
          <span className="font-semibold text-accent">
            <CodeMark code={formatCode('request', r.number)} fixed className="mr-1.5" />{r.title}
          </span>
          <span className="text-[length:var(--sl-text-small)] text-muted">
            {r.mine ? tr('Vous') : r.requester_name}
            {r.org_unit ? ` · ${r.org_unit.name}` : ''}
            {r.portfolio ? ` → ${r.portfolio.name}` : tr(' → portefeuille à choisir')}
          </span>
        </a>
      ),
    },
    { key: 'urgency', header: tr('Urgence'), cell: (r) => <Badge tone={urgencyTone[r.urgency]}>{urgencyLabel[r.urgency]}</Badge> },
    {
      key: 'status',
      header: tr('Statut'),
      cell: (r) => (
        <>
          <Badge tone={statusTone[r.status]}>{statusLabel[r.status]}</Badge>
          {r.project_id && <span className="ml-1.5 text-[length:var(--sl-text-small)] text-calm">{tr('· projet créé')}</span>}
          <ToComplete missing={r.missing} className="ml-1.5" />
        </>
      ),
    },
    ...(scoring ? [{ key: 'score', header: tr('Score'), cell: (r: Row) => <ScoreBar score={r.score} scored={r.scored} total={total} /> }] : []),
    { key: 'estimate', header: tr('Estimation'), align: 'end', cell: (r) => <span className={r.estimate_budget == null ? 'font-data text-muted' : 'font-data'}>{euros(r.estimate_budget)}</span> },
  ]

  return (
    <div className="flex flex-col gap-5">
      <ScreenHeader
        title={reader ? tr('Mes demandes') : tr('Demandes')}
        primary={{ label: tr('Déposer une demande'), onSelect: () => setSubmitting(true) }}
        primaryShort={tr('+ Déposer')}
        secondary={[
          ...(opts.data?.can_configure && scoring ? [{ label: tr('Critères de priorisation'), onSelect: () => setConfiguring(true), group: 'setting' as const }] : []),
          { label: tr('Exporter (CSV)'), disabled: !rows.length, onSelect: () => void exportRequests(rows, active, total), group: 'export' as const },
        ]}
        inline={1}
      >
        <p className="m-0 max-w-3xl text-muted max-lg:hidden">
          {scoring ? tr('Idées et besoins : déposés, instruits, notés, arbitrés. Les meilleurs deviennent des projets.') : tr('Idées et besoins : déposés, instruits, décidés. Ceux qu’on retient deviennent des projets.')}
        </p>
      </ScreenHeader>

      <div className="flex flex-wrap items-center justify-between gap-3">
        <Segmented
          label={tr('Demandes affichées')}
          value={active}
          options={[
            ['todo', tr('À traiter')],
            ['mine', tr('Mes demandes')],
            ['decided', tr('Décidées')],
            ['all', tr('Toutes')],
          ]}
          onChange={setFilter}
        />
        <Input
          aria-label={tr('Rechercher une demande')}
          placeholder={tr('Rechercher (titre, D-12, demandeur)…')}
          value={text}
          onChange={(e) => setText(e.target.value)}
          className="max-w-[320px]"
        />
      </div>

      <Card>
        <QueryState
          query={list}
          shape="table"
          fallback={tr('Les demandes ne se sont pas chargées.')}
          isEmpty={() => rows.length === 0}
          empty={
          // Une seule entrée « Déposer une demande » : celle de l'en-tête (ou le « + » du téléphone)
          <EmptyState className="p-6">
            {active === 'mine' ? tr('Vous n\'avez déposé aucune demande. Une idée, un besoin, une contrainte nouvelle ? Décrivez-le en quelques lignes.') : tr('Aucune demande ici.')}
          </EmptyState>
          }
        >
          {() => (
            <DataTable
              caption={tr('Demandes')}
              captionHidden
              columns={columns}
              rows={rows}
              rowKey={(r) => r.id}
              empty={tr('Aucune demande ici.')}
            />
          )}
        </QueryState>
      </Card>

      {opts.data && <RequestForm open={submitting} onOpenChange={setSubmitting} options={opts.data} />}
      {opts.data?.can_configure && configuring && (
        <CriteriaDialog open={configuring} onOpenChange={setConfiguring} criteria={opts.data.criteria} />
      )}
    </div>
  )
}

function CriteriaDialog({
  open,
  onOpenChange,
  criteria,
}: {
  open: boolean
  onOpenChange: (open: boolean) => void
  criteria: Criterion[]
}) {
  const qc = useQueryClient()
  const [rows, setRows] = useState<(Omit<Criterion, 'id'> & { id?: string })[]>(criteria)
  const save = async () => {
    await api.requests.criteria(rows.filter((r) => r.name.trim().length >= 2))
    qc.invalidateQueries({ queryKey: ['requests'] })
    toast.success(tr('Critères enregistrés'))
  }
  const check = (): Issue[] => (rows.length ? [] : [{ text: tr('Ajoutez au moins un critère') }])
  const update = (i: number, patch: Partial<Criterion>) => setRows((rs) => rs.map((r, j) => (j === i ? { ...r, ...patch } : r)))
  const totalWeight = rows.filter((r) => r.active).reduce((s, r) => s + r.weight, 0) || 1
  return (
    <FormShell
      variant="center"
      open={open}
      onClose={() => onOpenChange(false)}
      title={tr('Critères de priorisation')}
      description={tr('Chaque demande est notée de 0 à 5 sur chaque critère ; le poids dit l\'importance relative. Les notes des critères conservés sont gardées.')}
      validate={check}
      onSubmit={save}
      submitLabel={tr('Enregistrer les critères')}
      extra={
        <Button variant="secondary" disabled={rows.length >= 12} onClick={() => setRows((rs) => [...rs, { name: '', description: '', weight: 1, active: true }])}>
          {tr('Ajouter un critère')}
        </Button>
      }
    >
        <ul className="m-0 flex list-none flex-col gap-3 p-0">
          {rows.map((r, i) => (
            <li key={r.id ?? `new-${i}`} className="grid grid-cols-[1fr_auto] gap-2 rounded-ui-sm border border-line p-3">
              <div className="flex flex-col gap-1.5">
                <Input aria-label={tr('Nom du critère')} value={r.name} maxLength={120} onChange={(e) => update(i, { name: e.target.value })} />
                <Input aria-label={tr('Description')} placeholder={tr('Ce qu\'on regarde pour noter')} value={r.description ?? ''} maxLength={500} onChange={(e) => update(i, { description: e.target.value })} />
              </div>
              <div className="flex flex-col items-end gap-1.5">
                <label className="flex items-center gap-2">
                  <span className="text-muted">{tr('Poids')}</span>
                  <Input type="number" min={0} max={10} className="w-16" value={r.weight} onChange={(e) => update(i, { weight: Math.max(0, Math.min(10, Number(e.target.value) || 0)) })} />
                </label>
                <span className="text-[length:var(--sl-text-small)] text-muted">{r.active ? tr('{round} % du score', { round: Math.round((100 * r.weight) / totalWeight) }) : tr('désactivé')}</span>
                <div className="flex gap-2">
                  <Checkbox label={tr('Actif')} checked={r.active} onChange={(active) => update(i, { active })} />
                  <Button size="sm" variant="ghost" aria-label={tr('Supprimer {name}', { name: r.name })} onClick={() => setRows((rs) => rs.filter((_, j) => j !== i))}>
                    ×
                  </Button>
                </div>
              </div>
            </li>
          ))}
        </ul>
    </FormShell>
  )
}

// --- Fiche d'une demande ---

export function RequestPage({ id }: { id: string }) {
  const qc = useQueryClient()
  const query = useQuery({ queryKey: ['request', id], queryFn: () => api.requests.get(id), retry: false })
  const opts = useQuery({ queryKey: ['requests', 'options'], queryFn: api.requests.options })
  const me = useMe().data
  const hiddenModules = useHidden(me)
  const scoring = !hiddenModules.has('scoring')
  const peakHidden = hiddenModules.has('peak')
  const [deciding, setDeciding] = useState<RequestStatus | null>(null)
  const [launching, setLaunching] = useState(false)
  // Notation et estimation en brouillon : dites avant une décision (audit 0.1.18, DSI A1)
  const [unsaved, setUnsaved] = useState<Record<Unsaved, boolean>>({ scores: false, estimate: false })
  const markUnsaved = (k: Unsaved) => (dirty: boolean) => setUnsaved((u) => (u[k] === dirty ? u : { ...u, [k]: dirty }))

  const apply = (r: RequestDetail) => {
    qc.setQueryData(['request', id], r)
    qc.invalidateQueries({ queryKey: ['requests'] })
    // Une demande retirée ou tranchée peut retirer « Demandes » de la barre du bas (0.7.4)
    qc.invalidateQueries({ queryKey: ['me'] })
  }
  const patch = useMutation({
    mutationFn: (body: RequestPatch) => api.requests.patch(id, body),
    onSuccess: apply,
    onError: (e: Error) => toast.error(e.message),
  })

  // Chargement, introuvable (404), refus, panne : l'enveloppe commune (0.7.2) ; le retour est dans la barre
  if (!query.data)
    return (
      <QueryState query={query} shape="block" fallback={tr('La demande ne s’est pas chargée.')}>
        {() => null}
      </QueryState>
    )
  const r = query.data
  const criteria = opts.data?.criteria ?? []
  const editable = r.can_edit && (r.mine ? r.status === 'submitted' || r.can_instruct : r.can_instruct)
  const canSimulate = Boolean(me?.can_arbitrate) && !peakHidden
  const estimated = Boolean(r.estimate_team && r.estimate_days_per_month && r.estimate_months)
  const plan = requestActions({
    status: r.status,
    projectId: r.project_id,
    canInstruct: r.can_instruct,
    canCreateProject: r.can_create_project,
    canSimulate,
    readyForArbitration: estimated && !peakHidden,
    incomplete: Boolean(r.missing?.length),
  })
  const toAction = (a: ScreenAction<RequestKey>): PageAction =>
    a.key === 'create'
      ? { label: a.label, group: a.group, onSelect: () => setLaunching(true) }
      : a.key === 'simulate'
        ? {
            label: a.label,
            group: a.group,
            href: `#/peak?demande=${r.id}`,
            disabled: !estimated,
            title: estimated ? tr('Voir l\'impact sur la charge des équipes') : tr('Renseignez équipe, charge et durée'),
          }
        : { label: a.label, group: a.group, onSelect: () => setDeciding(a.key as RequestStatus) }

  return (
    <div className="flex flex-col gap-5">
      {/* En-tête d'un écran de détail (0.7.2, option A) : « Demandes › titre » dans la barre,
          l'action de l'étape en tête et les autres dans « … » (rc.18, lot RK) */}
      <ScreenHeader
        title={r.title}
        // Code devant le titre (maquette des codes courts, relecture de la 1.2.0)
        titleNode={<CodedName code={formatCode('request', r.number)} lines={2} name={editable ? <EditableText label={tr('Titre')} value={r.title} onSave={(title) => title.trim().length >= 3 && patch.mutate({ title })} /> : r.title} />}
        step={plan.primary}
        primary={plan.primary ? toAction(plan.primary) : undefined}
        secondary={plan.menu.map(toAction)}
      >
        <div className="flex flex-wrap items-center gap-2">
          <Badge tone={statusTone[r.status]}>{statusLabel[r.status]}</Badge>
          <Badge tone={urgencyTone[r.urgency]}>{tr('Urgence : {toLowerCase}', { toLowerCase: urgencyLabel[r.urgency].toLowerCase() })}</Badge>
          {/* À compléter (P2) : bloquante pour qui instruit, tant que la demande n'est pas instruite */}
          <ToComplete missing={r.missing} blocked={r.can_instruct && r.status === 'submitted'} />
        </div>
        <p className="m-0 text-muted">{tr('Déposée par {v} le {day}{v2}{v3}', { v: r.mine ? 'vous' : r.requester_name, day: day(localDay(r.created_at)), v2: r.org_unit ? ` · ${r.org_unit.name}` : '', v3: r.desired_date ? tr(' · souhaitée pour le {day}', { day: day(r.desired_date) }) : '' })}</p>
      </ScreenHeader>

      {/* Au téléphone, la réponse à « où en est ma demande » vient avant le texte (0.1.12, N42) */}
      {r.mine && <div className="lg:hidden"><WhereIsMyRequest r={r} /></div>}
      {r.project_id && (
        <Card className="flex flex-wrap items-center justify-between gap-3 border-calm/40 bg-calm/8 p-4">
          <span>{tr('Cette demande est devenue un projet.')}</span>
          <a className={linkButton('primary', 'sm')} href={projectPath(r.project_id)}>{tr('Voir le projet')}</a>
        </Card>
      )}
      {r.decision_note && !r.project_id && (
        <Card className={cn('p-4', r.status === 'rejected' && 'border-rough/40')}>
          <span className="font-semibold">{tr('Décision ·')}</span>{' '}
          {r.decision_note}
        </Card>
      )}

      <div className="sl-blocs grid min-w-0 gap-5 lg:grid-cols-[minmax(0,1fr)_380px]">
        <div className="flex min-w-0 flex-col gap-5">
          <Card>
            <CardHeader title={tr('Le besoin')} />
            <div className="flex flex-col gap-4 px-5 py-4">
              {editable ? (
                <EditableText label={tr('Besoin')} multiline maxLength={10000} images={{ kind: 'request', id: r.id }} value={r.need} onSave={(need) => plainText(need).trim().length >= 10 && patch.mutate({ need })} />
              ) : (
                <RichText text={r.need} />
              )}
              <div>
                <h3 className="m-0 mb-1 text-[length:var(--sl-text)] font-semibold">{tr('Bénéfices attendus')}</h3>
                {/* Structurés (rc.12, lot EC) : indicateur, départ, cible, date ; repris par le projet */}
                <RequestBenefits requestId={r.id} described={!!r.benefits} />
                {/* Rien décrit au dépôt : pas de titre au-dessus d'un champ vide en lecture */}
                {(editable || r.benefits) && (
                  <div className="mt-3">
                    {r.benefits && <p className="m-0 mb-1 text-[length:var(--sl-text-small)] font-semibold text-muted">{tr('Décrits au dépôt')}</p>}
                    {editable ? (
                      <EditableText label={tr('Bénéfices')} multiline maxLength={5000} images={{ kind: 'request', id: r.id }} value={r.benefits ?? ''} onSave={(benefits) => patch.mutate({ benefits })} />
                    ) : (
                      <RichText text={r.benefits ?? ''} className="text-muted" />
                    )}
                  </div>
                )}
              </div>
              <dl className="m-0 grid grid-cols-[auto_1fr] gap-x-4 gap-y-1.5">
                <dt className="text-muted">{tr('Type')}</dt>
                <dd className="m-0">{r.type?.name ?? '—'}</dd>
                <dt className="text-muted">{tr('Thème')}</dt>
                <dd className="m-0">{r.theme?.name ?? '—'}</dd>
              </dl>
            </div>
          </Card>
          {/* Ce que la demande est devenue : projet, jalon suivant, décisions (lot CS) */}
          {r.project_id && <ContextTrail kind="request" id={r.id} />}
          {/* Un seul fil (0.5.3, A10) : dépôt, statuts, décisions et messages au même endroit */}
          <RequestFeed r={r} />
        </div>

        <aside className="flex min-w-0 flex-col gap-4" aria-label={tr('Instruction')}>
          {r.mine && <div className="max-lg:hidden"><WhereIsMyRequest r={r} /></div>}
          <Card className="p-0">
            <Related kind="request" id={r.id} className="flex flex-col gap-2 p-4" />
          </Card>
          {r.can_withdraw && (
            <Card className="flex flex-wrap items-center justify-between gap-3 p-4">
              <span className="text-muted">{tr('Le besoin a disparu ou a été traité autrement ?')}</span>
              <Button variant="secondary" size="sm" onClick={() => setDeciding('withdrawn')}>{tr('Retirer ma demande')}</Button>
            </Card>
          )}
          {(r.can_instruct || editable) && opts.data && (
            <Orientation r={r} options={opts.data} onPatch={(b) => patch.mutate(b)} disabled={!r.can_edit} />
          )}
          {scoring && <Scoring r={r} criteria={criteria} onChange={apply} onDirty={markUnsaved('scores')} />}
          {(r.can_instruct || r.estimate_budget !== null) && opts.data && (
            <Estimate r={r} options={opts.data} lite={peakHidden} onPatch={(b) => patch.mutate(b)} onDirty={markUnsaved('estimate')} />
          )}
          {r.can_instruct && r.status === 'accepted' && !r.can_create_project && !r.project_id && (
            <p className="m-0 text-[length:var(--sl-text-small)] text-muted">{tr('Le projet sera créé par un responsable du portefeuille {v}.', { v: r.portfolio?.name ?? '' })}</p>
          )}
        </aside>
      </div>

      <DecisionDialog r={r} status={deciding} warning={deciding === 'rejected' || deciding === 'withdrawn' ? null : unsavedWarning((Object.keys(unsaved) as Unsaved[]).filter((k) => unsaved[k]))} onClose={() => setDeciding(null)} onDone={apply} />
      {r.can_create_project && <LaunchDialog r={r} open={launching} onOpenChange={setLaunching} />}
    </div>
  )
}


/** Où en est ma demande (E20) : portefeuille, qui instruit, l'étape et ce qui vient ensuite. */
function WhereIsMyRequest({ r }: { r: RequestDetail }) {
  const next: Record<RequestStatus, string> = {
    submitted: tr('Elle attend d’être prise en instruction. Vous serez prévenu à chaque étape.'),
    review: tr('Elle est à l’étude : l’instructeur peut vous poser des questions dans les échanges.'),
    arbitration: tr('Elle sera examinée avec les autres demandes du portefeuille, lors de l’arbitrage.'),
    accepted: r.project_id ? tr('Elle est devenue un projet.') : tr('Elle est acceptée : le projet va être créé.'),
    on_hold: tr('Elle est mise en attente : elle sera réexaminée plus tard.'),
    rejected: tr('Elle n’est pas retenue.'),
    withdrawn: tr('Vous l’avez retirée.'),
  }
  const who = r.instructed_by?.length
    ? r.instructed_by_direction
      ? tr('La direction : {names}', { names: r.instructed_by.join(', ') })
      : r.instructed_by.join(', ')
    : null
  return (
    <Card className="flex flex-col gap-2 p-4">
      <h2 className="m-0 text-[length:var(--sl-panel-title)] font-display-style">{tr('Où en est ma demande')}</h2>
      <dl className="m-0 grid grid-cols-[auto_1fr] gap-x-4 gap-y-1.5">
        <dt className="text-muted">{tr('Portefeuille')}</dt>
        <dd className="m-0">{r.portfolio?.name ?? tr('Pas encore choisi : la direction l’oriente')}</dd>
        {who && (
          <>
            <dt className="text-muted">{tr('Instruite par')}</dt>
            <dd className="m-0">{who}</dd>
          </>
        )}
      </dl>
      <p className="m-0 text-muted">{next[r.status]}</p>
      {!!r.typical_delay_days && !r.project_id && (
        <p className="m-0 text-muted">{tr('Délai habituel avant une décision : {n} jour{v}.', { n: r.typical_delay_days, v: r.typical_delay_days > 1 ? 's' : '' })}</p>
      )}
    </Card>
  )
}


function Orientation({
  r,
  options,
  onPatch,
  disabled,
}: {
  r: RequestDetail
  options: LineupOptions
  onPatch: (b: RequestPatch) => void
  disabled: boolean
}) {
  return (
    <Card className="flex flex-col gap-3 p-4">
      <h2 className="m-0 text-[length:var(--sl-panel-title)] font-display-style">{tr('Orientation')}</h2>
      {r.missing?.length ? (
        <p className="m-0 text-[length:var(--sl-text-small)] text-muted">
          {tr('À compléter avant l’instruction : {list}.', { list: r.missing.map((m) => tr(m).toLowerCase()).join(', ') })}
        </p>
      ) : null}
      {options.org_units.length > 0 && (
        <Field label={tr('Direction qui porte le besoin')}>
          {(id) => (
            <Select id={id} disabled={disabled} value={r.org_unit?.id ?? ''} onChange={(e) => onPatch({ org_unit_id: e.target.value || null })}>
              <option value="">—</option>
              {options.org_units.map((u) => (
                <option key={u.id} value={u.id}>
                  {u.name}
                </option>
              ))}
            </Select>
          )}
        </Field>
      )}
      <Field label={tr('Échéance souhaitée')}>
        {(id) => <Input id={id} type="date" disabled={disabled} defaultValue={r.desired_date ?? ''} key={r.desired_date ?? ''} onBlur={(e) => e.target.value !== (r.desired_date ?? '') && onPatch({ desired_date: e.target.value || null })} />}
      </Field>
      <Field label={tr('Portefeuille qui instruit et portera le projet')}>
        {(id) => (
          <Select id={id} disabled={disabled} value={r.portfolio?.id ?? ''} onChange={(e) => onPatch({ portfolio_id: e.target.value || null })}>
            <option value="">{tr('À choisir')}</option>
            {options.portfolios.map((p) => (
              <option key={p.id} value={p.id}>
                {p.name}
              </option>
            ))}
          </Select>
        )}
      </Field>
      <Field label={tr('Urgence')}>
        {(id) => (
          <Select id={id} disabled={disabled} value={r.urgency} onChange={(e) => onPatch({ urgency: e.target.value as Urgency })}>
            {(['low', 'normal', 'high', 'critical'] as const).map((u) => (
              <option key={u} value={u}>
                {urgencyLabel[u]}
              </option>
            ))}
          </Select>
        )}
      </Field>
    </Card>
  )
}

function Scoring({ r, criteria, onChange, onDirty }: { r: RequestDetail; criteria: Criterion[]; onChange: (r: RequestDetail) => void; onDirty: (dirty: boolean) => void }) {
  const [draft, setDraft] = useState<Record<string, number> | null>(null)
  useEffect(() => onDirty(draft !== null), [draft]) // eslint-disable-line react-hooks/exhaustive-deps
  const values = draft ?? r.scores
  const editable = r.can_instruct && r.can_edit
  const active = criteria.filter((c) => c.active)
  const score = scoreOf(values, criteria)
  const parts = explainScore(values, criteria)
  const save = useMutation({
    mutationFn: () => api.requests.rate(r.id, values),
    onSuccess: (next) => {
      setDraft(null)
      onChange(next)
      toast.success(tr('Notes enregistrées'))
    },
    onError: (e: Error) => toast.error(e.message),
  })
  if (!editable && r.score === null) return null
  return (
    <Card className="flex flex-col gap-3 p-4">
      <div className="flex items-baseline justify-between">
        <h2 className="m-0 text-[length:var(--sl-panel-title)] font-display-style">{tr('Priorisation')}</h2>
        <span className="font-data text-[length:var(--sl-page-title)] font-semibold" aria-label={tr('Score {v} sur 100', { v: score ?? tr('non noté') })}>
          {score ?? '—'}
          <span className="text-[length:var(--sl-text-min)] font-normal text-muted"> /100</span>
        </span>
      </div>
      {score !== null && Object.keys(values).filter((k) => active.some((c) => c.id === k)).length < active.length && (
        <p className="m-0 rounded-ui-sm bg-swell/10 px-3 py-2 text-[length:var(--sl-text-small)] text-swell">{tr('Score provisoire : {length} critère(s) noté(s) sur {length2}. Il est calculé sur les seuls critères notés ; complétez la notation avant de le comparer aux autres demandes.', { length: Object.keys(values).filter((k) => active.some((c) => c.id === k)).length, length2: active.length })}</p>
      )}
      <ul className="m-0 flex list-none flex-col gap-2.5 p-0">
        {active.map((c) => {
          const part = parts.find((p) => p.criterion.id === c.id)
          const v = values[c.id]
          return (
            <li key={c.id} className="flex flex-col gap-1">
              <div className="flex items-baseline justify-between gap-2">
                <span title={c.description ?? undefined}>
                  {c.name} <span className="text-[length:var(--sl-text-min)] text-muted">× {c.weight}</span>
                </span>
                <span className="font-data text-muted">{v === undefined ? tr('non noté') : `${v}/5`}</span>
              </div>
              {editable ? (
                <div className="flex items-center gap-2">
                  <input
                    type="range"
                    min={0}
                    max={5}
                    step={1}
                    aria-label={tr('Note {name}', { name: c.name })}
                    value={v ?? 0}
                    onChange={(e) => setDraft({ ...values, [c.id]: Number(e.target.value) })}
                    className={cn('w-full accent-[var(--sl-accent)]', v === undefined && 'opacity-40')}
                  />
                  {v !== undefined && (
                    <button
                      type="button"
                      className="text-[length:var(--sl-text-min)] text-muted hover:text-ink"
                      aria-label={tr('Retirer la note {name}', { name: c.name })}
                      onClick={() => {
                        const next = { ...values }
                        delete next[c.id]
                        setDraft(next)
                      }}
                    >
                      ×
                    </button>
                  )}
                </div>
              ) : null}
              {part && part.value !== null && (
                <span className="flex h-1.5 w-full overflow-hidden rounded-full bg-sunken" title={tr('{round} points apportés, {round2} manqués', { round: Math.round(part.points), round2: Math.round(part.missed) })}>
                  <span className="block h-full bg-accent" style={{ width: `${part.points}%` }} />
                  <span className="block h-full bg-line-strong" style={{ width: `${part.missed}%` }} />
                </span>
              )}
            </li>
          )
        })}
      </ul>
      <p className="m-0 text-[length:var(--sl-text-small)] text-muted">{tr('Score = moyenne des notes pondérée par le poids des critères notés. En couleur : les points apportés par chaque critère ; en gris, ce qui lui manque pour la note maximale.')}</p>
      {editable && draft && (
        <div className="flex justify-end gap-2">
          <Button size="sm" variant="ghost" onClick={() => setDraft(null)}>{tr('Annuler')}</Button>
          <Button size="sm" disabled={save.isPending} onClick={() => save.mutate()}>{tr('Enregistrer les notes')}</Button>
        </div>
      )}
    </Card>
  )
}

function Estimate({
  r,
  options,
  lite,
  onPatch,
  onDirty,
}: {
  r: RequestDetail
  options: LineupOptions
  lite: boolean
  onPatch: (b: RequestPatch) => void
  onDirty: (dirty: boolean) => void
}) {
  const editable = r.can_instruct && r.can_edit
  const saved: EstimateValues = {
    estimate_budget: r.estimate_budget,
    estimate_team_id: r.estimate_team?.id ?? null,
    estimate_days_per_month: r.estimate_days_per_month,
    estimate_months: r.estimate_months,
  }
  const [draft, setDraft] = useState<EstimateDraft>(() => draftOf(saved))
  // Après un enregistrement, le champ montre la valeur relue (normalisée) du serveur
  const savedKey = `${r.estimate_budget}|${r.estimate_team?.id}|${r.estimate_days_per_month}|${r.estimate_months}`
  useEffect(() => setDraft(draftOf(saved)), [savedKey]) // eslint-disable-line react-hooks/exhaustive-deps
  const errors = validate(draft)
  const invalid = Object.keys(errors).length > 0
  const patch = patchOf(saved, draft)
  useEffect(() => onDirty(Boolean(patch)), [Boolean(patch)]) // eslint-disable-line react-hooks/exhaustive-deps
  const set = (k: keyof EstimateDraft) => (e: { target: { value: string } }) => setDraft((d) => ({ ...d, [k]: e.target.value }))
  const complete = Boolean(r.estimate_team && r.estimate_days_per_month && r.estimate_months)
  // Sans arbitrage (0.6.0, P5) : budget et durée ; équipe et charge si déjà saisies
  const load = !lite || Boolean(r.estimate_team || r.estimate_days_per_month)
  return (
    <Card className="flex flex-col gap-3 p-4">
      <h2 className="m-0 text-[length:var(--sl-panel-title)] font-display-style">{tr('Estimation')}</h2>
      {editable ? (
        <>
          <div className="grid grid-cols-2 gap-3">
            <Field label={tr('Budget (k€)')} error={errors.budget} hint={tr('Virgule ou point : 12,5')}>
              {(id, hint) => <Input id={id} inputMode="decimal" value={draft.budget} onChange={set('budget')} aria-invalid={Boolean(errors.budget)} aria-describedby={hint} />}
            </Field>
            {load && <Field label={tr('Équipe principale')}>
              {(id) => (
                <Select id={id} value={draft.team} onChange={set('team')}>
                  <option value="">—</option>
                  {options.teams.map((t) => (
                    <option key={t.id} value={t.id}>
                      {t.name}
                    </option>
                  ))}
                </Select>
              )}
            </Field>}
            {load && <Field label={tr('Charge (jours par mois)')} error={errors.days}>
              {(id, hint) => <Input id={id} inputMode="decimal" value={draft.days} onChange={set('days')} aria-invalid={Boolean(errors.days)} aria-describedby={hint} />}
            </Field>}
            <Field label={tr('Durée (mois)')} error={errors.months}>
              {(id, hint) => <Input id={id} inputMode="numeric" value={draft.months} onChange={set('months')} aria-invalid={Boolean(errors.months)} aria-describedby={hint} />}
            </Field>
          </div>
          {(patch || invalid) && (
            <div className="flex justify-end">
              <Button size="sm" disabled={invalid} onClick={() => patch && onPatch(patch)}>{tr('Enregistrer l\'estimation')}</Button>
            </div>
          )}
        </>
      ) : (
        <dl className="m-0 grid grid-cols-[auto_1fr] gap-x-4 gap-y-1.5">
          <dt className="text-muted">{tr('Budget')}</dt>
          <dd className="m-0 font-data">{euros(r.estimate_budget)}</dd>
          {load ? (<>
            <dt className="text-muted">{tr('Charge')}</dt>
            <dd className="m-0">
              {complete ? tr('{estimate_days_per_month} jours par mois pendant {estimate_months} mois ({name})', { estimate_days_per_month: r.estimate_days_per_month, estimate_months: r.estimate_months, name: r.estimate_team?.name }) : '—'}
            </dd>
          </>) : (<>
            <dt className="text-muted">{tr('Durée')}</dt>
            <dd className="m-0">{r.estimate_months ? tr('{months} mois', { months: r.estimate_months }) : '—'}</dd>
          </>)}
        </dl>
      )}
    </Card>
  )
}

function DecisionDialog({
  r,
  status,
  warning = null,
  onClose,
  onDone,
}: {
  r: RequestDetail
  status: RequestStatus | null
  warning?: string | null
  onClose: () => void
  onDone: (r: RequestDetail) => void
}) {
  const [comment, setComment] = useState('')
  const decide = async () => {
    const next = await api.requests.status(r.id, status as RequestStatus, comment.trim() || undefined)
    onDone(next)
    toast.success(tr('Demande {code} : {toLowerCase}', { code: formatCode('request', r.number) ?? '', toLowerCase: statusLabel[next.status].toLowerCase() }))
    setComment('')
  }
  if (!status) return null
  const required = needsComment(status)
  const intro: Partial<Record<RequestStatus, string>> = {
    rejected: tr('Expliquez au demandeur pourquoi : il recevra ce message.'),
    on_hold: tr('Dites ce qu’on attend pour reprendre l’instruction.'),
    accepted: tr('Le demandeur est prévenu. Vous pourrez ensuite créer le projet.'),
    withdrawn: tr('La demande sortira de la file des instructeurs.'),
  }
  const submitLabel: Record<RequestStatus, string> = {
    submitted: tr('Déposer la demande'),
    review: tr('Mettre en instruction'),
    arbitration: tr('Présenter à l’arbitrage'),
    accepted: tr('Accepter la demande'),
    rejected: tr('Refuser la demande'),
    on_hold: tr('Mettre en attente'),
    withdrawn: tr('Retirer la demande'),
  }
  const check = (): Issue[] => {
    const issues: Issue[] = []
    if (warning) issues.push({ text: warning })
    if (required && !comment.trim()) issues.push({ field: 'comment', text: tr('Le message au demandeur est à renseigner') })
    return issues
  }
  return (
    <FormShell
      variant="center"
      onClose={onClose}
      title={`${decisionLabel[status]} ${formatCode('request', r.number)}`}
      description={intro[status] ?? tr('Un mot pour le demandeur (facultatif).')}
      validate={check}
      onSubmit={decide}
      submitLabel={submitLabel[status]}
      dirty={Boolean(comment.trim())}
    >
      {warning && <p role="alert" className="m-0 rounded-ui-sm bg-swell/10 px-3 py-2 text-swell">{warning}</p>}
      <Field name="comment" label={tr('Message au demandeur')} required={required}>
        {(id, hint, invalid) => (
          <Textarea id={id} aria-describedby={hint} aria-invalid={invalid} rows={4} value={comment} maxLength={5000} onChange={(e) => setComment(e.target.value)} />
        )}
      </Field>
    </FormShell>
  )
}

function LaunchDialog({ r, open, onOpenChange }: { r: RequestDetail; open: boolean; onOpenChange: (o: boolean) => void }) {
  const qc = useQueryClient()
  const me = useMe()
  const templates = useQuery({ queryKey: ['templates'], queryFn: api.templates, enabled: open })
  const [template, setTemplate] = useState('simple')
  const [name, setName] = useState(r.title)
  // L'échéance souhaitée est une date de fin : le projet commence aujourd'hui (audit demandeur)
  const [start, setStart] = useState(localToday())
  // D10 : le responsable du projet, et la place du demandeur (référent métier, commanditaire)
  const people = useQuery({ queryKey: ['directory'], queryFn: api.directory, enabled: open, select: (d) => d.people })
  const [manager, setManager] = useState('')
  const [requesterRole, setRequesterRole] = useState<'contributor' | 'reader'>('contributor')
  const [sponsor, setSponsor] = useState(true)
  const launch = async () => {
    const project = await api.requests.project(r.id, {
      template_id: template,
      start_date: start,
      name: name.trim(),
      manager_id: manager || null,
      requester_role: requesterRole,
      requester_sponsor: sponsor,
    })
    qc.invalidateQueries({ queryKey: ['requests'] })
    qc.invalidateQueries({ queryKey: ['request', r.id] })
    qc.invalidateQueries({ queryKey: ['projects'] })
    toast.success(tr('Projet « {name} » créé', { name: project.name }))
    window.location.hash = projectPath(project.id)
  }
  const check = (): Issue[] => {
    const issues: Issue[] = []
    if (name.trim().length < 2) issues.push({ field: 'name', text: tr('Le nom du projet demande au moins 2 caractères') })
    if (!start) issues.push({ field: 'start_date', text: tr('Le début du projet est à renseigner') })
    return issues
  }
  const chosen = templates.data?.find((t) => t.id === template)
  return (
    <FormShell
      variant="center"
      open={open}
      onClose={() => onOpenChange(false)}
      title={tr('Créer le projet')}
      description={tr('Le projet reprend le besoin, le type, le thème, le budget estimé et l\'équipe de la demande {code}.', { code: formatCode('request', r.number) ?? '' })}
      validate={check}
      onSubmit={launch}
      submitLabel={tr('Créer le projet')}
      dirty={name !== r.title}
    >
      <Field name="name" label={tr('Nom du projet')} required>
        {(id, hint, invalid) => <Input id={id} aria-describedby={hint} aria-invalid={invalid} value={name} maxLength={200} onChange={(e) => setName(e.target.value)} />}
      </Field>
      <Field name="template_id" label={tr('Modèle')} hint={chosen ? tr('{description} · {weeks} semaines par défaut', { description: chosen.description, weeks: chosen.weeks }) : undefined}>
        {(id, hint) => (
          <Select id={id} aria-describedby={hint} value={template} onChange={(e) => setTemplate(e.target.value)}>
            {(templates.data ?? []).map((t) => (
              <option key={t.id} value={t.id}>
                {t.name}
              </option>
            ))}
          </Select>
        )}
      </Field>
      <Field name="start_date" label={tr('Début')} required hint={r.estimate_months ? tr('Durée reprise de l’estimation : {months} mois, à la place de celle du modèle', { months: r.estimate_months }) : undefined}>
        {(id, hint, invalid) => <Input id={id} aria-describedby={hint} aria-invalid={invalid} type="date" value={start} onChange={(e) => setStart(e.target.value)} />}
      </Field>
      <Field name="manager_id" label={tr('Responsable du projet')} hint={tr('Il monte le projet et le lance ; vous en restez responsable aussi.')}>
        {(id, hint) => (
          <Select id={id} aria-describedby={hint} value={manager} onChange={(e) => setManager(e.target.value)}>
            <option value="">{tr('Vous')}</option>
            {(people.data ?? []).filter((p) => p.id !== me.data?.user.id).map((p) => (
              <option key={p.id} value={p.id}>
                {p.name}
              </option>
            ))}
          </Select>
        )}
      </Field>
      {!r.mine && (
        <>
          <Field name="requester_role" label={tr('{requester_name} suit le projet', { requester_name: r.requester_name })}>
            {(id) => (
              <Select id={id} value={requesterRole} onChange={(e) => setRequesterRole(e.target.value as 'contributor' | 'reader')}>
                <option value="contributor">{tr('en référent métier : il écrit dans les échanges')}</option>
                <option value="reader">{tr('en lecture seule')}</option>
              </Select>
            )}
          </Field>
          <Checkbox name="requester_sponsor" label={tr('Commanditaire du projet : il garde la vue du budget et donne son accord aux écarts')} checked={sponsor} onChange={setSponsor} />
        </>
      )}
    </FormShell>
  )
}

async function exportRequests(rows: RequestRow[], filter: Filter, total: number) {
  try {
    await api.recordExport('requests-csv')
    const csv = toCsv([
      [tr('Numéro'), tr('Titre'), tr('Demandeur'), tr('Direction'), tr('Portefeuille'), tr('Urgence'), tr('Statut'), tr('Score'), tr('Critères notés'), tr('Budget estimé (€)'), tr('Déposée le')],
      ...rows.map((r) => [
        `${formatCode('request', r.number)}`,
        r.title,
        r.requester_name,
        r.org_unit?.name,
        r.portfolio?.name,
        urgencyLabel[r.urgency],
        statusLabel[r.status],
        r.score,
        r.score === null ? '' : r.scored < total ? `${r.scored}/${total} (provisoire)` : `${r.scored}/${total}`,
        r.estimate_budget,
        r.created_at.slice(0, 10),
      ]),
    ])
    download(csvBlob(csv), `${fileName(stem('demandes'), filter, localToday())}.csv`)
  } catch (e) {
    toast.error((e as Error).message)
  }
}
