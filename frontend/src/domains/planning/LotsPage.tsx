import { useMobile } from '../../lib/breakpoint'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { VAnalysis } from './FlowAnalysis'
import { useSubView, type WorkView } from '../../lib/useSubView'
import { useMemo, useState } from 'react'

import { api, type Plan, type PlanTask } from '../../api'
import { TaskLines } from '../../components/TaskLines'
import { askConfirm } from '../../components/ui/confirm'
import { LabelChips, LabelDialog, LabelFilter } from '../../components/Marks'
import { Menu, MenuContent, MenuItem, MenuLabel, MenuSeparator, MenuTrigger } from '../../components/ui/Menu'
import { QueryState } from '../../components/ui/QueryState'
import { SavedMarkView, useSaveState } from '../../components/ui/SavedMark'
import { ProjectSubHead } from '../../components/ProjectTabs'
import { TaskSheet, type SheetTask } from '../../components/TaskSheet'
import { Badge } from '../../components/ui/Badge'
import { CodeMark } from '../../components/ui/CodeMark'
import { Card } from '../../components/ui/Card'
import { Select } from '../../components/ui/Field'
import { toast } from '../../components/ui/toast'
import { originOf, toGantt } from '../../gantt/adapter'
import { criticalPath } from '../../gantt/schedule'
import { cn } from '../../lib/cn'
import { crewPeople, type Person } from '../../lib/crew'
import { day, localToday, pct as percent } from '../../lib/format'
import { storePlan } from '../../lib/planCache'
import { lotsPath, planPath } from '../../lib/router'
import { useHidden } from '../../lib/modules'
import { useMe } from '../../lib/session'
import { ByDevice } from '../../components/ui/ByDevice'
import { closeHashParam, openHashParam, useHashParam } from '../../lib/sheetParam'
import { tr } from '../../lib/i18n'
import { Initials } from '../../components/ui/Initials'
import { HelpFold } from '../../components/ui/HelpFold'

/**
 * Espace de travail du cycle en V (lot BF) : les lots (phases du planning) et leurs tâches, qui
 * fait quoi, le chemin critique. Le chef de projet affecte ; chacun ouvre sa tâche pour mettre à
 * jour l'avancement et ses sous-tâches. Le Gantt reste l'onglet Planning.
 */
export function LotsPage({ id }: { id: string }) {
  const qc = useQueryClient()
  const hidden = useHidden(useMe().data)
  const query = useQuery({ queryKey: ['plan', id], queryFn: () => api.plan.get(id) })
  const project = useQuery({ queryKey: ['project', id], queryFn: () => api.project.get(id) })
  const plan = query.data
  const crew = useQuery({ queryKey: ['crew', id], queryFn: () => api.crew.get(id), enabled: Boolean(plan?.access.can_edit) })
  // Fiche de tâche dans l'adresse (audit U02)
  const sheetId = useHashParam('tache')
  const [openRows, setOpenRows] = useState<Set<string>>(new Set())
  const [view] = useSubView<WorkView>(['travail', 'analyse'], 'travail', lotsPath(id))
  const [labelFilter, setLabelFilter] = useState('')
  const [labelling, setLabelling] = useState<PlanTask | null>(null)
  const [dragged, setDragged] = useState<string | null>(null)
  const [dropTarget, setDropTarget] = useState<{ id: string; zone: 'before' | 'into' } | null>(null)
  const [dragOverLot, setDragOverLot] = useState<string | null>(null)
  const items = useQuery({ queryKey: ['task-lines', id, 'all'], queryFn: () => api.items.list(id, {}) })
  const subCount = useMemo(() => {
    const m = new Map<string, { done: number; total: number }>()
    for (const w of items.data ?? []) {
      if (!w.task_id) continue
      const c = m.get(w.task_id) ?? { done: 0, total: 0 }
      c.total += 1
      if (w.status === 'done') c.done += 1
      m.set(w.task_id, c)
    }
    return m
  }, [items.data])
  const today = localToday()
  const critical = useMemo(() => {
    if (!plan) return new Set<string>()
    try {
      return criticalPath(toGantt(plan, originOf(plan)))
    } catch {
      return new Set<string>()
    }
  }, [plan])

  if (!plan)
    return (
      <QueryState query={query} shape="table" fallback={tr('Les lots ne se sont pas chargés.')}>
        {() => null}
      </QueryState>
    )

  const access = plan.access
  const sheetTask = sheetId ? plan.tasks.find((t) => t.id === sheetId) : undefined
  const sheet: SheetTask | null = sheetTask ? { id: sheetTask.id, name: sheetTask.name, projectId: id, project: plan.project_name, progress: sheetTask.progress, start: sheetTask.start_date, end: sheetTask.end_date, kind: sheetTask.kind, code: sheetTask.code, has_start: sheetTask.has_start } : null
  const people = crewPeople(crew.data?.members ?? [], plan.assignable ?? {})
  const nameOf = (t: PlanTask) => people.find((u) => u.id === t.assignee_id)?.name ?? t.owner ?? null
  const phases = plan.tasks.filter((t) => t.kind === 'phase')
  const work = plan.tasks.filter((t) => t.kind !== 'phase')
  // Filtre par étiquette (lot CH) : les jalons restent visibles, repères du V
  const shown = labelFilter ? work.filter((t) => t.kind !== 'task' || t.labels?.includes(labelFilter)) : work
  const groups: { lot: PlanTask | null; items: PlanTask[] }[] = [
    ...phases.map((p) => ({ lot: p, items: shown.filter((t) => t.parent_id === p.id) })),
    { lot: null, items: shown.filter((t) => !t.parent_id) },
  ].filter((g) => g.lot || g.items.length)

  const done = (next: Plan, label?: string) => {
    void storePlan(qc, id, next)
    qc.invalidateQueries({ queryKey: ['task-lines', id] })
    qc.invalidateQueries({ queryKey: ['me', 'work'] })
    if (label) toast.success(label)
  }
  const move = async (task: PlanTask, lotId: string | null, beforeId: string | null) => {
    try {
      done(await api.plan.move(task.id, lotId, beforeId))
    } catch (e) {
      toast.error((e as Error).message)
    }
  }
  const toSubtask = async (task: PlanTask, target: PlanTask) => {
    if (!(await askConfirm(tr('« {name} » devient une sous-tâche de « {name2} » ?', { name: task.name, name2: target.name }), tr('Elle perd ses dates et ses dépendances ; son titre, sa personne et son état sont gardés.'), tr('Convertir')))) return
    try {
      done(await api.plan.toSubtask(task.id, target.id), tr('« {name} » est une sous-tâche de « {name2} »', { name: task.name, name2: target.name }))
    } catch (e) {
      toast.error((e as Error).message)
    }
  }
  const remove = async (task: PlanTask) => {
    const n = subCount.get(task.id)?.total ?? 0
    if (n && !(await askConfirm(tr('Supprimer « {name} » ?', { name: task.name }), tr('La tâche et ses {n} sous-tâche{v} seront supprimées.', { n, v: n > 1 ? 's' : '' }), undefined, { trash: true }))) return
    try {
      done(await api.plan.remove(task.id))
    } catch (e) {
      toast.error((e as Error).message)
    }
  }
  const apply = async (task: PlanTask, update: { assignee_id?: string; unassign?: boolean; progress?: number; labels?: string[] }, label: string) => {
    try {
      const next = await api.plan.apply(id, { updates: [{ id: task.id, ...update }], add_dependencies: [], remove_dependencies: [], label })
      await storePlan(qc, id, next)
      qc.invalidateQueries({ queryKey: ['me', 'work'] })
      toast.success(label)
    } catch (e) {
      toast.error((e as Error).message)
    }
  }
  const addTask = async (lot: PlanTask | null, name: string) => {
    try {
      const next = await api.plan.add(id, { name, kind: 'task', parent_id: lot?.id ?? null, start_date: lot && lot.start_date > today ? lot.start_date : today })
      await storePlan(qc, id, next)
      return true
    } catch (e) {
      toast.error((e as Error).message)
      return false
    }
  }
  const late = (t: PlanTask) => (t.kind === 'milestone' ? !t.done : t.progress < 100) && t.end_date < today
  const canUpdate = access.can_edit || access.can_update_progress

  return (
    <div className="flex flex-col gap-5">
      <ProjectSubHead id={id} name={plan.project_name} project={project.data} active="travail" subtitle={tr('Par phases · {length} lots · {length2} tâches · {progress} % réalisé', { length: phases.length, length2: work.filter((t) => t.kind === 'task').length, progress: plan.progress })} />
      <div className="flex flex-wrap items-center gap-4">
        {view === 'travail' && <LabelFilter value={labelFilter} onChange={setLabelFilter} />}
      </div>
      {labelling && (
        <LabelDialog
          title={`« ${labelling.name} »`}
          value={labelling.labels ?? []}
          onSave={(labels) => apply(labelling, { labels }, tr('Étiquettes de « {name} »', { name: labelling.name }))}
          onClose={() => setLabelling(null)}
        />
      )}
      {view === 'analyse' && <VAnalysis projectId={id} />}
      <div className={view === 'analyse' ? 'hidden' : 'contents'}>
      <HelpFold id="lots">
        <ByDevice
          pointer={tr('Un lot par phase. Le chef de projet affecte et range les tâches : glissez une tâche pour la déplacer, déposez-la sur la moitié basse d’une autre pour en faire une sous-tâche ; au clavier, Alt+↑ et Alt+↓ rangent la tâche sélectionnée ; clic droit ou « … » pour les actions.')}
          touch={tr('Un lot par phase. Appui long ou « … » sur une tâche : ses actions.')}
        />{' '}
        <span className="font-semibold text-rough">●</span>{' '}
        {hidden.has('planning') ? tr('chemin critique.') : <>{tr('chemin critique. Dates et dépendances : le')}{' '}<a href={planPath(id)}>{tr('Gantt')}</a>.</>}
      </HelpFold>
      {groups.map(({ lot, items }) => {
        const done = items.filter((t) => t.kind === 'task' && t.progress >= 100).length
        const tasks = items.filter((t) => t.kind === 'task')
        return (
          <Card key={lot?.id ?? 'hors-lot'} className="min-w-0">
            <header className="flex flex-wrap items-baseline gap-x-3 gap-y-1 border-b border-line bg-sunken px-5 py-2.5 max-lg:px-3">
              <h2 className="m-0 text-[length:var(--sl-text)] font-semibold">{lot ? lot.name : tr('Hors lot')}</h2>
              {lot && (
                <span className="text-[length:var(--sl-text-small)] text-muted max-lg:order-last max-lg:w-full">
                  {day(lot.start_date, false)} → {day(lot.end_date)} · {percent(lot.progress)}
                </span>
              )}
              <span className="ml-auto font-data text-[length:var(--sl-text-small)] text-muted">{tr('{done} / {length} finies', { done, length: tasks.length })}</span>
            </header>
            <ul
              className={cn('m-0 flex list-none flex-col p-0', dragOverLot === (lot?.id ?? 'none') && 'bg-accent-soft/40')}
              onDragOver={(e) => {
                if (!dragged || !access.can_edit) return
                e.preventDefault()
                setDragOverLot(lot?.id ?? 'none')
              }}
              onDragLeave={() => setDragOverLot(null)}
              onDrop={(e) => {
                e.preventDefault()
                setDragOverLot(null)
                const t = plan.tasks.find((x) => x.id === dragged)
                if (t && !dropTarget) move(t, lot?.id ?? null, null)
                setDragged(null)
              }}
            >
              {items.map((t) => (
                <TaskRow
                  key={t.id}
                  t={t}
                  critical={critical.has(t.id)}
                  late={late(t)}
                  people={people}
                  owner={nameOf(t)}
                  edit={access.can_edit}
                  canUpdate={canUpdate}
                  subtasks={subCount.get(t.id)}
                  open={openRows.has(t.id)}
                  onToggle={() => setOpenRows((o) => (o.has(t.id) ? new Set([...o].filter((x) => x !== t.id)) : new Set([...o, t.id])))}
                  projectId={id}
                  lots={phases}
                  tasks={plan.tasks.filter((x) => x.kind === 'task' && x.id !== t.id)}
                  onOpen={() => openHashParam('tache', t.id)}
                  onApply={(u, label) => apply(t, u, label)}
                  onMove={(lotId) => move(t, lotId, null)}
                  onSubtask={(target) => toSubtask(t, target)}
                  onDelete={() => remove(t)}
                  onLabels={() => setLabelling(t)}
                  onShift={(dir) => {
                    const i = items.findIndex((x) => x.id === t.id)
                    const j = i + dir
                    if (j < 0 || j >= items.length) return
                    const before = dir < 0 ? items[j].id : items[j + 1]?.id ?? null
                    void move(t, lot?.id ?? null, before).then(() =>
                      requestAnimationFrame(() => document.querySelector<HTMLElement>(`[data-row="${t.id}"]`)?.focus()),
                    )
                  }}
                  drag={{
                    dragging: dragged === t.id,
                    target: dropTarget?.id === t.id ? dropTarget.zone : null,
                    start: () => setDragged(t.id),
                    end: () => {
                      setDragged(null)
                      setDropTarget(null)
                    },
                    over: (zone) => dragged && dragged !== t.id && setDropTarget({ id: t.id, zone }),
                    drop: () => {
                      const src = plan.tasks.find((x) => x.id === dragged)
                      const zone = dropTarget?.zone
                      setDragged(null)
                      setDropTarget(null)
                      if (!src || src.id === t.id) return
                      if (zone === 'into' && t.kind === 'task' && src.kind === 'task') toSubtask(src, t)
                      else move(src, t.parent_id, t.id)
                    },
                  }}
                />
              ))}
            </ul>
            {access.can_edit && <AddTask onAdd={(name) => addTask(lot, name)} />}
          </Card>
        )
      })}
      </div>
      <TaskSheet task={sheet} canUpdate={Boolean(sheet && canUpdate)} canEdit={access.can_edit} onClose={() => closeHashParam('tache')} />
    </div>
  )
}

function AddTask({ onAdd }: { onAdd: (name: string) => Promise<boolean> }) {
  // Au téléphone, pas de touche Entrée à annoncer (revue du design, 0.1.18)
  const mobile = useMobile()
  const [name, setName] = useState('')
  const [busy, setBusy] = useState(false)
  const [saved, track] = useSaveState()
  return (
    <form
      className="flex flex-wrap items-center gap-x-2 border-t border-line px-5"
      onSubmit={async (e) => {
        e.preventDefault()
        if (!name.trim() || busy) return
        setBusy(true)
        if (await track(onAdd(name.trim()))) setName('')
        setBusy(false)
      }}
    >
      <span aria-hidden="true" className="text-muted">
        +
      </span>
      <input
        aria-label={tr('Nouvelle tâche du lot')}
        placeholder={mobile ? tr('Nouvelle tâche du lot') : tr('Nouvelle tâche du lot, Entrée pour créer')}
        value={name}
        disabled={busy}
        onChange={(e) => setName(e.target.value)}
        className="h-10 min-w-0 flex-1 border-0 bg-transparent text-ink outline-none placeholder:text-muted"
      />
      <SavedMarkView state={saved} />
    </form>
  )
}


type Drag = {
  dragging: boolean
  target: 'before' | 'into' | null
  start: () => void
  end: () => void
  over: (zone: 'before' | 'into') => void
  drop: () => void
}

/** Une ligne de lot : dépliable (sous-tâches), actions sur place, clic droit, glisser-déposer. */
function TaskRow(props: {
  t: PlanTask
  critical: boolean
  late: boolean
  people: Person[]
  owner: string | null
  edit: boolean
  canUpdate: boolean
  subtasks?: { done: number; total: number }
  open: boolean
  onToggle: () => void
  projectId: string
  lots: PlanTask[]
  tasks: PlanTask[]
  onOpen: () => void
  onApply: (u: { assignee_id?: string; unassign?: boolean; progress?: number; labels?: string[] }, label: string) => void
  onMove: (lotId: string | null) => void
  onSubtask: (target: PlanTask) => void
  onDelete: () => void
  onLabels: () => void
  /** Clavier (lot CR) : Alt+↑ / Alt+↓ range la tâche, comme le glisser-déposer */
  onShift: (dir: -1 | 1) => void
  drag: Drag
}) {
  const { t, drag } = props
  const [menu, setMenu] = useState(false)
  const isTask = t.kind === 'task'
  return (
    <li
      draggable={props.edit}
      onDragStart={(e) => {
        e.dataTransfer.effectAllowed = 'move'
        e.dataTransfer.setData('text/plain', t.id)
        drag.start()
      }}
      onDragEnd={drag.end}
      onDragOver={(e) => {
        if (!props.edit) return
        e.preventDefault()
        e.stopPropagation()
        const r = e.currentTarget.getBoundingClientRect()
        drag.over(isTask && e.clientY > r.top + r.height / 2 ? 'into' : 'before')
      }}
      onDrop={(e) => {
        e.preventDefault()
        e.stopPropagation()
        drag.drop()
      }}
      onContextMenu={(e) => {
        e.preventDefault()
        setMenu(true)
      }}
      tabIndex={props.edit ? 0 : undefined}
      data-row={t.id}
      aria-keyshortcuts={props.edit ? tr('Alt+ArrowUp Alt+ArrowDown') : undefined}
      onKeyDown={(e) => {
        if (!props.edit || !e.altKey || e.target !== e.currentTarget) return
        if (e.key === 'ArrowUp' || e.key === 'ArrowDown') {
          e.preventDefault()
          props.onShift(e.key === 'ArrowUp' ? -1 : 1)
        }
      }}
      className={cn(
        'flex flex-col border-b border-line last:border-0',
        drag.dragging && 'opacity-40',
        drag.target === 'before' && 'shadow-[inset_0_2px_0_var(--sl-accent)]',
        drag.target === 'into' && 'bg-accent-soft',
      )}
    >
      {/* Au téléphone, deux lignes (retour du 2 novembre) : la tâche et ses actions, puis son détail */}
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1 px-3 py-1.5 max-lg:gap-x-1.5 max-lg:gap-y-0 max-lg:py-1">
        <button
          type="button"
          aria-label={props.open ? tr('Replier {name}', { name: t.name }) : tr('Déplier {name}', { name: t.name })}
          aria-expanded={props.open}
          disabled={!isTask}
          onClick={props.onToggle}
          className={cn('min-h-[var(--sl-target-min)] min-w-[var(--sl-target-min)] text-muted hover:text-ink', !isTask && 'invisible max-lg:hidden')}
        >
          {props.open ? '▾' : '▸'}
        </button>
        {/* Revue du design (0.1.18) : au téléphone, le chemin critique est écrit sur la ligne du
            détail ; le point rouge sans légende ne reste que pour un jalon */}
        <span className={cn('w-2 text-center', props.critical ? cn('text-rough max-lg:w-3', isTask && 'max-lg:hidden') : 'text-transparent max-lg:hidden')} title={props.critical ? tr('Chemin critique') : undefined}>
          {t.kind === 'milestone' ? '◆' : '●'}
        </span>
        {isTask && (
          <input
            type="checkbox"
            aria-label={tr('{name} : terminée', { name: t.name })}
            checked={t.progress >= 100}
            disabled={!props.canUpdate}
            onChange={(e) => props.onApply({ progress: e.target.checked ? 100 : 0 }, e.target.checked ? tr('« {name} » terminée', { name: t.name }) : tr('« {name} » rouverte', { name: t.name }))}
            className="accent-[var(--sl-accent)]"
          />
        )}
        <button type="button" disabled={!isTask} onClick={props.onOpen} className={cn('min-w-[11rem] flex-1 truncate text-left font-medium hover:text-accent disabled:hover:text-ink max-lg:min-w-0 max-lg:basis-0 max-lg:whitespace-normal', t.progress >= 100 && isTask && 'text-muted line-through')}>
          <CodeMark code={t.code} fixed className="mr-1.5 font-normal" />
          {t.name}
        </button>
        <div className={cn('contents', isTask && 'max-lg:order-last max-lg:flex max-lg:w-full max-lg:flex-wrap max-lg:items-center max-lg:gap-x-3')}>
        <LabelChips ids={t.labels} />
        {props.subtasks && (
          <span className="font-data text-[length:var(--sl-text-min)] text-muted" title={tr('Sous-tâches finies')}>
            {props.subtasks.done}/{props.subtasks.total}
          </span>
        )}
        {props.late && <Badge tone="rough">{tr('En retard')}</Badge>}
        <span className="w-40 text-right text-[length:var(--sl-text-small)] text-muted max-lg:w-auto max-lg:text-left">
          {t.kind === 'milestone' ? (
            day(t.start_date)
          ) : (
            <>
              {/* L'année est dans l'en-tête du lot : au téléphone, la place va au nom de la personne */}
              {day(t.start_date, false)} → <span className="max-lg:hidden">{day(t.end_date)}</span>
              <span className="lg:hidden">{day(t.end_date, false)}</span>
            </>
          )}
        </span>
        {isTask && props.critical && <span className="text-[length:var(--sl-text-min)] font-medium lg:hidden">{tr('chemin critique')}</span>}
        {/* Au téléphone : une tâche, une ligne de détail en lecture (avancement, personne) ; les
            réglages s'ouvrent en touchant la tâche, plus de listes déroulantes dans la liste */}
        {isTask && (
          <span className="ml-auto flex items-center gap-2 text-[length:var(--sl-text-small)] lg:hidden">
            <span className="font-data font-medium">{percent(t.progress)}</span>
            {props.owner && <span className="max-w-32 truncate text-muted">{props.owner}</span>}
          </span>
        )}
        {isTask && (
          <>
            {props.canUpdate ? (
              <select
                aria-label={tr('Avancement de {name}', { name: t.name })}
                value={[0, 25, 50, 75, 100].includes(t.progress) ? t.progress : ''}
                onChange={(e) => props.onApply({ progress: Number(e.target.value) }, `« ${t.name} » : ${percent(e.target.value)}`)}
                // Revue du design (0.1.18) : une liste de ligne ne montre son cadre qu'au survol ou au clavier
                className="h-8 w-[5.5rem] rounded-ui-sm border border-transparent bg-transparent px-1 text-right font-data hover:border-line-strong focus:border-line-strong max-lg:hidden"
              >
                {![0, 25, 50, 75, 100].includes(t.progress) && <option value="">{percent(t.progress)}</option>}
                {[0, 25, 50, 75, 100].map((v) => (
                  <option key={v} value={v}>
                    {percent(v)}
                  </option>
                ))}
              </select>
            ) : (
              <span className="w-12 text-right font-data max-lg:hidden">{percent(t.progress)}</span>
            )}
            {props.edit && props.people.length > 0 ? (
              <span className="flex w-44 items-center gap-1.5 max-lg:hidden">
                <Initials name={props.owner} size={20} />
                <Select
                  aria-label={tr('Personne affectée à {name}', { name: t.name })}
                  className={cn('min-w-0 flex-1 border-transparent bg-transparent hover:border-line-strong focus:border-line-strong', !t.assignee_id && 'text-muted')}
                  value={t.assignee_id ?? ''}
                  onChange={(e) => {
                    const v = e.target.value
                    const who = props.people.find((u) => u.id === v)
                    props.onApply(v ? { assignee_id: v } : { unassign: true }, who ? tr('« {name} » confiée à {name2}', { name: t.name, name2: who.name }) : tr('« {name} » : plus de personne affectée', { name: t.name }))
                  }}
                >
                  <option value="">{t.owner ? `${t.owner} (import)` : tr('Non affectée')}</option>
                  {props.people.map((u) => (
                    <option key={u.id} value={u.id}>
                      {u.name}
                    </option>
                  ))}
                </Select>
              </span>
            ) : (
              <span className="flex w-44 min-w-0 items-center gap-1.5 text-[length:var(--sl-text-small)] text-muted max-lg:hidden"><Initials name={props.owner} size={20} /><span className="truncate">{props.owner ?? tr('Non affectée')}</span></span>
            )}
          </>
        )}
        </div>
        <Menu open={menu} onOpenChange={setMenu}>
          <MenuTrigger asChild>
            <button type="button" aria-label={tr('Actions sur {name}', { name: t.name })} className="inline-flex min-h-[var(--sl-target-min)] min-w-[var(--sl-target-min)] items-center justify-center rounded-ui-sm px-1.5 text-muted hover:bg-sunken hover:text-ink">
              …
            </button>
          </MenuTrigger>
          <MenuContent>
            {isTask && <MenuItem onSelect={props.onOpen}>{tr('Ouvrir la fiche')}</MenuItem>}
            {isTask && <MenuItem onSelect={props.onToggle}>{props.open ? tr('Replier les sous-tâches') : tr('Voir les sous-tâches')}</MenuItem>}
            {props.edit && (
              <>
                <MenuSeparator />
                <MenuLabel>{tr('Déplacer vers')}</MenuLabel>
                {props.lots
                  .filter((l) => l.id !== t.parent_id)
                  .map((l) => (
                    <MenuItem key={l.id} onSelect={() => props.onMove(l.id)}>
                      {l.name}
                    </MenuItem>
                  ))}
                {t.parent_id && <MenuItem onSelect={() => props.onMove(null)}>{tr('Hors lot')}</MenuItem>}
                {isTask && (
                  <>
                    <MenuSeparator />
                    <MenuItem onSelect={props.onLabels}>{tr('Étiquettes…')}</MenuItem>
                  </>
                )}
                {isTask && props.tasks.length > 0 && (
                  <>
                    <MenuSeparator />
                    <MenuLabel>{tr('En faire une sous-tâche de')}</MenuLabel>
                    {props.tasks.slice(0, 12).map((x) => (
                      <MenuItem key={x.id} onSelect={() => props.onSubtask(x)}>
                        {x.name}
                      </MenuItem>
                    ))}
                  </>
                )}
                <MenuSeparator />
                <MenuItem onSelect={props.onDelete}>{tr('Supprimer')}</MenuItem>
              </>
            )}
          </MenuContent>
        </Menu>
      </div>
      {props.open && isTask && (
        <div className="px-3 pb-3 pl-14">
          <TaskLines projectId={props.projectId} holder={{ task_id: t.id }} canUpdate={props.canUpdate} canDelete={props.edit} label={tr('Sous-tâches')} />
        </div>
      )}
    </li>
  )
}
