import { useQuery, useQueryClient } from '@tanstack/react-query'
import { ProgrammeTimeline } from './ProgrammeTimeline'
import { ScrumTimeline } from './ScrumTimeline'
import { useEffect, useMemo, useRef, useState } from 'react'

import { api, ApiError } from '../../api'
import { Kbd } from '../../components/ui/Badge'
import { Button, linkButton, ToggleButton } from '../../components/ui/Button'
import { Card } from '../../components/ui/Card'
import { EmptyState } from '../../components/ui/EmptyState'
import { Select } from '../../components/ui/Field'
import { Segmented } from '../../components/ui/Tabs'
import { toast } from '../../components/ui/toast'
import { QueryState } from '../../components/ui/QueryState'
import { ScreenHeader } from '../../components/ui/ScreenHeader'
import { Loading } from '../../components/ui/Skeleton'
import { ProjectSubHead } from '../../components/ProjectTabs'
import { TaskSheet, type SheetTask } from '../../components/TaskSheet'
import { storePlan } from '../../lib/planCache'
import { ExportPlanMenu } from './ExportMenu'
import { SaveAsTemplate } from './SaveAsTemplate'
import { ColumnsMenu } from './ColumnsMenu'
import { readExtra, storeExtra, type ExtraKey } from '../../gantt/sheetColumns'
import { dateOf, dayOf, newTaskDay } from '../../gantt/adapter'
import { assigneeOptions } from '../../gantt/assignees'
import { GanttChart, type Scale } from '../../gantt/GanttChart'
import { EXCEPTIONAL_STRIPES } from '../../gantt/GanttMarks'
import { brokenMilestones, end, type Task } from '../../gantt/schedule'
import { usePlan } from '../../gantt/usePlan'
import { day, localToday } from '../../lib/format'
import { leaves } from '../../lib/portfolio'
import { cn } from '../../lib/cn'
import { usePreferences } from '../../lib/preferences'
import { hashParam, planPath } from '../../lib/router'
import { closeHashParam, openHashParam, useHashParam } from '../../lib/sheetParam'
import { useMe } from '../../lib/session'
import { ByDevice } from '../../components/ui/ByDevice'
import { PlanOutline } from './PlanOutline'
import { MultiPlanning, useMultiPlan } from './MultiPlanning'
import { useHidden } from '../../lib/modules'
import { scopeFromHash, worthMulti } from '../../lib/multiPlan'

/** Les deux vues de l'entrée Planning quand le Gantt multi-projets est proposé (0.4.1) */
const VIEWS = [
  ['one', tr('Un projet')],
  ['multi', tr('Plusieurs projets')],
] as const
import { COMPACT_GANTT_QUERY, LANDSCAPE_PHONE_QUERY, matches, rotationStep, useCompactGantt, useMediaQuery, useMobile, usePhone } from '../../lib/breakpoint'
import { tr } from '../../lib/i18n'
import { showHistoryControls } from '../../lib/pageGuard'
import { registerPrimary } from '../../lib/pageActions'
import { useHashTick } from '../../components/SideNav'

const scales = [
  ['day', tr('Jour')],
  ['week', tr('Semaine')],
  ['month', tr('Mois')],
] as const

function useRowHeight(): number {
  const { style, density } = usePreferences()
  if (style === 'tech') return density === 'compact' ? 30 : 40
  return density === 'compact' ? 36 : 52
}

/** Onglet Planning : la frise pour un projet Scrum (lot CD), le Gantt sinon. */
export function PlanOrTimeline({ id }: { id: string }) {
  const project = useQuery({ queryKey: ['project', id], queryFn: () => api.project.get(id) })
  // Projet invisible ouvert par son adresse : « introuvable », sans remonter le Gantt qui relançait
  // la même requête en boucle (audit prestataire, C3)
  const missing = project.error instanceof ApiError && project.error.status === 404
  if (!project.data)
    return project.isError && !missing ? (
      <ProjectPlanPage id={id} />
    ) : (
      <QueryState query={project} shape="table" fallback={tr('Le planning ne s’est pas chargé.')}>
        {() => null}
      </QueryState>
    )
  return project.data.method === 'scrum' && !project.data.access.vendor_view ? <ScrumTimeline id={id} /> : <ProjectPlanPage id={id} />
}

/** Planning d'un projet : Gantt enregistré, annulation persistée. */
/** `embedded` : dans l'entrée Planning, qui porte déjà le titre (en-tête commun, 0.4.0, plan § 4) */
export function ProjectPlanPage({ id, embedded = false }: { id: string; embedded?: boolean }) {
  const { query, origin, h, saving, commit, undo, redo, add, remove, reorder, applyTemplate } = usePlan(id)
  const me = useMe().data
  // Ses propres tâches, mises en évidence dans le planning (E9) : affectée ou responsable
  const mine = useMemo(() => {
    const name = (me?.user.name ?? '').trim().toLowerCase()
    return new Set((query.data?.tasks ?? []).filter((t) => (me && t.assignee_id === me.user.id) || (name && (t.owner ?? '').trim().toLowerCase() === name)).map((t) => t.id))
  }, [query.data, me])
  const project = useQuery({ queryKey: ['project', id], queryFn: () => api.project.get(id), retryOnMount: false })
  // Au téléphone, le mois d'abord : tout le projet tient dans l'écran (retour du 1er novembre)
  const [scale, setScale] = useState<Scale>(() => (matches(COMPACT_GANTT_QUERY) ? 'month' : 'week'))
  const [critical, setCritical] = useState(true)
  // Tâche tout juste ajoutée par le « + » d'une phase : son nom s'ouvre en saisie
  const [justAdded, setJustAdded] = useState<string | null>(null)
  const [direction, setDirection] = useState(false)
  // Gantt « tableur » (E1) : colonnes début, fin, durée, responsable ; choix gardé par navigateur
  const [sheetOn, setSheetOn] = useState(() => {
    try {
      return localStorage.getItem('setline.gantt.sheet') === '1'
    } catch {
      return false
    }
  })
  const toggleSheet = () => {
    const next = !sheetOn
    setSheetOn(next)
    try {
      localStorage.setItem('setline.gantt.sheet', next ? '1' : '0')
    } catch {
      // Navigation privée : le choix vaut pour la page
    }
  }
  // Colonnes ajoutées au tableur (0.4.0), gardées par navigateur comme ses largeurs
  const [extra, setExtra] = useState<ExtraKey[]>(() => readExtra())
  const chooseExtra = (next: ExtraKey[]) => {
    setExtra(next)
    storeExtra(next)
  }
  const qc = useQueryClient()
  const assign = (taskId: string, name: string, who: string | null) =>
    api.plan
      .apply(id, { updates: [{ id: taskId, ...(who ? { assignee_id: who } : { unassign: true }) }], add_dependencies: [], remove_dependencies: [], label: tr('Affectation de « {name} »', { name }) })
      .then((next) => {
        storePlan(qc, id, next)
        qc.invalidateQueries({ queryKey: ['teams'] })
      })
      .catch((e: Error) => toast.error(e.message))
  // Responsables proposés par le tableur : l'équipe du projet, comme la fiche de la tâche (A2)
  const crew = useQuery({ queryKey: ['crew', id], queryFn: () => api.crew.get(id), enabled: sheetOn && Boolean(query.data?.access?.can_edit) })
  const [collapsed, setCollapsed] = useState<Set<string>>(new Set())
  const rowHeight = useRowHeight()
  // Téléphone en portrait (lot DC, P2.3) : liste des phases et jalons d'abord, le Gantt sur demande
  const phone = usePhone()
  const [showGantt, setShowGantt] = useState(false)
  // Gantt au téléphone (retour du 1er novembre) : lecture au doigt, et plein écran en paysage
  const mobile = useMobile()
  const compact = useCompactGantt()
  // « + Phase » est l'action principale du Gantt modifiable : le « + Nouvelle tâche » de repli
  // passe alors dans « … » (0.4.1, un seul bouton plein dans l'en-tête)
  const addsPhase = Boolean(query.data?.access?.can_edit) && !phone && !compact
  useEffect(() => (addsPhase ? registerPrimary() : undefined), [addsPhase])
  const portrait = useMediaQuery(tr('(orientation: portrait)'))
  const [full, setFull] = useState(false)
  // Paysage d'un téléphone seulement, jamais une fenêtre d'ordinateur peu haute
  const landscape = useMediaQuery(LANDSCAPE_PHONE_QUERY) && mobile
  const wasLandscape = useRef(landscape)
  const openedByTurn = useRef(false)
  // Ouvert par le bouton, il ne devient pas « ouvert en tournant » ; rien à montrer, rien à ouvrir
  const hasGantt = (query.data?.tasks.length ?? 0) > 0
  const enterFull = () => {
    openedByTurn.current = false
    setShowGantt(true)
    setFull(true)
    // Plein écran puis paysage, quand le navigateur le permet (Android) ; sinon, l'écran entier
    const root = document.documentElement
    if (root.requestFullscreen) {
      root
        .requestFullscreen()
        .then(() => (screen.orientation as ScreenOrientation & { lock?: (o: string) => Promise<void> }).lock?.('landscape'))
        .catch(() => undefined)
    }
  }
  const exitFull = () => {
    openedByTurn.current = false
    setFull(false)
    if (document.fullscreenElement) document.exitFullscreen().catch(() => undefined)
  }
  // Retour du 07/12 (« A », 0.9.3) : tourner le téléphone ouvre le planning en plein écran, « Fermer »
  // toujours visible ; revenir en portrait referme celui ouvert ainsi
  useEffect(() => {
    const step = rotationStep(wasLandscape.current, landscape, openedByTurn.current, !full && hasGantt)
    wasLandscape.current = landscape
    if (step === 'open') {
      openedByTurn.current = true
      setShowGantt(true)
      setFull(true)
    } else if (step === 'close') {
      openedByTurn.current = false
      setFull(false)
    }
    // Relancé quand « full » ou le planning changent : sans rotation, l'étape est nulle
  }, [landscape, full, hasGantt])
  useEffect(() => {
    if (!full) return
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && setFull(false)
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [full])
  const counts = useQuery({ queryKey: ['thread-counts', id], queryFn: () => api.threads.counts(id) })
  // Fiche de tâche ouverte : elle vit dans l'adresse « …/planning?tache=… » (audit U02) ; un lien
  // reçu l'ouvre, Retour la ferme, Suivant et le rechargement la rouvrent
  const wanted = useHashParam('tache')
  const sheet = useMemo<SheetTask | null>(() => {
    const t = wanted ? query.data?.tasks.find((x) => x.id === wanted) : undefined
    return t ? { id: t.id, name: t.name, projectId: id, project: query.data?.project_name, progress: t.progress, start: t.start_date, end: t.end_date, kind: t.kind, code: t.code, has_start: t.has_start } : null
  }, [wanted, query.data, id])

  // Annuler et Rétablir : pour qui modifie le planning (rc.25) ; jamais en lecture seule
  const historyShown = showHistoryControls(query.data?.access, Boolean(h?.past.length || h?.future.length))

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.target as HTMLElement).closest('input, textarea, select, [contenteditable]')) return
      if (!historyShown) return
      if (!(e.ctrlKey || e.metaKey)) return
      const key = e.key.toLowerCase()
      if (key === 'z' && !e.shiftKey) {
        e.preventDefault()
        undo()
      } else if ((key === 'z' && e.shiftKey) || key === 'y') {
        e.preventDefault()
        redo()
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  })

  // Chargement, introuvable, refus, panne : l'enveloppe commune (0.7.2) ; le Gantt se prépare ensuite
  if (query.isError || !h || origin === null)
    return (
      <QueryState query={query} shape="table" fallback={tr('Le planning ne s’est pas chargé.')}>
        {() => <Loading shape="table" />}
      </QueryState>
    )

  const tasks = h.present
  const broken = brokenMilestones(tasks)
  const p = project.data
  const today = dayOf(origin, new Date().toISOString())
  const lastDay = tasks.length ? Math.max(...tasks.map(end)) : 0
  // Le « + » d'une phase : la tâche créée s'ouvre en saisie de son nom, le focus dessus
  const addTask = async (phase: Task) => {
    const known = new Set(tasks.map((t) => t.id))
    const plan = await add({ name: tr('Nouvelle tâche'), kind: 'task', parent_id: phase.id, start_date: dateOf(origin, newTaskDay(phase, dayOf(origin, localToday()))) }, tr('Tâche ajoutée à « {name} »', { name: phase.name }))
    const created = plan?.tasks.find((t) => !known.has(t.id))
    if (!created) return
    setJustAdded(created.id)
    window.setTimeout(() => setJustAdded(null), 1500)
  }
  const phases = tasks.filter((t) => t.isPhase)
  const access = query.data?.access
  const edit = Boolean(access?.can_edit)
  const companyOf = new Map((query.data?.tasks ?? []).map((t) => [t.id, t.company_id]))
  // Contributeur : l'avancement des tâches ; prestataire : seulement celles de son entreprise
  const canEditProgress = (task: { id: string }) =>
    Boolean(access?.can_update_progress) && (!access?.vendor_view || (Boolean(me?.company) && companyOf.get(task.id) === me?.company?.id))
  const listOnly = phone && !showGantt && tasks.length > 0
  // Programme sans tâches propres (N41, 0.1.17) : il se planifie par ses sous-projets ; ni modèle, ni
  // phase à créer, ni outils du Gantt, seulement la frise ; avancement consolidé de la fiche
  const programmeOnly = Boolean(query.data) && (p?.children.length ?? 0) > 0 && tasks.length === 0

  return (
    <div className="flex flex-col gap-5">
      <ProjectSubHead
        id={id}
        name={query.data?.project_name}
        project={p}
        active="planning"
        bare={embedded}
        subtitle={
          <>{tr('Du {day} au {day2} · {progress} % réalisé', { day: day(query.data?.start_date), day2: day(query.data?.end_date), progress: programmeOnly ? p?.progress : query.data?.progress })}{saving && <span className="ml-2 text-accent">{tr('· enregistrement…')}</span>}
          </>
        }
      />

      <div className={cn('flex flex-wrap items-center gap-2', (listOnly || programmeOnly) && 'hidden')}>
        {phone && (
          <Button size="sm" onClick={() => setShowGantt(false)}>{tr('Voir la liste')}</Button>
        )}
        <Segmented label={tr('Échelle')} value={scale} options={scales} onChange={setScale} />
        <Button size="sm" variant="ghost" onClick={() => window.dispatchEvent(new Event('setline-gantt-today'))}>{tr('Aujourd’hui')}</Button>
        {mobile && (
          <Button size="sm" variant="secondary" onClick={enterFull}>{tr('Plein écran')}</Button>
        )}
        {/* Revue du design (0.1.18) : trois familles séparées d'un trait, se déplacer, afficher, ajouter */}
        <span aria-hidden="true" className="mx-1 h-5 w-px bg-line max-lg:hidden" />
        <ToggleButton pressed={direction} onClick={() => setDirection(!direction)}>{tr('Vue direction')}</ToggleButton>
        <ToggleButton pressed={critical} onClick={() => setCritical(!critical)}>{tr('Chemin critique')}</ToggleButton>
        {!compact && !phone && (
          <>
            <ToggleButton pressed={sheetOn} title={tr('Colonnes début, fin, durée, prédécesseurs et responsable, modifiables comme dans un tableur')} onClick={toggleSheet}>{tr('Tableur')}</ToggleButton>
            {sheetOn && <ColumnsMenu extra={extra} hasReference={tasks.some((t) => t.refStart !== undefined)} onChange={chooseExtra} />}
          </>
        )}
        {edit && !phone && !compact && (
          <>
            <span aria-hidden="true" className="mx-1 h-5 w-px bg-line max-lg:hidden" />
            {/* Un seul bouton plein dans l'en-tête (0.3.0, lot 1) : ajouter une phase */}
            <Button
              size="sm"
              variant="primary"
              onClick={() => add({ name: tr('Nouvelle phase'), kind: 'phase', start_date: dateOf(origin, lastDay) }, tr('Phase ajoutée : renommez-la et ajoutez-y des tâches'))}
            >{tr('+ Phase')}</Button>
            <Button
              size="sm"
              variant="ghost"
              onClick={() => add({ name: tr('Nouveau jalon'), kind: 'milestone', start_date: dateOf(origin, lastDay), milestone_kind: 'internal' }, tr('Jalon ajouté en fin de planning'))}
            >{tr('+ Jalon')}</Button>
          </>
        )}
        <div className={cn('ml-auto flex gap-2 max-sm:hidden', compact && 'hidden')}>
          {query.data && tasks.length > 0 && <ExportPlanMenu plan={query.data} />}
          {edit && me?.is_member && query.data?.has_plan && <SaveAsTemplate projectId={id} />}
        </div>
        {historyShown && (
          <div className={cn('flex gap-2 max-sm:hidden', compact && 'hidden')}>
            <Button size="sm" variant="ghost" onClick={undo} disabled={!h.past.length}>{tr('↶ Annuler')}</Button>
            <Button size="sm" variant="ghost" onClick={redo} disabled={!h.future.length}>{tr('↷ Rétablir')}</Button>
          </div>
        )}
      </div>
      {/* Écart à la référence (N17) : ce que disent le trait gris et le nombre à droite des barres */}
      {!compact && !listOnly && tasks.some((t) => t.refStart !== undefined) && (
        <p data-reference-legend className="m-0 flex items-center gap-2 text-[length:var(--sl-text-min)] text-muted">
          <span aria-hidden="true" className="inline-block h-1 w-6 rounded-full bg-line-strong" />
          {tr('Référence du lancement sous chaque barre ; à droite, l’écart de fin en jours.')}
        </p>
      )}
      {/* Intervention exceptionnelle (1.1.8) : ce que disent les rayures et la pastille */}
      {!compact && !listOnly && tasks.some((t) => t.exceptional) && (
        <p data-exceptional-legend className="m-0 flex items-center gap-2 text-[length:var(--sl-text-min)] text-muted">
          <span aria-hidden="true" className="inline-block h-2 w-6 rounded-full" style={{ background: EXCEPTIONAL_STRIPES }} />
          {tr('Except. : intervention exceptionnelle, datée même un jour non travaillé, comptée hors capacité.')}
        </p>
      )}

      {!edit && !programmeOnly && (
        <p className="m-0 text-[length:var(--sl-text-small)] text-muted">
          {access?.vendor_view
            ? tr('Vue prestataire : les tâches confiées à votre entreprise et les jalons. Vous mettez à jour l’avancement de vos tâches dans la colonne de gauche.')
            : access?.can_update_progress
              ? tr('Contributeur : vous mettez à jour l’avancement des tâches ; le responsable du projet modifie le planning.')
              : tr('Lecture seule : votre rôle sur ce projet permet de consulter le planning.')}
        </p>
      )}

      {broken.length > 0 && (
        <div role="alert" className="rounded-ui border border-rough/40 bg-rough/10 px-4 py-3 text-rough">{edit ? tr('Date protégée dépassée : {join} dépasse sa date. Annulez la dernière action, libérez du temps en amont, ou renégociez la date depuis la fiche projet.', { join: broken.map((t) => `« ${t.name} »`).join(', ') }) : tr('Date protégée dépassée : {join} dépasse sa date. Changez la météo si le projet est en difficulté.', { join: broken.map((t) => `« ${t.name} »`).join(', ') })}</div>
      )}

      {/* Programme (0.1.16, #381) : la frise de ses sous-projets, au-dessus de ses propres tâches */}
      {(project.data?.children.length ?? 0) > 0 && <ProgrammeTimeline id={id} />}

      {edit && query.data && !query.data.has_plan && !programmeOnly && <EmptyPlan projectId={id} onTemplate={applyTemplate} hasItems={tasks.length > 0} />}

      {programmeOnly ? (
        <p className="m-0 text-muted">{tr('Un programme se planifie par ses sous-projets : cliquez sur un nom pour ouvrir son planning.')}</p>
      ) : tasks.length === 0 ? (
        <Card className="flex flex-col items-start gap-3 p-6">
          <p className="m-0 text-muted">
            {edit ? tr('Ou construisez-le à la main : une phase, puis ses tâches.') : tr('Ce projet n\'a pas encore de planning détaillé.')}
          </p>
          {edit && <Button onClick={() => add({ name: tr('Cadrage'), kind: 'phase', start_date: query.data?.start_date ?? dateOf(origin, 0) }, tr('Première phase créée'))}>{tr('Créer une première phase')}</Button>}
        </Card>
      ) : listOnly ? (
        <PlanOutline
          tasks={tasks}
          done={new Set((query.data?.tasks ?? []).filter((x) => x.done).map((x) => x.id))}
          risks={new Map((query.data?.tasks ?? []).filter((x) => x.open_risks).map((x) => [x.id, x.open_risks as number]))}
          origin={origin}
          today={today}
          onGantt={() => setShowGantt(true)}
          onOpenTask={(tid) => openHashParam('tache', tid)}
        />
      ) : (
        <FullScreen open={full} portrait={portrait} onClose={exitFull} title={query.data?.project_name ?? tr('Planning')} toolbar={<Segmented label={tr('Échelle')} value={scale} options={scales} onChange={setScale} />}>
        <GanttChart
          tasks={tasks}
          origin={origin}
          today={today}
          onCommit={commit}
          onError={(m) => toast.error(m)}
          onDelete={remove}
          onReorder={access?.can_edit ? reorder : undefined}
          editTaskId={justAdded}
          onAddTask={addTask}
          scale={scale}
          rowHeight={compact ? 40 : rowHeight}
          compact={compact}
          maxHeight={full ? 'calc(100dvh - var(--sl-control-h) - var(--sl-safe-top) - var(--sl-safe-bottom) - 3rem)' : undefined}
          showCritical={critical}
          directionView={direction}
          collapsed={collapsed}
          readOnly={!edit}
          mine={mine}
          canEditProgress={canEditProgress}
          onOpenThread={(t) => openHashParam('tache', t.id)}
          threadCounts={counts.data}
          sheet={
            sheetOn && query.data
              ? {
                  extra,
                  peopleFor: (t) => {
                    const row = query.data?.tasks.find((x) => x.id === t.id)
                    const person = row?.assignee_id ? query.data?.people?.find((p) => p.id === row.assignee_id) : undefined
                    const current = row?.assignee_id ? { id: row.assignee_id, name: person?.name ?? '…' } : null
                    return assigneeOptions(edit ? (crew.data?.members ?? []) : [], query.data?.assignable, row?.team_id, current)
                  },
                  ownerOf: (t) => {
                    const row = query.data?.tasks.find((x) => x.id === t.id)
                    const person = row?.assignee_id ? query.data?.people?.find((p) => p.id === row.assignee_id) : undefined
                    return { id: row?.assignee_id ?? null, name: person?.name ?? row?.owner ?? null }
                  },
                  onAssign: edit ? (t, who) => assign(t.id, t.name, who) : undefined,
                }
              : undefined
          }
          sprints={(query.data?.sprints ?? []).map((sp) => ({
            id: sp.id,
            code: sp.code,
            name: sp.name,
            kind: sp.kind,
            status: sp.status,
            start: dayOf(origin, sp.start_date),
            end: dayOf(origin, sp.end_date) + 1,
          }))}
          onToggle={(pid) =>
            setCollapsed((prev) => {
              const next = new Set(prev)
              if (next.has(pid)) next.delete(pid)
              else next.add(pid)
              return next
            })
          }
        />
        </FullScreen>
      )}

      {edit && (
      <details className="text-[length:var(--sl-text-small)] text-hint">
        <summary className="cursor-pointer">{tr('Aide et légende')}</summary>
        <p className="m-0 mt-1 max-w-4xl">
          <ByDevice
            pointer={
              <>{tr('Glissez une barre pour la déplacer, étirez son bord droit pour sa durée, tirez le point à sa droite vers une autre tâche pour la lier. Au clavier :')}{' '}<Kbd>←</Kbd> <Kbd>→</Kbd>{' '}{tr('déplacent,')}{' '}<Kbd>{tr('Maj')}</Kbd>{' '}{tr('+ flèches changent la durée,')}<Kbd>{tr('Ctrl Z')}</Kbd>{' '}{tr('annule.')}</>
            }
          />{' '}{tr('Chaque action est enregistrée. Hachures : prestataire. Contour rouge : chemin critique. Losange noir : date protégée. {length} phase{v}.', { length: phases.length, v: phases.length > 1 ? 's' : '' })}</p>
      </details>
      )}
      <TaskSheet task={sheet} canUpdate={Boolean(sheet && query.data?.tasks.find((x) => x.id === sheet.id)?.kind === 'task' && canEditProgress(sheet))} canEdit={edit} inPlanning onClose={() => closeHashParam('tache')} />
    </div>
  )
}

/** Entrée « Planning » : choisir un projet. */
export function PlanningPage() {
  const projects = useQuery({ queryKey: ['projects'], queryFn: api.projects })
  const planned = (projects.data ?? []).flatMap((p) => (p.children.length ? leaves(p) : [p])).filter((p) => p.has_plan)
  const [choice, setChoice] = useState<string>('')
  // Gantt multi-projets (0.4.1) : module masqué en taille Équipe, proposé dès trois projets
  // planifiés, liés ou non (0.4.2) ; sinon l'écran reste celui d'avant. Venu d'un programme ou
  // d'un portefeuille (« Planning du programme »), la vue s'ouvre filtrée, quel que soit le compte.
  useHashTick()
  const me = useMe().data
  const hidden = useHidden(me)
  const scope = scopeFromHash({ programme: hashParam('programme'), portefeuille: hashParam('portefeuille') })
  const moduleOn = Boolean(me?.is_member) && !hidden.has('planning_multi')
  const multiOn = moduleOn && planned.length >= 3
  const probe = useMultiPlan(0, [], multiOn && !scope)
  const offerMulti = moduleOn && (Boolean(scope) || (multiOn && worthMulti(probe.data)))
  const [view, setView] = useState<'one' | 'multi'>(scope ? 'multi' : 'one')
  useEffect(() => {
    if (scope) setView('multi')
  }, [scope])

  useEffect(() => {
    if (!choice && planned.length) setChoice(planned[0].id)
  }, [choice, planned])

  if (offerMulti && view === 'multi') {
    return (
      <div className="flex min-w-0 flex-col gap-4">
        <ScreenHeader title={tr('Planning')} />
        <div className="flex flex-col gap-3">
          <Segmented label={tr('Vue du planning')} value={view} options={VIEWS} onChange={setView} />
          <MultiPlanning key={scope} initialScope={scope} />
        </div>
      </div>
    )
  }

  return (
    <div className="flex min-w-0 flex-col gap-4">
      <ScreenHeader title={tr('Planning')} />
      {offerMulti && (
        <div>
          <Segmented label={tr('Vue du planning')} value={view} options={VIEWS} onChange={setView} />
        </div>
      )}
      {/* Aucun projet planifié : le dire plutôt qu'un sélecteur vide (balayages 0.6.7 à 0.8.5) */}
      {projects.isSuccess && planned.length === 0 && (
        <EmptyState
          action={<a href="#/import" className={linkButton('secondary')}>{tr('Importer un planning')}</a>}
        >
          {tr('Aucun projet que vous lisez n’a encore de planning détaillé. Un projet n’apparaît ici qu’avec au moins une tâche : ouvrez-en un pour partir d’un modèle, ou importez un planning.')}
        </EmptyState>
      )}
      {planned.length > 0 && (
      <div className="flex flex-wrap items-center gap-3">
        {/* Au téléphone, le sélecteur prend la largeur de l'écran sans la dépasser (0.3.0, lot 1) */}
        <label className="flex min-w-0 max-w-full items-center gap-2 max-sm:w-full">
          <span className="text-muted">{tr('Projet')}</span>
          <Select value={choice} onChange={(e) => setChoice(e.target.value)} className="w-full min-w-0 max-w-full truncate max-sm:flex-1 sm:w-auto sm:min-w-72 sm:max-w-md">
            {planned.map((p) => (
              <option key={p.id} value={p.id}>
                {p.rank ? `${p.rank}. ` : ''}
                {p.name}
              </option>
            ))}
          </Select>
        </label>
        {choice && (
          <a href={planPath(choice)} className="sl-link">{tr('Ouvrir sur une page dédiée')}</a>
        )}
      </div>
      )}
      <QueryState query={projects} shape="block" fallback={tr('Les projets ne se sont pas chargés.')}>
        {() => null}
      </QueryState>
      {choice && (
        <div role="region" tabIndex={0} aria-label={tr('Planning du projet choisi, défilant')} className="min-w-0 max-lg:overflow-x-auto">
          <ProjectPlanPage key={choice} id={choice} embedded />
        </div>
      )}
    </div>
  )
}

/** Écran vide (section 4, éléments communs) : un projet sans planning propose un modèle ou un import. */
function EmptyPlan({ projectId, onTemplate, hasItems }: { projectId: string; onTemplate: (id: string, name: string) => void; hasItems: boolean }) {
  const templates = useQuery({ queryKey: ['templates'], queryFn: api.templates })
  const detailed = (templates.data ?? []).filter((t) => t.detailed)
  const [choice, setChoice] = useState('cycle-v')
  const picked = detailed.find((t) => t.id === choice) ?? detailed[0]
  return (
    <Card className="flex flex-col gap-3 p-5">
      <p className="m-0">
        {hasItems
          ? tr('Ce projet est suivi en global : il n’a que des jalons. Pour le suivre en détail, partez d’un modèle ou importez un planning.')
          : tr('Ce projet n’a pas encore de planning. Partez d’un modèle, importez un fichier, ou commencez par une phase.')}
      </p>
      <div className="flex flex-wrap items-center gap-2">
        <div className="w-64">
          <Select aria-label={tr('Modèle de planning')} value={picked?.id ?? ''} onChange={(e) => setChoice(e.target.value)}>
            {detailed.map((t) => (
              <option key={t.id} value={t.id}>
                {t.name}
              </option>
            ))}
          </Select>
        </div>
        <Button variant="secondary" disabled={!picked} onClick={() => picked && onTemplate(picked.id, picked.name)}>{tr('Appliquer le modèle')}</Button>
        <a href={`#/import?projet=${projectId}`} className={linkButton('secondary')}>{tr('Importer un fichier')}</a>
      </div>
      <p className="m-0 text-[length:var(--sl-text-small)] text-muted">{tr('Le modèle est réparti entre les dates de début et de fin du projet ; ses jalons existants sont conservés.')}</p>
    </Card>
  )
}

/**
 * Gantt en plein écran au téléphone (retour du 1er novembre) : sans barres de navigation, avec
 * l'échelle et « Fermer ». En portrait, une ligne invite à tourner le téléphone.
 */
function FullScreen({ open, portrait, onClose, title, toolbar, children }: { open: boolean; portrait: boolean; onClose: () => void; /** Nom du projet (ou du portefeuille) : le plein écran sans barres ne dit plus où l'on est */ title: string; toolbar: React.ReactNode; children: React.ReactNode }) {
  if (!open) return <>{children}</>
  return (
    <div role="dialog" aria-modal="true" aria-label={tr('Planning en plein écran')} className="fixed inset-0 z-55 flex flex-col gap-2 bg-bg px-2 pt-[calc(var(--sl-safe-top)+0.5rem)] pb-[calc(var(--sl-safe-bottom)+0.5rem)]">
      <div className="flex items-center gap-2">
        <span className="min-w-0 max-w-[40%] truncate font-semibold" title={title}>{title}</span>
        {toolbar}
        <Button size="sm" className="ml-auto" onClick={onClose}>{tr('Fermer')}</Button>
      </div>
      {portrait && <p className="m-0 text-[length:var(--sl-text-min)] text-muted">{tr('Tournez le téléphone pour voir plus loin. Un appui sur une ligne ouvre sa fiche.')}</p>}
      {children}
    </div>
  )
}
