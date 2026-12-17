import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { KanbanAnalysis } from './FlowAnalysis'
import { agilePath, boardPath } from '../../lib/router'
import { useHidden } from '../../lib/modules'
import { useSubView, type WorkView } from '../../lib/useSubView'
import { useEffect, useMemo, useRef, useState, type DragEvent, type KeyboardEvent } from 'react'

import { api, isStale, type BoardColumn, type BoardStage, type Plan, type PlanTask } from '../../api'
import { QueryState } from '../../components/ui/QueryState'
import { SavedMarkView, useSaveState } from '../../components/ui/SavedMark'
import { ProjectSubHead } from '../../components/ProjectTabs'
import { Badge, Kbd } from '../../components/ui/Badge'
import { Button } from '../../components/ui/Button'
import { CodeMark } from '../../components/ui/CodeMark'
import { ScreenActions } from '../../components/ui/PageActions'
import { useMobile } from '../../lib/breakpoint'
import { boardActions } from '../../lib/screenActions'
import { LabelChips, LabelDialog, LabelFilter } from '../../components/Marks'
import { ActionsButton, RowMenu, type Action } from '../../components/ui/ContextMenu'
import { Card, itemBox } from '../../components/ui/Card'
import { FormShell, mustSucceed } from '../../components/ui/FormShell'
import { Input, Select } from '../../components/ui/Field'
import { notifyWithUndo, toast } from '../../components/ui/toast'
import {
  DEFAULT_COLUMNS,
  addedTask,
  columnOf,
  columnsError,
  flow,
  full,
  keyFor,
  nextPull,
  lanes,
  neighbour,
  progressFor,
  stageLabel,
  type Card as BoardCard,
} from '../../lib/board'
import { ThreadBadge, threadTotal } from '../../components/TaskThreadDialog'
import { TaskSheet, type SheetTask } from '../../components/TaskSheet'
import { cn } from '../../lib/cn'
import { day, localToday, pct as percent } from '../../lib/format'
import { storePlan } from '../../lib/planCache'
import { useMe } from '../../lib/session'
import { ByDevice } from '../../components/ui/ByDevice'
import { closeHashParam, openHashParam, useHashParam } from '../../lib/sheetParam'
import { excerpt } from '../../lib/richText'
import { tr } from '../../lib/i18n'
import { Initials } from '../../components/ui/Initials'
import { PersonFilter } from '../../components/PersonFilter'
import { keeps, peopleOf } from '../../lib/people'
import { HelpFold } from '../../components/ui/HelpFold'

const UNDO = 'board-undo'

/** Kanban d'un projet : les tâches du planning en colonnes ; glisser une carte change son étape. */
export function BoardPage({ id }: { id: string }) {
  const qc = useQueryClient()
  const me = useMe().data
  const hidden = useHidden(me)
  const query = useQuery({ queryKey: ['plan', id], queryFn: () => api.plan.get(id) })
  const project = useQuery({ queryKey: ['project', id], queryFn: () => api.project.get(id) })
  const [phase, setPhase] = useState<string>('')
  const [labelFilter, setLabelFilter] = useState('')
  const [person, setPerson] = useState('')
  const mobile = useMobile()
  const [dragged, setDragged] = useState<string | null>(null)
  const [over, setOver] = useState<string | null>(null)
  const [landed, setLanded] = useState<string | null>(null)
  const [editing, setEditing] = useState(false)
  const [view] = useSubView<WorkView>(['travail', 'analyse'], 'travail', boardPath(id))
  const cardRefs = useRef(new Map<string, HTMLElement>())
  // Carte tout juste créée : la montrer dès qu'elle est à l'écran
  const [reveal, setReveal] = useState<string | null>(null)
  const counts =useQuery({ queryKey: ['thread-counts', id], queryFn: () => api.threads.counts(id) })
  const crew = useQuery({ queryKey: ['crew', id], queryFn: () => api.crew.get(id), enabled: Boolean(query.data?.access.can_edit) })
  // Fiche de tâche dans l'adresse (audit U02)
  const sheetId = useHashParam('tache')
  const [labelling, setLabelling] = useState<PlanTask | null>(null)
  const saveLabels = async (task: PlanTask, labels: string[]) => {
    try {
      const next = await api.plan.apply(id, { updates: [{ id: task.id, labels }], add_dependencies: [], remove_dependencies: [], label: tr('Étiquettes de « {name} »', { name: task.name }) })
      await storePlan(qc, id, next)
      return true
    } catch (e) {
      toast.error((e as Error).message)
      return false
    }
  }
  const today = localToday()

  const plan = query.data
  useEffect(() => {
    const card = reveal ? cardRefs.current.get(reveal) : null
    if (!card) return
    card.scrollIntoView({ block: 'center', inline: 'nearest' })
    setReveal(null)
  }, [reveal, plan, labelFilter])
  const columns = plan?.board_columns.length ? plan.board_columns : DEFAULT_COLUMNS
  const all = useMemo(() => (plan ? lanes(plan, today, phase || null) : []), [plan, today, phase])
  // Qui fait quoi (D7, P31) : les personnes des cartes, pour le filtre
  const cardPeople = useMemo(() => peopleOf(all.flatMap((l) => l.cards.map((c) => ({ id: c.task.assignee_id, name: c.person })))), [all])
  const board = useMemo(
    () =>
      // Filtres par étiquette (lot CH) et par personne (D7) : n'affiche que les cartes qui les portent
      all.map((l) => ({ ...l, cards: l.cards.filter((c) => (!labelFilter || c.task.labels?.includes(labelFilter)) && keeps(person, c.task.assignee_id)) })),
    [all, labelFilter, person],
  )

  /** Version de la tâche telle que le tableau l'affiche (B-17) */
  const versionOf = (taskId: string) => qc.getQueryData<Plan>(['plan', id])?.tasks.find((t) => t.id === taskId)?.version
  const move = useMutation({
    mutationFn: (v: { task: PlanTask; to: BoardColumn; progress?: number; label: string; take?: string }) =>
      api.plan.apply(id, {
        updates: [{ id: v.task.id, version: versionOf(v.task.id), board_column: v.to.key, ...(v.progress !== undefined ? { progress: v.progress } : {}), ...(v.take ? { assignee_id: v.take } : {}) }],
        add_dependencies: [],
        remove_dependencies: [],
        label: v.label,
      }),
    onMutate: async (v) => {
      // Affichage immédiat ; le serveur confirme (ou on revient en arrière)
      await qc.cancelQueries({ queryKey: ['plan', id] })
      const before = qc.getQueryData<Plan>(['plan', id])
      if (before)
        qc.setQueryData<Plan>(['plan', id], {
          ...before,
          tasks: before.tasks.map((t) =>
            t.id === v.task.id ? { ...t, board_column: v.to.key, progress: v.progress ?? progressFor(v.to.stage, t.progress) } : t,
          ),
        })
      return { before }
    },
    onSuccess: (next) => {
      void storePlan(qc, id, next)
      qc.invalidateQueries({ queryKey: ['project', id] })
      qc.invalidateQueries({ queryKey: ['projects'] })
    },
    onError: (e: Error, v, context) => {
      if (context?.before) qc.setQueryData(['plan', id], context.before)
      if (isStale(e)) {
        // Carte changée par quelqu'un d'autre (B-17) : le tableau est rechargé, le geste reste offert
        void qc.invalidateQueries({ queryKey: ['plan', id] })
        toast.error(e.message, { duration: 15000, action: { label: tr('Réappliquer'), onClick: () => move.mutate(v) } })
        return
      }
      toast.error(e.message)
    },
  })

  if (!plan)
    return (
      <QueryState query={query} fallback={tr('Le Kanban ne s’est pas chargé.')}>
        {() => null}
      </QueryState>
    )

  const access = plan.access
  const sheetTask = sheetId ? plan.tasks.find((t) => t.id === sheetId) : undefined
  const sheet: SheetTask | null = sheetTask ? { id: sheetTask.id, name: sheetTask.name, projectId: id, project: plan.project_name, progress: sheetTask.progress, start: sheetTask.start_date, end: sheetTask.end_date, kind: sheetTask.kind, code: sheetTask.code, has_start: sheetTask.has_start } : null
  const canMove = (t: PlanTask) =>
    access.can_edit ||
    (access.can_update_progress && (!access.vendor_view || (Boolean(me?.company) && t.company_id === me?.company?.id)))

  const moveTo = (task: PlanTask, to: BoardColumn, take?: string) => {
    const from = columnOf(task, columns)
    if (from === to.key || !canMove(task)) return
    const lane = board.find((l) => l.column.key === to.key)
    if (lane && full(lane)) {
      toast.error(tr('« {label} » est à sa limite ({limit}) : terminez une carte avant d’en tirer une autre', { label: to.label, limit: to.limit }))
      return
    }
    const previous = { column: columns.find((c) => c.key === from) as BoardColumn, progress: task.progress }
    move.mutate({ task, to, take, label: `« ${task.name} » → ${to.label}` })
    setLanded(task.id)
    window.setTimeout(() => setLanded(null), 500)
    notifyWithUndo(
      `« ${task.name} » : ${to.label}${to.stage !== previous.column.stage ? ` · ${percent(progressFor(to.stage, task.progress))}` : ''}`,
      () =>
        move.mutate({
          task: { ...task, board_column: to.key, progress: progressFor(to.stage, task.progress) },
          to: previous.column,
          progress: previous.progress,
          label: tr('Annulation : « {name} » → {label}', { name: task.name, label: previous.column.label }),
        }),
      UNDO,
    )
  }

  const drop = (e: DragEvent, column: BoardColumn) => {
    e.preventDefault()
    const task = plan.tasks.find((t) => t.id === dragged)
    if (task) moveTo(task, column)
    setDragged(null)
    setOver(null)
  }

  const onCardKey = (e: KeyboardEvent, task: PlanTask) => {
    if (e.target !== e.currentTarget) return
    if (e.key === 'ArrowUp' || e.key === 'ArrowDown') {
      // Parcourir les cartes de la colonne (rc.17) ; ←, → et Alt+←, Alt+→ déplacent la carte
      e.preventDefault()
      const cards = board.find((l) => l.cards.some((c) => c.task.id === task.id))?.cards ?? []
      const at = cards.findIndex((c) => c.task.id === task.id) + (e.key === 'ArrowUp' ? -1 : 1)
      if (cards[at]) cardRefs.current.get(cards[at].task.id)?.focus()
      return
    }
    if (e.key !== 'ArrowLeft' && e.key !== 'ArrowRight') return
    e.preventDefault()
    const to = neighbour(columns, columnOf(task, columns), e.key === 'ArrowLeft' ? -1 : 1)
    if (!to) return
    moveTo(task, to)
    // Le focus suit la carte dans sa nouvelle colonne
    window.requestAnimationFrame(() => cardRefs.current.get(task.id)?.focus())
  }

  // Affecter et supprimer une carte depuis le Kanban (recette des méthodes du 31 octobre :
  // seule une sous-tâche pouvait porter une personne, et une carte ne se supprimait pas)
  // Une personne peut tenir deux rôles dans l'équipe du projet : une seule entrée (audit 0.1.9)
  const people = [...new Map((crew.data?.members ?? []).filter((m) => m.user).map((m) => [m.user!.id, m.user!])).values()]
  const assign = async (task: PlanTask, update: { assignee_id?: string; unassign?: boolean }, label: string) => {
    try {
      const next = await api.plan.apply(id, { updates: [{ id: task.id, version: versionOf(task.id), ...update }], add_dependencies: [], remove_dependencies: [], label })
      await storePlan(qc, id, next)
      qc.invalidateQueries({ queryKey: ['me', 'work'] })
      // La charge de la personne suit l'affectation sans recharger (audit 0.1.9)
      qc.invalidateQueries({ queryKey: ['my-load'] })
      qc.invalidateQueries({ queryKey: ['team'] })
      toast.success(label)
    } catch (e) {
      if (isStale(e)) void qc.invalidateQueries({ queryKey: ['plan', id] })
      toast.error((e as Error).message)
    }
  }
  const removeCard = async (task: PlanTask) => {
    try {
      await storePlan(qc, id, await api.plan.remove(task.id))
      qc.invalidateQueries({ queryKey: ['project', id] })
      qc.invalidateQueries({ queryKey: ['me', 'work'] })
    } catch (e) {
      toast.error((e as Error).message)
    }
  }
  const cardActions = (task: PlanTask): Action[] =>
    access.can_edit
      ? [
          'separator',
          { heading: tr('Affecter à') },
          ...people.map((u) => ({
            label: u.id === task.assignee_id ? `${u.name} ✓` : u.name,
            disabled: u.id === task.assignee_id,
            onSelect: () => void assign(task, { assignee_id: u.id }, tr('« {name} » confiée à {name2}', { name: task.name, name2: u.name })),
          })),
          ...(task.assignee_id ? [{ label: tr('Plus personne'), onSelect: () => void assign(task, { unassign: true }, tr('« {name} » : plus de personne affectée', { name: task.name })) }] : []),
          'separator',
          { label: tr('Supprimer la carte'), danger: true, onSelect: () => void removeCard(task) },
        ]
      : []

  const addCard = async (column: BoardColumn, name: string) => {
    try {
      const next = await api.plan.add(id, { name, kind: 'task', start_date: today, board_column: column.key, parent_id: phase || null })
      await storePlan(qc, id, next)
      qc.invalidateQueries({ queryKey: ['project', id] })
      // Sous un filtre d'étiquette elle resterait cachée ; triée par échéance, elle peut arriver hors de l'écran
      setLabelFilter('')
      setPerson('')
      const added = addedTask(plan, next)
      if (added) {
        setReveal(added.id)
        setLanded(added.id)
        window.setTimeout(() => setLanded(null), 500)
      }
      return true
    } catch (e) {
      toast.error((e as Error).message)
      return false
    }
  }

  const phases = plan.tasks.filter((t) => t.kind === 'phase')
  const total = board.reduce((s, l) => s + l.cards.length, 0)
  // Actions compactes (rc.18, lot RK) : colonnes dans le menu ; « Tirer » sur la ligne du flux (0.1.13)
  // Le responsable tire la première carte ; un contributeur, une carte libre ou la sienne (0.2.1, F2)
  const pull = access.can_edit ? nextPull(board) : access.can_update_progress ? nextPull(board, me?.user.id ?? null) : null
  const stats = flow(board, today)
  // Prestataire : pas d'analyse du flux, même par l'adresse (audit 0.1.9 I3, N27)
  const analyse = view === 'analyse' && !access.vendor_view
  const actionsPlan = boardActions({ canEdit: access.can_edit, canPull: pull !== null, mobile })
  const pullNow = () => pull && moveTo(pull.card.task, pull.to, pull.take ? me?.user.id : undefined)
  const pullTitle = pull ? `« ${pull.card.task.name} » → ${pull.to.label}` : undefined

  // Projet Scrum : son travail est dans les sprints ; le Kanban ne montre plus les cartes du
  // Gantt sous le renvoi, qui faisaient deux tableaux différents (rejeu du 18/11, D4)
  if (project.data?.method === 'scrum' && !access.vendor_view && !hidden.has('sprints')) {
    return (
      <div className="flex flex-col gap-5">
        <ProjectSubHead id={id} name={plan.project_name} project={project.data} active="travail" />
        <Card className="p-3 text-muted">
          {tr('Ce projet suit son travail en stories, dans les sprints.')} <a href={agilePath(id)}>{tr('Ouvrir les sprints')}</a>
        </Card>
      </div>
    )
  }

  return (
    <div className="flex flex-col gap-5">
      <ProjectSubHead
        id={id}
        name={plan.project_name}
        project={project.data}
        active="travail"
        subtitle={tr('{total} tâche{v} · {progress} % réalisé', { total, v: total > 1 ? 's' : '', progress: plan.progress })}
      />
      <div className={cn('flex flex-wrap items-center gap-3 max-lg:gap-2', analyse && 'hidden')}>
        {phases.length > 1 && (
          <div className="w-[min(260px,100%)] max-lg:w-auto max-lg:min-w-[9rem] max-lg:flex-[3_1_9rem]">
            <Select aria-label={tr('Phase')} value={phase} onChange={(e) => setPhase(e.target.value)}>
              <option value="">{tr('Toutes les phases')}</option>
              {phases.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                </option>
              ))}
            </Select>
          </div>
        )}
        <LabelFilter value={labelFilter} onChange={setLabelFilter} compact />
        <PersonFilter people={cardPeople} meId={me?.user.id} value={person} onChange={setPerson} />
        {/* Le relevé du flux, sans cadre, sur la ligne des filtres ; au téléphone, sur la sienne */}
        {!mobile && <FlowStrip stats={stats} pull={pull} onPull={pullNow} title={pullTitle} />}
        <ScreenActions
          primary={actionsPlan.primary ? { label: actionsPlan.primary.label, onSelect: pullNow, title: pullTitle } : undefined}
          primaryShort={actionsPlan.primary?.short}
          secondary={actionsPlan.menu.map((a) => ({ label: a.label, group: a.group, onSelect: () => setEditing(true) }))}
        />
      </div>
      {mobile && !analyse && <FlowStrip stats={stats} pull={pull} onPull={pullNow} title={pullTitle} compact />}

      {!access.can_edit && (
        <p className="m-0 text-[length:var(--sl-text-small)] text-muted">
          {access.vendor_view
            ? tr('Vue prestataire : vous déplacez les cartes confiées à votre entreprise.')
            : access.can_update_progress
              ? tr('Contributeur : déplacer une carte met à jour son avancement.')
              : tr('Lecture seule : votre rôle sur ce projet permet de consulter le Kanban.')}
        </p>
      )}

      <div>
      </div>
      {analyse && <KanbanAnalysis projectId={id} />}
      <div className={analyse ? 'hidden' : 'contents'}>

      {total === 0 && !access.can_edit ? (
        <Card className="p-6 text-muted">{tr('Aucune tâche à afficher.')}</Card>
      ) : (
        <div
          className="-mx-gutter flex snap-x snap-mandatory gap-3 overflow-x-auto scroll-px-gutter px-gutter pb-2 lg:mx-0 lg:px-0"
          role="list"
          aria-label={tr('Colonnes du Kanban')}
        >
          {board.map(({ column, cards }) => (
            <section
              key={column.key}
              role="listitem"
              aria-label={tr('{label}, {length} carte{v}', { label: tr(column.label), length: cards.length, v: cards.length > 1 ? 's' : '' })}
              onDragOver={(e) => {
                if (!dragged) return
                e.preventDefault()
                setOver(column.key)
              }}
              onDragLeave={(e) => {
                if (!e.currentTarget.contains(e.relatedTarget as Node)) setOver(null)
              }}
              onDrop={(e) => drop(e, column)}
              className={cn(
                'flex w-[min(300px,82vw)] shrink-0 snap-start flex-col gap-2 rounded-ui bg-sunken p-2.5 transition-[background-color,box-shadow] duration-150 lg:w-auto lg:min-w-[220px] lg:flex-1',
                over === column.key && 'bg-accent-soft ring-2 ring-accent/50',
              )}
            >
              <h2 className="m-0 flex items-baseline justify-between px-1.5 pt-1 text-[length:var(--sl-text)] font-semibold">
                <span>{tr(column.label)}</span>
                <span className={cn('font-data text-[length:var(--sl-text-small)] font-normal', column.limit && cards.length >= column.limit ? 'font-semibold text-rough' : 'text-muted')} title={column.limit ? tr('Limite d’en-cours : {limit}', { limit: column.limit }) : undefined}>
                  {cards.length}
                  {column.limit ? ` / ${column.limit}` : ''}
                </span>
              </h2>
              {column.stage !== column.key && columns.filter((c) => c.stage === column.stage).length > 1 && (
                <span className="px-1.5 text-[length:var(--sl-text-min)] text-muted">{tr('Étape : {toLowerCase}', { toLowerCase: stageLabel[column.stage].toLowerCase() })}</span>
              )}
              <ul className="m-0 flex min-h-16 list-none flex-col gap-2 p-0">
                {cards.map((c) => (
                  <CardView
                    key={c.task.id}
                    card={c}
                    counts={counts.data?.[c.task.id]}
                    onOpenThread={() => openHashParam('tache', c.task.id)}
                    selected={sheet?.id === c.task.id}
                    movable={canMove(c.task)}
                    landed={landed === c.task.id}
                    dragging={dragged === c.task.id}
                    refFor={(el) => {
                      if (el) cardRefs.current.set(c.task.id, el)
                      else cardRefs.current.delete(c.task.id)
                    }}
                    onDragStart={(e) => {
                      e.dataTransfer.effectAllowed = 'move'
                      e.dataTransfer.setData('text/plain', c.task.id)
                      setDragged(c.task.id)
                    }}
                    onDragEnd={() => {
                      setDragged(null)
                      setOver(null)
                    }}
                    onKeyDown={(e) => onCardKey(e, c.task)}
                    actions={[
                      { heading: c.task.name },
                      { label: tr('Ouvrir la fiche'), onSelect: () => openHashParam('tache', c.task.id) },
                      ...(canMove(c.task)
                        ? (['separator', { heading: tr('Déplacer vers') }, ...columns.filter((x) => x.key !== column.key).map((to) => ({ label: to.label, onSelect: () => moveTo(c.task, to) }))] as Action[])
                        : []),
                      ...(access.can_edit ? (['separator', { label: tr('Étiquettes…'), onSelect: () => setLabelling(c.task) }] as Action[]) : []),
                      ...cardActions(c.task),
                    ]}
                  />
                ))}
              </ul>
              {access.can_edit && <AddCard column={column} onAdd={(name) => addCard(column, name)} />}
            </section>
          ))}
        </div>
      )}

      <HelpFold id="kanban">
        <ByDevice
          pointer={
            <>{tr('Glissez une carte d\'une colonne à l\'autre ; au clavier,')}{' '}<Kbd>{tr('Tab')}</Kbd>{' '}{tr('jusqu\'à la carte puis')}{' '}<Kbd>←</Kbd>{' '}
              <Kbd>→</Kbd>
            </>
          }
          touch={tr('Appui long ou « … » sur une carte : ses actions')}
        />{tr('. Passer en « Terminé » met la tâche à 100 %, la ramener « À faire » à 0 % : le Gantt suit. Rouge : échéance dépassée.')}</HelpFold>

      </div>
      {access.can_edit && editing && (
        <ColumnsDialog projectId={id} columns={columns} onClose={() => setEditing(false)} />
      )}
      {labelling && <LabelDialog title={`« ${labelling.name} »`} value={labelling.labels ?? []} onSave={(labels) => mustSucceed(saveLabels(labelling, labels))} onClose={() => setLabelling(null)} />}
      <TaskSheet task={sheet} canUpdate={Boolean(sheet && plan.tasks.some((t) => t.id === sheet.id && canMove(t)))} canEdit={access.can_edit} onClose={() => closeHashParam('tache')} />
    </div>
  )
}

function CardView({
  card,
  movable,
  landed,
  dragging,
  refFor,
  onDragStart,
  onDragEnd,
  onKeyDown,
  counts,
  onOpenThread,
  selected = false,
  actions,
}: {
  counts?: { comments: number; attachments: number }
  /** Carte dont la fiche est ouverte : elle reste marquée (espace continu) */
  selected?: boolean
  onOpenThread: () => void
  card: BoardCard
  movable: boolean
  landed: boolean
  dragging: boolean
  refFor: (el: HTMLElement | null) => void
  onDragStart: (e: DragEvent) => void
  onDragEnd: () => void
  onKeyDown: (e: KeyboardEvent) => void
  actions: Action[]
}) {
  const t = card.task
  return (
    <RowMenu actions={actions}>
    <li
      ref={refFor}
      tabIndex={0}
      draggable={movable}
      onDragStart={onDragStart}
      onDragEnd={onDragEnd}
      onKeyDown={movable ? onKeyDown : undefined}
      aria-label={tr('{name}, échéance {day}, {progress} %{v}{v2}', { name: t.name, day: day(t.end_date), progress: t.progress, v: card.late ? tr(', en retard') : '', v2: movable ? tr('. Flèches gauche et droite pour changer de colonne, haut et bas pour parcourir') : '' })}
      className={cn(
        `flex flex-col gap-2 ${itemBox} p-3 shadow-[var(--sl-shadow-rest)] transition-[transform,box-shadow,opacity] duration-200`,
        movable && 'cursor-grab hover:-translate-y-px hover:shadow-pop active:cursor-grabbing',
        dragging && 'opacity-40',
        landed && 'sl-landed',
        t.vendor && 'border-l-4 border-l-swell/60',
        selected && 'border-accent ring-4 ring-accent/20',
      )}
    >
      <span className="flex items-start justify-between gap-2">
        {/* Le nom ouvre la fiche (espace continu) : le Kanban reste visible à côté */}
        <button type="button" onClick={onOpenThread} className="p-0 text-left font-semibold leading-snug text-ink hover:text-accent hover:underline">
          <CodeMark code={t.code} className="mr-1.5 font-normal" />
          {t.name}
        </button>
        {/* Au doigt, le glisser-déposer n'existe pas : appui long ou « … » ouvrent les actions */}
        <ActionsButton actions={actions} label={tr('Actions sur {name}', { name: t.name })} className="-mt-1 -mr-1" />
      </span>
      {card.phase && <span className="text-[length:var(--sl-text-min)] text-muted"><CodeMark code={card.phaseCode} />{card.phase}</span>}
      {t.description && <span className="line-clamp-2 text-[length:var(--sl-text-small)] text-muted">{excerpt(t.description)}</span>}
      <LabelChips ids={t.labels} />
      <span className="flex flex-wrap items-center gap-1.5">
        <span className={cn('font-data text-[length:var(--sl-text-small)]', card.late ? 'font-semibold text-rough' : 'text-muted')}>
          {card.late ? tr('Échue le ') : tr('Pour le ')}
          {day(t.end_date, false)}
        </span>
        {card.team && <Badge>{card.team}</Badge>}
        {card.company && <Badge tone="swell">{card.company}</Badge>}
      </span>
      <span className="flex items-center gap-2" aria-hidden="true">
        <span className="h-1.5 flex-1 overflow-hidden rounded-full bg-sunken">
          <span className={cn('block h-full rounded-full transition-[width] duration-300', t.progress >= 100 ? 'bg-calm' : 'bg-accent')} style={{ width: `${t.progress}%` }} />
        </span>
        <span className="font-data text-[length:var(--sl-text-min)] text-muted">{percent(t.progress)}</span>
      </span>
      <span className="flex items-center justify-between gap-2">
        <span className="flex min-w-0 items-center gap-1.5 text-[length:var(--sl-text-min)] text-muted"><Initials name={card.person ?? t.owner} size={20} /><span className="truncate">{card.person ?? t.owner ?? ''}</span></span>
        <button type="button" onClick={onOpenThread} className="flex items-center gap-1 rounded-ui-xs px-1 text-[length:var(--sl-text-min)] text-muted hover:bg-sunken hover:text-ink" aria-label={tr('Échanges et documents de {name}{threadTotal}', { name: t.name, threadTotal: threadTotal(counts) })}>
          <svg aria-hidden="true" viewBox="0 0 16 16" width="13" height="13" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinejoin="round"><path d="M2.5 3.5h11v7h-6l-3 2.5v-2.5h-2z" /></svg>
          <ThreadBadge counts={counts} />
        </button>
      </span>
    </li>
    </RowMenu>
  )
}

function ColumnsDialog({ projectId, columns, onClose }: { projectId: string; columns: BoardColumn[]; onClose: () => void }) {
  const qc = useQueryClient()
  const [rows, setRows] = useState<BoardColumn[]>(columns)
  const error = columnsError(rows)
  const update = (i: number, patch: Partial<BoardColumn>) => setRows((rs) => rs.map((r, j) => (j === i ? { ...r, ...patch } : r)))
  const swap = (i: number, j: number) =>
    setRows((rs) => {
      if (j < 0 || j >= rs.length) return rs
      const next = [...rs]
      ;[next[i], next[j]] = [next[j], next[i]]
      return next
    })
  return (
    <FormShell
      variant="center"
      onClose={onClose}
      title={tr('Colonnes du Kanban')}
      description={tr('Chaque colonne appartient à une étape ; l\'étape règle l\'avancement des tâches qu\'on y dépose. Une limite d\'en-cours refuse la carte de trop.')}
      submitLabel={tr('Enregistrer les colonnes')}
      dirty={JSON.stringify(rows) !== JSON.stringify(columns)}
      validate={() => (error ? [{ text: error }] : [])}
      onSubmit={async () => {
        const plan = await api.plan.board(projectId, rows)
        void storePlan(qc, projectId, plan)
        toast.success(tr('Colonnes enregistrées'))
      }}
      extra={
        <>
          <Button
            variant="secondary"
            disabled={rows.length >= 8}
            onClick={() => {
              const label = tr('Nouvelle colonne')
              setRows((rs) => [...rs.slice(0, -1), { key: keyFor(label, rs.map((x) => x.key)), label, stage: 'doing' }, ...rs.slice(-1)])
            }}
          >{tr('Ajouter une colonne')}</Button>
          <Button variant="ghost" onClick={() => setRows(DEFAULT_COLUMNS)}>{tr('Par défaut')}</Button>
        </>
      }
    >
      <ul className="m-0 flex list-none flex-col gap-2 p-0">
        {rows.map((r, i) => (
          <li key={r.key} className="flex flex-wrap items-center gap-2">
            <Input aria-label={tr('Nom de la colonne')} value={r.label} maxLength={60} className="min-w-0 flex-1" onChange={(e) => update(i, { label: e.target.value })} />
            <Select aria-label={tr('Étape de {label}', { label: r.label })} value={r.stage} className="w-auto" onChange={(e) => update(i, { stage: e.target.value as BoardStage })}>
              {(['todo', 'doing', 'done'] as const).map((s) => (
                <option key={s} value={s}>
                  {stageLabel[s]}
                </option>
              ))}
            </Select>
            {r.stage !== 'done' && (
              <Input
                type="number"
                min={1}
                max={99}
                aria-label={tr('Limite d’en-cours de {label}', { label: r.label })}
                placeholder={tr('Limite')}
                value={r.limit ?? ''}
                className="w-24"
                onChange={(e) => update(i, { limit: e.target.value ? Math.max(1, Math.min(99, Number(e.target.value))) : null })}
              />
            )}
            <Button size="sm" variant="ghost" aria-label={tr('Monter {label}', { label: r.label })} disabled={i === 0} onClick={() => swap(i, i - 1)}>
              ↑
            </Button>
            <Button size="sm" variant="ghost" aria-label={tr('Descendre {label}', { label: r.label })} disabled={i === rows.length - 1} onClick={() => swap(i, i + 1)}>
              ↓
            </Button>
            <Button size="sm" variant="ghost" aria-label={tr('Supprimer {label}', { label: r.label })} onClick={() => setRows((rs) => rs.filter((_, j) => j !== i))}>
              ×
            </Button>
          </li>
        ))}
      </ul>
    </FormShell>
  )
}

/** Ajout d'une carte en bas d'une colonne : on tape, Entrée crée et garde la saisie ouverte. */
function AddCard({ column, onAdd }: { column: BoardColumn; onAdd: (name: string) => Promise<boolean> }) {
  const [open, setOpen] = useState(false)
  const [name, setName] = useState('')
  const [busy, setBusy] = useState(false)
  const [saved, track] = useSaveState()
  if (!open)
    return (
      <>
        <button type="button" onClick={() => setOpen(true)} className="rounded-ui-sm px-1.5 py-1 text-left text-muted hover:bg-surface hover:text-ink">{tr('+ Carte')}</button>
        <SavedMarkView state={saved} className="px-1.5" />
      </>
    )
  return (
    <form
      onSubmit={async (e) => {
        e.preventDefault()
        if (!name.trim() || busy) return
        setBusy(true)
        if (await track(onAdd(name.trim()))) setName('')
        setBusy(false)
      }}
      className="flex flex-col gap-1"
    >
      <Input
        autoFocus
        aria-label={tr('Nouvelle carte dans {label}', { label: column.label })}
        placeholder={tr('Titre de la carte, Entrée pour créer')}
        value={name}
        disabled={busy}
        onChange={(e) => setName(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === 'Escape') {
            setName('')
            setOpen(false)
          }
        }}
        onBlur={() => !name && setOpen(false)}
      />
      <SavedMarkView state={saved} className="px-1.5" />
    </form>
  )
}

/**
 * Le flux d'un coup d'œil, et « Prendre la tâche suivante » (« Tirer la suivante » jusqu'à la 0.9.2,
 * jargon de méthode) : la méthode Kanban plutôt que l'affectation.
 * Sans cadre depuis la rc.18 (lot RK) ; `compact` raccourcit les libellés au téléphone.
 */
function FlowStrip({
  stats,
  pull,
  onPull,
  title,
  compact = false,
}: {
  stats: ReturnType<typeof flow>
  pull: ReturnType<typeof nextPull>
  onPull: () => void
  title?: string
  compact?: boolean
}) {
  const item = (label: string, value: string, warn = false) => (
    <span className="flex items-baseline gap-1.5 whitespace-nowrap">
      <span className="text-muted">{label}</span>
      <span className={cn('font-data font-semibold', warn && 'text-rough')}>{value}</span>
    </span>
  )
  return (
    <div className={cn('flex items-center', compact ? 'flex-wrap gap-x-3.5 gap-y-1 -mt-1' : 'ml-auto gap-x-5')} aria-label={tr('Flux du Kanban')} role="group">
      {item(tr('En cours'), stats.limit ? `${stats.wip} / ${stats.limit}` : String(stats.wip), Boolean(stats.limit && stats.wip >= stats.limit))}
      {item(compact ? tr('Finies (30 j)') : tr('Finies sur 30 jours'), String(stats.done30))}
      {item(compact ? tr('Âge moyen') : tr('Âge moyen en cours'), stats.age === null ? '—' : tr('{n} j', { n: stats.age }))}
      {pull !== null && (
        <Button variant="link" size="word" onClick={onPull} title={title}>{tr('Prendre la tâche suivante')}</Button>
      )}
    </div>
  )
}
