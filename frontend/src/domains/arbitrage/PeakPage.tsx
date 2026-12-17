import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Fragment, useEffect, useMemo, useRef, useState, type DragEvent } from 'react'

import { api, type PeakAction, type PeakExtra, type PeakProject, type PeakScenario, type PeakView, type SavedScenario } from '../../api'
import { LockIcon } from '../portfolio/PortfolioPage'
import { replacedBaseline } from '../../lib/coherence'
import { Badge, Kbd } from '../../components/ui/Badge'
import { CodedName, CodeMark } from '../../components/ui/CodeMark'
import { coded } from '../../lib/codes'
import { Button } from '../../components/ui/Button'
import { Card, CardHeader, cardBox } from '../../components/ui/Card'
import { Field, Input, Textarea } from '../../components/ui/Field'
import { FormShell } from '../../components/ui/FormShell'
import type { Issue } from '../../lib/apiError'
import { Menu, MenuContent, MenuItem, MenuSeparator, MenuTrigger } from '../../components/ui/Menu'
import { toast } from '../../components/ui/toast'
import { cn } from '../../lib/cn'
import { conflictProjects } from '../../lib/conflictProjects'
import { dateTime, day, dotted, euros, localToday } from '../../lib/format'
import { changes, emptyScenario, friezeLabelled, loadTone, maskedRuns, move, needMoved, position, unplannableLabel, weeks } from '../../lib/peak'
import { hashParam, projectPath, teamPath } from '../../lib/router'
import { useMe } from '../../lib/session'
import { useHidden } from '../../lib/modules'
import { peakCandidate } from '../../lib/lineup'
import { ScreenHeader } from '../../components/ui/ScreenHeader'
import { TeamLoadCards } from './TeamLoadCards'
import { IconArrowBackUp, IconCheck } from '@tabler/icons-react'
import { Metric, Metrics } from '../../components/ui/Metrics'
import { DecisionsToRender } from './DecisionsToRender'
import { PeakScenarios, SaveScenarioDialog } from './PeakScenarios'
import { CONFLICT_DEFINITION, decodeContext, originLabel, projectsAtRisk, workshopHref } from '../../lib/decisionContext'
import { ByDevice } from '../../components/ui/ByDevice'
import { lang, monthsShort, tr } from '../../lib/i18n'
import { QueryState } from '../../components/ui/QueryState'
import { ProtectedMark } from '../../components/ui/ProtectedMark'
import { HelpFold } from '../../components/ui/HelpFold'

import { SuspendDialog, BoostDialog, InsertDialog, ReplaceFlow } from './PeakDialogs'
import { download } from '../../lib/download'
import { fileName, stem } from '../../lib/exports'
import { PeakBudget } from './PeakBudget'
const SHOWN = 24 // mois affichés sur la frise et la carte de charge
/** Une case équipe × mois de la carte de charge (le mois sur aaaa-mm, quel que soit son jour) */
const conflictKey = (team: string, month: string) => `${team}|${month.slice(0, 7)}`
const MONTHS = monthsShort()
const SHORT = lang() === 'en' ? monthsShort() : ['jan', 'fév', 'mar', 'avr', 'mai', 'juin', 'juil', 'août', 'sep', 'oct', 'nov', 'déc']
const monthLabel = (iso: string) => `${MONTHS[Number(iso.slice(5, 7)) - 1]} ${iso.slice(2, 4)}`
const stateLabel = {
  planned: tr('Planifié'),
  protected: tr('Dates protégées'),
  suspended: tr('Suspendu'),
  stopped: tr('Arrêté'),
  done: tr('Terminé'),
  unplannable: tr('Non planifiable'),
} as const
const actionLabel = { suspend: tr('Suspendu'), stop: tr('Arrêté'), resume: tr('Repris'), slow: tr('Ralenti') } as const

/** Une ligne de la frise : plan validé en pointillés, scénario en plein, écart coloré. */
function Lane({ p, first }: { p: Pick<PeakProject, 'start' | 'end' | 'baseline_start' | 'baseline_end' | 'state' | 'delta_weeks' | 'placed_until' | 'beyond_days'>; first: string }) {
  const bar = (start: string | null, end: string | null) =>
    start && end ? { left: position(start, first, SHOWN), width: Math.max(position(end, first, SHOWN, true) - position(start, first, SHOWN), 0.6) } : null
  const ref = bar(p.baseline_start, p.baseline_end)
  const now = bar(p.start, p.end)
  const tone = p.delta_weeks && p.delta_weeks > 0 ? 'rough' : p.delta_weeks && p.delta_weeks < 0 ? 'calm' : 'accent'
  return (
    <div className="relative h-7">
      {ref && (
        <div
          className="absolute top-0.5 h-6 rounded-full border-2 border-dashed border-muted/60"
          style={{ left: `${ref.left}%`, width: `${ref.width}%` }}
          title={tr('Plan validé : {day} → {day2}', { day: day(p.baseline_start), day2: day(p.baseline_end) })}
        />
      )}
      {now && (
        <div
          className={cn('absolute top-2 h-3 rounded-full transition-[left,width] duration-300', p.state === 'protected' && 'ring-2 ring-ink/70')}
          style={{ left: `${now.left}%`, width: `${now.width}%`, background: `var(--sl-${tone})` }}
          title={tr('Scénario : {day} → {day2}', { day: day(p.start), day2: day(p.end) })}
        />
      )}
      {!now && (
        <span className="absolute top-1 left-1 text-[length:var(--sl-text-min)] text-muted">
          {p.state === 'unplannable' ? unplannableLabel(p) : stateLabel[p.state]}
        </span>
      )}
    </div>
  )
}

function Delta({ value }: { value: number | null }) {
  if (value === null || value === 0) return <span className="text-muted">{weeks(value)}</span>
  return <span className={cn('font-data font-semibold', value > 0 ? 'text-rough' : 'text-calm')}>{weeks(value)}</span>
}


function ValidateDialog({
  open,
  count,
  hasExtras,
  slowed,
  onClose,
  onValidate,
  previous,
}: {
  open: boolean
  /** Plan de référence que la validation remplace (B-39 : la confirmation le nomme) */
  previous: PeakView['baseline']
  count: number
  hasExtras: boolean
  /** Projets ralentis dans le scénario : le ralentissement se simule, il ne se valide pas */
  slowed: string[]
  onClose: () => void
  onValidate: (reason: string) => Promise<unknown>
}) {
  const [reason, setReason] = useState('')
  const validate = (): Issue[] =>
    hasExtras || slowed.length > 0 ? [{ text: tr('Le scénario ne peut pas être validé en l’état : voir les remarques ci-dessus') }] : []
  return (
    <FormShell
      variant="center"
      open={open}
      onClose={onClose}
      title={tr('Valider l\'arbitrage')}
      description={`${tr('{count} changement{v} : les rangs et les suspensions sont appliqués, et le résultat devient le nouveau plan validé.', { count, v: count > 1 ? 's' : '' })} ${replacedBaseline(previous)}`}
      validate={validate}
      onSubmit={() => onValidate(reason)}
      submitLabel={tr('Valider et figer')}
    >
      {hasExtras && (
        <p className="m-0 rounded-ui-sm bg-swell/10 px-3 py-2 text-swell">{tr('Le scénario contient des projets hypothétiques : créez-les d\'abord (Nouveau projet), ou retirez-les, puis validez.')}</p>
      )}
      {slowed.length > 0 && (
        <p className="m-0 rounded-ui-sm bg-swell/10 px-3 py-2 text-swell">{tr('Le ralentissement est une simulation ({join}) : rien sur le projet ne l’enregistrerait. Décalez ses dates ou suspendez-le, puis validez.', { join: slowed.join(', ') })}</p>
      )}
      <Field name="reason" label={tr('Motif')} hint={tr('Il accompagne le plan validé et le journal : pourquoi cet arbitrage')}>
        {(id, hint, invalid) => (
          <Textarea id={id} aria-describedby={hint} aria-invalid={invalid} maxLength={1000} value={reason} onChange={(e) => setReason(e.target.value)} />
        )}
      </Field>
    </FormShell>
  )
}

/** Arbitrage (écran E5) : réordonner, suspendre, insérer, et voir l'impact aussitôt. */
type CapacityTarget = { team: PeakView['teams'][number]; month: string; index: number }

/** Capacité d'un mois (congés, renfort) : la capacité brute de l'équipe pour ce mois seul */
function CapacityDialog({ target, onClose }: { target: CapacityTarget | null; onClose: () => void }) {
  const qc = useQueryClient()
  const [days, setDays] = useState('')
  const [note, setNote] = useState('')
  const adjusted = target ? target.team.adjusted?.[target.month] : undefined
  useEffect(() => {
    if (!target) return
    setDays(String(adjusted?.days ?? target.team.gross))
    setNote(adjusted?.note ?? '')
  }, [target, adjusted])
  const save = useMutation({
    mutationFn: (value: number | null) =>
      api.peak.capacity({ team_id: target!.team.id, month: target!.month, days: value, note: note.trim() || null }),
    onSuccess: (_, value) => {
      qc.invalidateQueries({ queryKey: ['peak'] })
      qc.invalidateQueries({ queryKey: ['dashboard'] })
      toast.success(value === null ? tr('Capacité habituelle rétablie') : tr('Capacité du mois enregistrée'))
    },
  })
  const value = Number(days.replace(',', '.'))
  const valid = days.trim() !== '' && Number.isFinite(value) && value >= 0
  const net = valid && target ? Math.round(value * (1 - target.team.reserve_pct / 100)) : null
  const validate = (): Issue[] => (valid ? [] : [{ field: 'days', text: tr('La capacité du mois est à renseigner (un nombre de jours)') }])
  const back = () => {
    save.mutateAsync(null).then(onClose, (e: Error) => toast.error(e.message))
  }
  return (
    <FormShell
      variant="center"
      open={Boolean(target)}
      onClose={onClose}
      title={target ? `${target.team.name}, ${monthLabel(target.month)}` : tr('Capacité du mois')}
      description={target ? tr('Habituellement {gross} jours par mois. Congés, renfort, formation : la capacité de ce mois seul change.', { gross: target.team.gross }) : undefined}
      validate={validate}
      onSubmit={() => save.mutateAsync(Math.round(value))}
      submitLabel={tr('Enregistrer la capacité')}
      pending={save.isPending}
      extra={adjusted ? <Button variant="ghost" busy={save.isPending} onClick={back}>{tr('Revenir à {gross} jours', { gross: target?.team.gross })}</Button> : undefined}
    >
      <Field name="days" label={tr('Capacité brute du mois (jours)')} hint={net !== null ? tr('Soit {net} jours pour les projets, après {reserve_pct} % de réserve', { net, reserve_pct: target?.team.reserve_pct }) : undefined}>
        {(id, hint, invalid) => <Input id={id} aria-describedby={hint} aria-invalid={invalid} inputMode="numeric" value={days} onChange={(e) => setDays(e.target.value)} className="w-32" />}
      </Field>
      <Field name="note" label={tr('Motif')} hint={tr('Facultatif : congés d\'été, renfort d\'un prestataire…')}>
        {(id, hint, invalid) => <Input id={id} aria-describedby={hint} aria-invalid={invalid} value={note} maxLength={200} onChange={(e) => setNote(e.target.value)} />}
      </Field>
      {adjusted?.by && <p className="m-0 text-[length:var(--sl-text-small)] text-muted">{tr('Ajusté par {by}', { by: adjusted.by })}</p>}
    </FormShell>
  )
}

export function PeakPage() {
  const qc = useQueryClient()
  const base = useQuery({ queryKey: ['peak'], queryFn: api.peak.get, retry: false })
  // Arrivée depuis l'atelier pour « Préparer deux options » (A02) : les projets du signal sont
  // relus avec les droits de la personne, puis mis en évidence ; rien ne change dans le calcul
  const hash = window.location.hash
  const context = useMemo(() => decodeContext(hash.split('?')[1] ?? ''), [hash])
  const signal = useQuery({
    queryKey: ['peak-context', (context?.ids ?? []).join(',')],
    queryFn: () => api.peak.context(context?.ids ?? []),
    enabled: Boolean(context?.ids.length),
    retry: false,
  })
  const lit = useMemo(
    () => new Set((signal.data?.projects ?? []).flatMap((p) => [p.id, ...(p.top_id ? [p.top_id] : [])])),
    [signal.data],
  )
  const [scenario, setScenario] = useState<PeakScenario>(emptyScenario)
  const [view, setView] = useState<PeakView | null>(null)
  // Scénario enregistré ouvert : son nom reste affiché tant qu'on travaille dessus (#307, point 2)
  const [opened, setOpened] = useState<SavedScenario | null>(null)
  const [suspending, setSuspending] = useState<PeakProject | null>(null)
  const [inserting, setInserting] = useState(false)
  // « Remplacer par… » (0.5.2) : le projet à remplacer, puis la saisie à la main si besoin
  const [replacing, setReplacing] = useState<PeakProject | null>(null)
  const exportCurrent = useMutation({
    // Le scénario tel qu'à l'écran, même non enregistré ; le serveur n'en garde rien (0.5.2)
    mutationFn: () => api.peak.xlsxCurrent(scenario),
    onSuccess: (blob) => {
      download(blob, `${fileName(stem('arbitrage'), stem('scenarios'), localToday())}.xlsx`)
      toast.success(tr('Classeur Excel prêt'))
    },
    onError: (e: Error) => toast.error(tr('Export impossible : {message}', { message: e.message })),
  })
  const [validating, setValidating] = useState(false)
  const [allMonths, setAllMonths] = useState(false)
  const [capacityOf, setCapacityOf] = useState<CapacityTarget | null>(null)
  const [saving, setSaving] = useState(false)
  const [boosting, setBoosting] = useState(false)
  const [dragged, setDragged] = useState<string | null>(null)
  const [over, setOver] = useState<string | null>(null)
  const ticket = useRef(0)
  // Noms d'équipe en liens vers leur fiche (audit des liens 0.1.9), sauf module Équipes masqué
  const teamsShown = !useHidden(useMe().data).has('teams')

  const current = view ?? base.data ?? null

  // Arrivée depuis une demande (Lineup) : elle entre dans le scénario comme projet candidat,
  // après les projets en cours ; on peut ensuite la monter ou la retirer.
  const demande = useRef(hashParam('demande'))
  useEffect(() => {
    const id = demande.current
    if (!id || !base.data) return
    demande.current = null
    api.requests
      .get(id)
      .then((r) => {
        const extra = peakCandidate(r, base.data.projects.length + 1)
        if (!extra) return toast.error(tr('Estimation incomplète : équipe, charge et durée sont nécessaires'))
        setScenario((sc) => ({ ...sc, extras: [...sc.extras.filter((x) => x.key !== extra.key), extra] }))
        toast.success(tr('{name} ajoutée au scénario', { name: extra.name }))
      })
      .catch((e: Error) => toast.error(e.message))
  }, [base.data])
  const validated = useMemo(() => (base.data?.projects ?? []).map((p) => p.id), [base.data])
  const count = changes(scenario, validated)

  // Recalcul à chaque changement du scénario (léger délai pour regrouper les gestes rapides)
  useEffect(() => {
    if (!base.data) return
    if (count === 0) {
      setView(null)
      return
    }
    const mine = ++ticket.current
    const timer = setTimeout(async () => {
      try {
        const next = await api.peak.simulate(scenario)
        if (mine === ticket.current) {
          setView(next)
        }
      } catch (e) {
        toast.error((e as Error).message)
      }
    }, 40)
    return () => clearTimeout(timer)
  }, [scenario, base.data, count])

  const validate = useMutation({
    mutationFn: (reason: string) => api.peak.validate({ ...scenario, reason }),
    onSuccess: (next) => {
      qc.setQueryData(['peak'], next)
      qc.invalidateQueries({ queryKey: ['projects'] })
      qc.invalidateQueries({ queryKey: ['summary'] })
      setScenario(emptyScenario())
      setOpened(null)
      setView(null)
      setValidating(false)
      toast.success(tr('Arbitrage validé : nouveau plan validé'))
    },
  })

  if (!current)
    return (
      <QueryState query={base} shape="block" fallback={tr('L’arbitrage ne s’est pas chargé.')}>
        {() => null}
      </QueryState>
    )

  // L'ordre de référence est celui du scénario (les lignes affichées peuvent avoir un geste de retard)
  const order = scenario.order.length ? scenario.order : validated
  const reorder = (id: string, to: number) =>
    setScenario((sc) => {
      const now = sc.order.length ? sc.order : validated
      return { ...sc, order: move(now, now.indexOf(id), Math.max(0, Math.min(now.length - 1, to))) }
    })
  const act = (id: string, action: PeakAction | null) =>
    setScenario((s) => {
      const actions = { ...s.actions }
      if (action) actions[id] = action
      else delete actions[id]
      return { ...s, actions }
    })
  const first = current.months[0]
  const shownMonths = current.months.slice(0, SHOWN)
  // Carte de charge : douze mois d'abord (les suivants sont souvent vides), les vingt-quatre sur demande
  const heatMonths = allMonths ? shownMonths : shownMonths.slice(0, 12)
  const extrasByRank = new Map<number, PeakExtra[]>()
  for (const e of scenario.extras) extrasByRank.set(Math.min(e.rank, current.projects.length + 1), [...(extrasByRank.get(Math.min(e.rank, current.projects.length + 1)) ?? []), e])
  const runs = maskedRuns(current.projects, (index) => extrasByRank.has(index + 1))
  const s = current.summary
  const conflictCells = new Set(current.conflicts.map((c) => conflictKey(c.team, c.month)))
  const closeScenario = () => {
    setScenario(emptyScenario())
    setOpened(null)
  }
  const grid = 'grid grid-cols-[30px_minmax(0,240px)_minmax(0,1fr)_84px_36px] items-center gap-3'

  const drop = (e: DragEvent, targetId: string) => {
    e.preventDefault()
    if (dragged !== null) reorder(dragged, order.indexOf(targetId))
    setDragged(null)
    setOver(null)
  }

  // Revue du design (0.1.18) : les conflits, c'est le problème à résoudre : ils montent sous les
  // compteurs dès qu'il y en a ; sans conflit, la carte reste en bas avec « Aucun conflit »
  const conflictsCard = (
    <Card className="overflow-hidden">
      <CardHeader title={tr('Mois d’équipe en surcharge sur dates protégées')} count={current.conflicts.length || undefined} help={tr('{CONFLICT_DEFINITION} Le rang ne peut pas les résoudre : renégocier, renforcer ou sous-traiter.', { CONFLICT_DEFINITION })} />
      {current.conflicts.length === 0 && <p className="m-0 border-t border-line px-5 py-3 text-muted">{tr('Aucun conflit.')}</p>}
      {current.conflicts.slice(0, 12).map((c, i) => (
        <p key={i} className="m-0 border-t border-line px-5 py-2">
          {(() => {
            const team = teamsShown ? current.teams.find((t) => t.name === c.team) : undefined
            return team ? (
              <a href={teamPath(team.id)} className="font-semibold text-ink">
                {c.team}
              </a>
            ) : (
              <span className="font-semibold">{c.team}</span>
            )
          })()}
          , {monthLabel(c.month)} :{' '}
          <span className="font-data text-rough">{tr('+{n} jours', { n: Math.round(c.overflow) })}</span>
          <span className="block text-[length:var(--sl-text-small)] text-muted">
            {conflictProjects(c.projects, c.project_ids).map((x, k) => (
              <Fragment key={k}>
                {k > 0 && ', '}
                {/* Cible de 24 px au moins (WCAG 2.5.8, 0.8.5) : le lien seul sur sa ligne n'est pas dans une phrase */}
                {x.id ? <a href={projectPath(x.id)} className="inline-block py-1 text-muted"><CodeMark code={current.projects.find((q) => q.id === x.id)?.code} />{x.name}</a> : x.name}
              </Fragment>
            ))}
          </span>
        </p>
      ))}
    </Card>
  )

  const validateAction = {
    label: tr('Valider…'),
    disabled: !count || !current.can_validate,
    title: !current.can_validate ? tr('Réservé aux pilotes de toute l’organisation') : !count ? tr('Changez le scénario pour pouvoir le valider') : undefined,
    onSelect: () => setValidating(true),
  }
  // Au téléphone : une phrase d'état au lieu des chiffres (0.3.1, lot 3)
  const status = dotted([
    // Dates seulement (0.2.1, C4) : « aucun écart » se lisait aussi pour les montants, alors
    // que le besoin par exercice a pu bouger depuis la validation ; on le dit à côté
    !s.shifted && !s.delay_weeks && !s.gain_weeks ? tr('Aucun projet décalé par rapport au plan validé') : null,
    needMoved(current.budget, base.data?.budget) ? tr('besoin par exercice revu depuis la validation') : null,
    !s.conflicts ? tr('aucun conflit sur une date protégée') : null,
    !s.unplannable ? tr('tous les projets tiennent dans les 36 mois') : null,
  ])

  return (
    <div className="flex flex-col gap-5">
      <DecisionsToRender />
      {/* En-tête commun (0.3.1, lot 2) : un seul bouton plein, « Valider… », puis « … ». Au téléphone,
          « Valider » flotte en bas à droite, comme l'action principale de chaque écran (0.3.2, PR 4) */}
      <ScreenHeader
        title={tr('Arbitrage')}
        note={
          current.baseline
            ? tr('Plan validé du {dateTime}{v}{v2}.', { dateTime: dateTime(current.baseline.created_at), v: current.baseline.author ? `, ${current.baseline.author}` : '', v2: current.baseline.reason ? tr(' : « {reason} »', { reason: tr(current.baseline.reason) }) : '' })
            : tr('Aucun plan encore validé.')
        }
        primary={validateAction}
        primaryShort={tr('Valider')}
        primaryIcon={<IconCheck size={20} stroke={2} aria-hidden="true" />}
        secondary={[
          { label: tr('Enregistrer…'), disabled: !count || !current.can_simulate, onSelect: () => setSaving(true) },
          { label: tr('Insérer un projet'), onSelect: () => setInserting(true) },
          { label: tr('Exporter ce scénario (Excel)'), disabled: !count || !current.can_simulate || exportCurrent.isPending, onSelect: () => exportCurrent.mutate(), group: 'export' as const },
          { label: tr('Ajouter un renfort'), onSelect: () => setBoosting(true) },
          { label: tr('Atelier de décision'), href: workshopHref(context) },
          { label: tr('Décisions'), href: '#/decisions' },
          { label: tr('Réinitialiser'), disabled: !count, onSelect: closeScenario },
          {
            label: tr('Abandonner'),
            onSelect: () => {
              closeScenario()
              window.location.hash = '#/'
            },
          },
        ]}
      >
        {count > 0 && !opened && (
          <Badge tone="accent" className="w-fit">{tr('Scénario en cours : {count} changement{v}, non enregistré', { count, v: count > 1 ? 's' : '' })}</Badge>
        )}
      </ScreenHeader>

      {opened && (
        <section aria-label={tr('Scénario ouvert')} className="flex flex-wrap items-center justify-between gap-x-5 gap-y-2 rounded-ui border border-accent/40 bg-accent-soft px-5 py-3">
          <div className="flex min-w-0 flex-col gap-0.5">
            <span className="text-[length:var(--sl-text-min)] text-muted">{tr('Scénario ouvert')}</span>
            <span className="text-[length:var(--sl-text)] font-semibold">{opened.name}</span>
            <span className="text-[length:var(--sl-text-small)] text-muted">
              {dotted([opened.note, tr('{count} changement{v} par rapport au plan validé', { count, v: count > 1 ? 's' : '' })])}
            </span>
          </div>
          <Button size="sm" variant="secondary" onClick={closeScenario}>{tr('Fermer le scénario')}</Button>
        </section>
      )}

      {(scenario.boosts ?? []).length > 0 && (
        <section aria-label={tr('Renforts du scénario')} className="flex flex-wrap items-center gap-2">
          <span className="text-muted">{tr('Renforts du scénario :')}</span>
          {(scenario.boosts ?? []).map((b) => (
            <span key={b.key} className="flex items-center gap-1.5 rounded-full border border-line-strong bg-surface py-1 pr-1 pl-3 text-[length:var(--sl-text-small)]">{tr('{v}{name} +{days_per_month} jours × {months} mois dès {monthLabel}{v2}', { v: b.label ? `${b.label} · ` : '', name: current.teams.find((t) => t.id === b.team_id)?.name, days_per_month: b.days_per_month, months: b.months, monthLabel: monthLabel(b.start), v2: b.daily_rate ? ` · ${euros(b.days_per_month * b.months * b.daily_rate)}` : '' })}<button
                type="button"
                aria-label={tr('Retirer ce renfort')}
                className="flex size-7 items-center justify-center rounded-full text-muted hover:bg-sunken hover:text-ink"
                onClick={() => setScenario((sc) => ({ ...sc, boosts: (sc.boosts ?? []).filter((x) => x.key !== b.key) }))}
              >
                ×
              </button>
            </span>
          ))}
        </section>
      )}

      {context && (
        <section aria-label={tr('Signal d’origine')} className="flex flex-col gap-1 rounded-ui border border-swell/50 bg-swell/10 px-5 py-3">
          <span className="font-semibold">{tr('Signal de {originLabel}{v}{v2}.', { originLabel: originLabel[context.from], v: signal.data ? ` : ${projectsAtRisk(signal.data.projects.length)}` : '', v2: signal.data && signal.data.projects.length > 0 ? tr(' ({join}), mis en évidence ci-dessous', { join: signal.data.projects.map((p) => p.name).join(', ') }) : '' })}</span>
          <span className="text-muted">{tr('Préparez une option (rang, suspension, renfort) puis « Enregistrer… », puis une seconde : l’atelier les comparera.')}{' '}<a href={workshopHref(context)}>{tr('Revenir à l’atelier')}</a>
          </span>
        </section>
      )}

      {/* Revue du design (0.1.18, règle 7) : un compteur à zéro ne prend pas la place d'un chiffre ;
          les écarts nuls se disent en une phrase, seuls les chiffres qui comptent restent en relevé */}
      {s.shifted || s.delay_weeks || s.gain_weeks || s.conflicts || s.unplannable ? (
        <Metrics label={tr('Impact')} className="max-lg:hidden">
          {s.conflicts > 0 && <Metric label={tr('Mois d’équipe en surcharge')} value={String(s.conflicts)} tone="rough" note={tr('sur dates protégées : une équipe, un mois en surcharge')} />}
          {s.shifted > 0 && <Metric label={tr('Projets décalés')} value={String(s.shifted)} note={tr('par rapport au plan validé')} />}
          {s.delay_weeks > 0 && <Metric label={tr('Retard cumulé')} value={tr('+{n} sem.', { n: s.delay_weeks })} tone="rough" />}
          {s.gain_weeks > 0 && <Metric label={tr('Gain cumulé')} value={tr('−{n} sem.', { n: s.gain_weeks })} tone="calm" />}
          {s.unplannable > 0 && (
            <Metric
              label={tr('Non planifiables')}
              value={String(s.unplannable)}
              tone="rough"
              note={s.unplannable_extras ? tr('dans les 36 mois, dont {unplannable_extras} demande{v} insérée{v2}', { unplannable_extras: s.unplannable_extras, v: s.unplannable_extras > 1 ? 's' : '', v2: s.unplannable_extras > 1 ? 's' : '' }) : tr('dans les 36 mois')}
            />
          )}
        </Metrics>
      ) : null}
      <p className="m-0 text-muted max-lg:hidden">{status}</p>
      {/* Téléphone : une seule phrase, les chiffres y sont dits plutôt que mis en relevé */}
      <p className="sl-lead sl-keep lg:hidden">
        {dotted([
          s.shifted > 0 ? tr('{n} projets décalés', { n: s.shifted }) : null,
          s.delay_weeks > 0 ? tr('+{n} sem.', { n: s.delay_weeks }) : null,
          s.gain_weeks > 0 ? tr('−{n} sem.', { n: s.gain_weeks }) : null,
          s.conflicts > 0 ? tr('{n} mois d’équipe en surcharge', { n: s.conflicts }) : null,
          s.unplannable > 0 ? tr('{n} non planifiables', { n: s.unplannable }) : null,
          status,
        ])}
      </p>

      {current.conflicts.length > 0 && conflictsCard}

      <Card className="overflow-hidden">
        {/* Deux mesures, deux noms (choix du 15 novembre) : ici la charge après arbitrage, au
            tableau de bord la charge demandée aux dates prévues */}
        <CardHeader
          title={tr('Charge après arbitrage')}
          subtitle={tr('en % de la capacité, par équipe et par mois')}
          mobileSubtitle
          help={tr('Capacité nette de la réserve pour l\'activité courante. Ce qui dépasse la capacité est repoussé : une équipe saturée reste à 100 %.{v}', { v: current.can_validate ? tr(' Cliquez un mois pour ajuster la capacité (congés, renfort).') : '' })}
          actions={
            shownMonths.length > 12 && (
              <Button size="sm" variant="ghost" onClick={() => setAllMonths((v) => !v)}>
                {allMonths ? tr('Voir 12 mois') : tr('Voir les {n} mois', { n: shownMonths.length })}
              </Button>
            )
          }
        />
        {/* Téléphone : une carte par équipe sur six mois (0.3.1, lot 3) ; le tableau reste à l'ordinateur */}
        <TeamLoadCards
          teams={current.teams}
          months={shownMonths}
          label={monthLabel}
          conflicts={conflictCells}
          teamHref={(t) => (teamsShown ? teamPath(t.id) : null)}
          onAdjust={current.can_validate ? (team, month, index) => setCapacityOf({ team, month, index }) : undefined}
        />
        <div role="region" tabIndex={0} aria-label={tr('Charge par équipe et par mois, tableau défilant')} className="overflow-x-auto max-lg:hidden">
          <table className={cn('w-full border-collapse text-[length:var(--sl-text-min)]', allMonths ? 'min-w-[900px]' : 'min-w-[640px]')}>
            <caption className="sr-only">{tr('Charge par équipe et par mois')}</caption>
            <thead>
              <tr>
                <th className="w-64 border-t border-line px-4 py-2 text-left font-normal text-muted">{tr('Équipe')}</th>
                {heatMonths.map((m) => (
                  <th key={m} className="border-t border-line px-0.5 py-2 text-center font-normal text-muted">
                    {SHORT[Number(m.slice(5, 7)) - 1]}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {current.teams.map((t) => (
                <tr key={t.id}>
                  <td className="border-t border-line px-4 py-1.5">
                    {t.aggregate ? (
                      // Responsable d'équipe (N22) : les autres équipes, en un seul total
                      <span className="font-medium">{tr('Autres équipes')}</span>
                    ) : teamsShown ? (
                      <a href={teamPath(t.id)} className="font-medium text-ink">
                        {t.name}
                      </a>
                    ) : (
                      <span className="font-medium">{t.name}</span>
                    )}
                    <span className="block text-muted">
                      {t.aggregate
                        ? t.aggregate > 1
                          ? tr('total de {n} équipes, {round} jours par mois', { n: t.aggregate, round: Math.round(t.capacity) })
                          : tr('total d’une équipe, {round} jours par mois', { round: Math.round(t.capacity) })
                        : t.recurring_days
                        ? tr('{round} jours par mois ({gross} − {reserve_pct} % − {recurring} jours récurrents)', { round: Math.round(t.capacity), gross: t.gross, reserve_pct: t.reserve_pct, recurring: t.recurring_days })
                        : tr('{round} jours par mois ({gross} − {reserve_pct} %)', { round: Math.round(t.capacity), gross: t.gross, reserve_pct: t.reserve_pct })}
                    </span>
                  </td>
                  {heatMonths.map((m, i) => {
                    const load = t.load[i] ?? 0
                    const cap = t.months_capacity?.[i] ?? t.capacity
                    const tone = loadTone(load, cap)
                    const adj = t.adjusted?.[m]
                    const Cell = current.can_validate ? 'button' : 'div'
                    const clash = conflictCells.has(conflictKey(t.name, m))
                    return (
                      <td key={m} className="border-t border-line p-0.5">
                        <Cell
                          {...(current.can_validate ? { type: 'button' as const, onClick: () => setCapacityOf({ team: t, month: m, index: i }) } : {})}
                          title={tr('{name}, {monthLabel} : {round} jours sur {round2}{v}', { name: t.aggregate ? tr('Autres équipes') : t.name, monthLabel: monthLabel(m), round: Math.round(load), round2: Math.round(cap), v: adj ? tr(' · capacité ajustée à {days} jours bruts{v}', { days: adj.days, v: adj.note ? ` (${adj.note})` : '' }) : '' }) + (clash ? tr(' · conflit sur une date protégée') : '')}
                          className={cn(
                            'relative flex h-8 w-full items-center justify-center rounded-ui-xs font-data text-[length:var(--sl-text-small)]',
                            current.can_validate && 'cursor-pointer hover:ring-1 hover:ring-line-strong',
                            tone === 'empty' && 'bg-sunken/40 text-muted/40',
                            tone === 'calm' && 'bg-calm/15 text-ink',
                            tone === 'swell' && 'bg-swell/20 text-ink',
                            tone === 'rough' && 'bg-rough/25 font-semibold text-ink',
                            clash && 'ring-2 ring-inset ring-rough',
                          )}
                        >
                          {tone === 'empty' ? '·' : `${Math.round((load / (cap || 1)) * 100)}`}
                          {adj && <span role="img" aria-label={tr('capacité ajustée')} className="absolute right-0.5 top-0.5 size-1.5 rounded-full bg-accent" />}
                        </Cell>
                      </td>
                    )
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {/* La légende en repères, plus en phrase (règle 8) */}
        <p className="m-0 flex flex-wrap items-center gap-x-5 gap-y-1 border-t border-line px-5 py-2 text-[length:var(--sl-text-min)] text-muted">
          <span className="inline-flex items-center gap-1.5"><span aria-hidden="true" className="size-3 rounded-ui-xs bg-calm/15" />{tr('marge')}</span>
          <span className="inline-flex items-center gap-1.5"><span aria-hidden="true" className="size-3 rounded-ui-xs bg-swell/20" />{tr('plus de 85 %')}</span>
          <span className="inline-flex items-center gap-1.5"><span aria-hidden="true" className="size-3 rounded-ui-xs bg-rough/25" />{tr('surcharge')}</span>
          <span className="inline-flex items-center gap-1.5"><span aria-hidden="true" className="size-3 rounded-ui-xs ring-2 ring-inset ring-rough" />{tr('conflit sur une date protégée')}</span>
          <span className="inline-flex items-center gap-1.5"><span aria-hidden="true" className="size-1.5 rounded-full bg-accent" />{tr('mois ajusté')}</span>
        </p>
      </Card>

      {current.hypotheses && current.hypotheses.length > 0 && (
        <details className={`${cardBox} px-5 py-3 [&[open]>summary]:mb-2`}>
          <summary className="cursor-pointer font-semibold">{tr('Hypothèses du calcul')}{current.coverage && ' '}{current.coverage && (
              <span className="font-normal text-muted">{tr('· charge déclarée pour {with_load} projet{v} sur {projects} ({share} %)', { with_load: current.coverage.with_load, v: current.coverage.with_load > 1 ? 's' : '', projects: current.coverage.projects, share: current.coverage.share })}</span>
            )}
            {current.hypotheses.some((h) => h.warn) && <Badge tone="swell" className="ml-2">{tr('à vérifier')}</Badge>}
          </summary>
          <ul className="m-0 flex list-none flex-col gap-1 p-0">
            {current.hypotheses.map((h) => (
              <li key={h.key} className={cn('flex gap-2', h.warn ? 'text-swell' : 'text-muted')}>
                <span aria-hidden="true">{h.warn ? '!' : '·'}</span>
                <span className={h.warn ? 'text-ink' : undefined}>{h.text}</span>
              </li>
            ))}
          </ul>
        </details>
      )}

      {/* Un responsable d'équipe (E12) lit et simule, sans scénario enregistré */}
      {base.data?.can_simulate && (
        <PeakScenarios
          base={base.data}
          onOpen={(saved) => {
            setScenario(saved.scenario)
            setOpened(saved)
            toast.success(tr('Scénario « {name} » ouvert', { name: saved.name }))
          }}
        />
      )}

      <Card className="overflow-hidden">
        <CardHeader
          title={tr('Ordre de service')}
          subtitle={<ByDevice pointer={tr('Glissez une ligne, ou utilisez ↑ ↓ : les dates protégées passent d\'abord, puis le rang')} touch={tr('↑ ↓ changent l\'ordre : les dates protégées passent d\'abord, puis le rang')} />}
        />
        <div role="region" tabIndex={0} aria-label={tr('Ordre de service, tableau défilant')} className="overflow-x-auto">
          <div className="min-w-[900px]">
            <div className={cn(grid, 'border-t border-line px-4 py-2 text-[length:var(--sl-text-min)] tracking-wide text-muted uppercase')}>
              <span>{tr('Rang')}</span>
              <span>{tr('Projet')}</span>
              <div className="relative h-5">
                {friezeLabelled(shownMonths).map((i) => (
                  <span key={shownMonths[i]} className="absolute top-0 border-l border-line pl-1 normal-case" style={{ left: `${(i / SHOWN) * 100}%` }}>
                    {monthLabel(shownMonths[i])}
                  </span>
                ))}
              </div>
              <span className="text-right">{tr('Écart')}</span>
              <span />
            </div>
            {current.projects.map((p, index) => {
              // Projets non visibles qui se suivent : une seule ligne (rejeu du 18/11)
              const run = runs[index]
              if (run.hidden) return null
              const action = scenario.actions[p.id]
              const replacedBy = scenario.extras.find((e) => e.replaces === p.id)
              const moved = validated[index] !== p.id
              return (
                <Fragment key={p.id}>
                  {(extrasByRank.get(index + 1) ?? []).map((e) => {
                    const placed = current.extras.find((x) => x.key === e.key)
                    return (
                      <div key={e.key} className={cn(grid, 'border-t border-dashed border-accent/40 bg-accent/5 px-4 py-2')}>
                        <span className="font-data text-accent">+</span>
                        <span className="flex min-w-0 flex-col">
                          <span className="truncate font-semibold" title={e.name}>{e.name}</span>
                          <span className="text-[length:var(--sl-text-min)] text-accent">
                            {e.replaces ? tr('Remplace « {name} »', { name: coded(current.projects.find((x) => x.id === e.replaces) ?? { name: tr('Projet non visible') }) }) : tr('Hypothétique · {days_per_month} jours × {months} mois', { days_per_month: e.days_per_month, months: e.months })}
                            {e.budget ? ` · ${euros(e.budget)}` : ''}
                          </span>
                        </span>
                        <Lane p={{ start: placed?.start ?? null, end: placed?.end ?? null, baseline_start: null, baseline_end: null, state: placed?.state ?? 'planned', delta_weeks: null }} first={first} />
                        <span className="text-right text-[length:var(--sl-text-small)] text-muted">{placed?.start ? day(placed.start, false) : ''}</span>
                        {/* Un remplacement se défait en un geste : le projet reprend sa place */}
                        <Button
                          size="sm"
                          variant="ghost"
                          aria-label={e.replaces ? tr('Défaire le remplacement par {name}', { name: e.name }) : tr('Retirer {name} du scénario', { name: e.name })}
                          title={e.replaces ? tr('Défaire') : undefined}
                          onClick={() => setScenario((sc) => ({ ...sc, extras: sc.extras.filter((x) => x.key !== e.key) }))}
                        >
                          {e.replaces ? <IconArrowBackUp size={16} aria-hidden="true" /> : '×'}
                        </Button>
                      </div>
                    )
                  })}
                  <div
                    draggable
                    onDragStart={(e) => {
                      e.dataTransfer.setData('text/plain', p.id)
                      e.dataTransfer.effectAllowed = 'move'
                      setDragged(p.id)
                    }}
                    onDragOver={(e) => {
                      e.preventDefault()
                      e.dataTransfer.dropEffect = 'move'
                      setOver(p.id)
                    }}
                    onDragLeave={() => setOver(null)}
                    onDrop={(e) => drop(e, p.id)}
                    onDragEnd={() => {
                      setDragged(null)
                      setOver(null)
                    }}
                    className={cn(
                      grid,
                      'border-t border-line px-4 py-2 transition-colors max-lg:min-h-[var(--sl-row-touch)]',
                      moved && 'bg-accent/5',
                      lit.has(p.id) && 'bg-swell/10',
                      over === p.id && dragged !== p.id && 'border-t-2 border-t-accent',
                      dragged === p.id && 'opacity-50',
                    )}
                  >
                    <span className="flex flex-col items-center leading-none">
                      <span className="cursor-grab font-data text-muted select-none active:cursor-grabbing" aria-hidden="true" title={tr('Glisser pour déplacer')}>
                        ⋮⋮
                      </span>
                      <span className={cn('font-data', moved ? 'font-semibold text-accent' : 'text-muted')}>{run.count > 1 ? `${p.rank}–${run.lastRank}` : p.rank}</span>
                    </span>
                    <span className="flex min-w-0 flex-col gap-0.5">
                      {p.masked ? (
                        <span className="flex items-center gap-1.5 text-muted" title={tr('Projet confidentiel, réservé à son équipe')}>
                          <LockIcon size={12} /> {run.count > 1 ? tr(p.name === 'Projet confidentiel' ? '{n} projets confidentiels' : '{n} projets non visibles', { n: run.count }) : tr(p.name)}
                          {p.name === 'Projet confidentiel' && <span className="sr-only">{' '}{tr('(réservé à son équipe)')}</span>}
                        </span>
                      ) : (
                        <a href={projectPath(p.id)} className="min-w-0 font-semibold text-ink no-underline hover:text-accent" title={p.name}>
                          <CodedName code={p.code} name={p.name} fixed />
                        </a>
                      )}
                      <span className="flex flex-wrap items-center gap-1 text-[length:var(--sl-text-min)] text-muted">
                        {p.children > 0 && <span>{tr('{children} sous-projets', { children: p.children })}</span>}
                        {lit.has(p.id) && <Badge tone="rough">{tr('Signal')}</Badge>}
                        {p.protected && <ProtectedMark label={tr('Date protégée')} />}
                        {action && <Badge tone="accent">{actionLabel[action.action]}{action.until ? ` → ${day(action.until, false)}` : ''}</Badge>}
                        {replacedBy && <Badge tone="accent">{tr('Remplacé par {name}', { name: replacedBy.name })}</Badge>}
                        {!action && p.status !== 'active' && <Badge>{stateLabel[p.state]}</Badge>}
                        {p.no_load && <span title={tr('Aucune charge déclarée : il ne consomme pas de capacité')}>{tr('sans charge')}</span>}
                        {p.after && p.after.length > 0 && (
                          <span title={tr('Dépendance fin → début : ne démarre qu\'après la fin de ces projets')}>{tr('après {join}', { join: p.after.map((x) => x.name).join(', ') })}</span>
                        )}
                      </span>
                    </span>
                    {p.masked ? (
                      <span className="text-[length:var(--sl-text-min)] text-muted">{tr('Dates non communiquées ; sa charge compte dans la capacité')}</span>
                    ) : (
                      <Lane p={p} first={first} />
                    )}
                    <span className="text-right">
                      <Delta value={p.delta_weeks} />
                      {p.protected_risk && (p.delta_weeks ?? 0) <= 0 && (
                        <span className="block whitespace-nowrap text-[length:var(--sl-text-min)] text-rough" title={tr('L’écart ci-dessus se mesure au plan validé ; la date protégée se mesure à sa date due.')}>{tr('date protégée menacée')}</span>
                      )}
                    </span>
                    <Menu>
                      <MenuTrigger asChild>
                        <Button size="sm" variant="ghost" className="min-h-11 min-w-11 justify-center" aria-label={tr('Actions pour {name}', { name: p.name })}>
                          ⋯
                        </Button>
                      </MenuTrigger>
                      <MenuContent>
                        <MenuItem onSelect={() => reorder(p.id, order.indexOf(p.id) - 1)}>{tr('Monter d\'un rang')}</MenuItem>
                        <MenuItem onSelect={() => reorder(p.id, order.indexOf(p.id) + 1)}>{tr('Descendre d\'un rang')}</MenuItem>
                        <MenuItem onSelect={() => reorder(p.id, 0)}>{tr('Passer en tête')}</MenuItem>
                        <MenuSeparator />
                        <MenuItem onSelect={() => setSuspending(p)}>{tr('Suspendre…')}</MenuItem>
                        <MenuItem onSelect={() => act(p.id, { action: 'slow' })}>{tr('Ralentir de moitié (simulation)')}</MenuItem>
                        <MenuItem onSelect={() => act(p.id, { action: 'stop' })}>{tr('Arrêter')}</MenuItem>
                        {!replacedBy && p.state !== 'stopped' && <MenuItem onSelect={() => setReplacing(p)}>{tr('Remplacer par…')}</MenuItem>}
                        {p.status !== 'active' && <MenuItem onSelect={() => act(p.id, { action: 'resume' })}>{tr('Reprendre')}</MenuItem>}
                        {action && (
                          <>
                            <MenuSeparator />
                            <MenuItem onSelect={() => act(p.id, null)}>{tr('Annuler cette action')}</MenuItem>
                          </>
                        )}
                      </MenuContent>
                    </Menu>
                  </div>
                </Fragment>
              )
            })}
            {(extrasByRank.get(current.projects.length + 1) ?? []).map((e) => (
              <div key={e.key} className={cn(grid, 'border-t border-dashed border-accent/40 bg-accent/5 px-4 py-2')}>
                <span className="font-data text-accent">+</span>
                <span className="truncate font-semibold" title={e.name}>{e.name}</span>
                <span className="text-muted">{tr('Hypothétique, en dernier rang')}</span>
                <span />
                <Button size="sm" variant="ghost" aria-label={tr('Retirer {name}', { name: e.name })} onClick={() => setScenario((sc) => ({ ...sc, extras: sc.extras.filter((x) => x.key !== e.key) }))}>
                  ×
                </Button>
              </div>
            ))}
          </div>
        </div>
        <HelpFold id="arbitrage" className="border-t border-line px-4 py-2.5">
          {tr('Réordonnez, suspendez ou insérez un projet : l\'impact se recalcule aussitôt.')}{' '}
          {tr('Pointillés : plan validé · barre pleine : scénario (rouge en retard, vert en avance) · contour foncé : dates protégées, tenues quoi qu\'il arrive. Au clavier :')}{' '}<Kbd>{tr('Tab')}</Kbd>{' '}{tr('jusqu\'au menu ⋯ d\'un projet.')}
        </HelpFold>
      </Card>


      <div className="sl-blocs grid gap-5 lg:grid-cols-2">
        {current.conflicts.length === 0 && conflictsCard}
        {current.dependencies && current.dependencies.length > 0 && (
          <Card className="overflow-hidden lg:col-span-2">
            <CardHeader title={tr('Dépendances non tenues')} subtitle={tr('Le moteur ne déplace pas un projet commencé ou à dates protégées : à régler dans les projets')} />
            {current.dependencies.map((d, i) => (
              <p key={i} className="m-0 border-t border-line px-5 py-2">
                <CodedName code={d.project_code} name={d.project} className="font-semibold" />{' '}{tr('après')}{' '}<CodedName code={d.after_code} name={d.after} className="font-semibold" />
                <span className="block text-[length:var(--sl-text-small)] text-muted">{tr(d.text)}</span>
              </p>
            ))}
          </Card>
        )}
        <PeakBudget
          current={current}
          now={base.data?.budget}
          open={view !== null}
          extras={scenario.extras}
          onBudget={(key, budget) => setScenario((sc) => ({ ...sc, extras: sc.extras.map((x) => (x.key === key ? { ...x, budget } : x)) }))}
        />
      </div>

      <CapacityDialog target={capacityOf} onClose={() => setCapacityOf(null)} />
      <SuspendDialog
        project={suspending}
        onClose={() => setSuspending(null)}
        onDone={(a) => {
          if (suspending) act(suspending.id, a)
          setSuspending(null)
        }}
      />
      {inserting && (
        <InsertDialog
          view={current}
          open={inserting}
          onClose={() => setInserting(false)}
          onAdd={(e) => {
            setScenario((sc) => ({ ...sc, extras: [...sc.extras, e] }))
            setInserting(false)
          }}
        />
      )}
      <ReplaceFlow
        view={current}
        project={replacing}
        onClose={() => setReplacing(null)}
        onAdd={(e) => setScenario((sc) => ({ ...sc, extras: [...sc.extras.filter((x) => x.key !== e.key && x.replaces !== e.replaces), e] }))}
      />
      {boosting && (
        <BoostDialog
          view={current}
          open={boosting}
          onClose={() => setBoosting(false)}
          onAdd={(b) => {
            setScenario((sc) => ({ ...sc, boosts: [...(sc.boosts ?? []), b] }))
            setBoosting(false)
          }}
        />
      )}
      <SaveScenarioDialog open={saving} scenario={scenario} onClose={() => setSaving(false)} />
      <ValidateDialog
        open={validating}
        previous={current.baseline}
        count={count}
        hasExtras={scenario.extras.length > 0}
        slowed={current.projects.filter((p) => scenario.actions[p.id]?.action === 'slow').map((p) => p.name)}
        onClose={() => setValidating(false)}
        // Confirmation : ValidateDialog nomme le plan de référence remplacé
        onValidate={(reason) => validate.mutateAsync(reason)}
      />
    </div>
  )
}
