import { pct as percent } from '../lib/format'
import { useEffect, useLayoutEffect, useMemo, useRef, useState, type KeyboardEvent, type PointerEvent } from 'react'
import { Button } from '../components/ui/Button'
import { EditableNumber, EditableText } from '../components/ui/Editable'
import { ThreadBadge, threadTotal } from '../components/TaskThreadDialog'
import { cn } from '../lib/cn'
import { monthLabelShift, todayBadgeLow } from './todayBadge'
import { ActionsButton, type Action } from '../components/ui/ContextMenu'
import {
  addDependency,
  criticalPath,
  CycleError,
  end,
  linkOf,
  movePhase,
  moveTask,
  moveTasks,
  referenceGap,
  resizeTask,
  setPredecessors,
  withProgress,
  type Link,
  type Task,
} from './schedule'
import { clampLabelWidth, defaultLabelWidth, LABEL_MIN, readLabelWidth, storeLabelWidth } from './labelColumn'
import { durationLabel, parsePredecessors, predecessorText } from './sheetInput'
import { clampColumn, fitSheet, readChosen, sheetColumns, storeChosen, type Chosen, type ExtraKey, type SheetKey } from './sheetColumns'
import { SheetCells, SheetHeader, useEscapeClears, type SheetSource } from './SheetCells'
import { EXCEPTIONAL_STRIPES, MilestoneMark, PhaseMark, VENDOR_STRIPES } from './GanttMarks'
import { dayMonthShort, monthsShort, tr } from '../lib/i18n'
import { scrollBehavior } from '../lib/motion'
import { itemBox } from '../components/ui/Card' // le cadre du Gantt n'est pas une section : jamais aplati en Registre
import { CodeMark } from '../components/ui/CodeMark'
import { coded } from '../lib/codes'
export type Scale = 'day' | 'week' | 'month'
const PX: Record<Scale, number> = { day: 28, week: 10, month: 3.6 }
/** Colonne des libellés au téléphone : réduite pour laisser voir les barres (sur ordinateur, voir labelColumn). */
const compactLabelWidth = (available: number) => Math.round(Math.min(220, Math.max(130, available * 0.4)))
const HEADER_H = 52
const OVERSCAN = 8
const months = monthsShort()

type Mode = 'move' | 'resize' | 'phase' | 'link'
interface Drag {
  id: string
  mode: Mode
  x0: number
  start0: number
  duration0: number
  delta: number
  pointer?: { x: number; y: number }
}

export interface GanttProps {
  tasks: Task[]
  /** Origine du calendrier (ms, minuit UTC d'un lundi) : le jour 0. */
  origin: number
  /** Jour d'aujourd'hui depuis l'origine (ligne verticale), s'il est dans le planning. */
  today?: number
  onCommit: (next: Task[], label: string) => void
  onError: (message: string) => void
  onDelete?: (task: Task) => void
  onAddTask?: (phase: Task) => void
  editTaskId?: string | null // ligne tout juste créée : son nom s'ouvre en saisie
  /** Glisser une ligne (lot CF) : la ranger avant une autre, ou dans un lot */
  onReorder?: (task: Task, phaseId: string | null, beforeId: string | null) => void
  scale: Scale
  rowHeight: number
  showCritical: boolean
  directionView: boolean
  collapsed: Set<string>
  onToggle: (phaseId: string) => void
  /** Hauteur maximale de la zone défilante. */
  maxHeight?: string
  /** Lecture seule : ni déplacement, ni durée, ni lien, ni renommage (section 8 bis). */
  readOnly?: boolean
  /** Tâches de la personne connectée (responsable ou affectée), mises en évidence (E9). */
  mine?: Set<string>
  /** En lecture seule, l'avancement de ces tâches reste modifiable (contributeur, prestataire). */
  canEditProgress?: (task: Task) => boolean
  /** Sprints et Lull d'un projet agile (jours depuis l'origine, fin exclue) : bande sous l'en-tête. */
  sprints?: { id: string; code?: string | null; name: string; kind: 'sprint' | 'lull' | 'kickoff'; start: number; end: number; status: string }[]
  /** Ouvre les échanges et documents d'une tâche (lot V1). */
  onOpenThread?: (task: Task) => void
  /** Nombre de messages et de documents par tâche. */
  threadCounts?: Record<string, { comments: number; attachments: number }>
  /**
   * Téléphone (retour du 1er novembre) : lecture au doigt. Les barres ne se déplacent pas (le doigt
   * fait défiler), les boutons de ligne disparaissent pour laisser le nom lisible, et un appui sur
   * une ligne ou une barre ouvre sa fiche, avec le nom entier, les dates et l'avancement.
   */
  compact?: boolean
  /**
   * Gantt « tableur » (E1, 0.1.10) : colonnes Début, Fin, Durée et Responsable à côté des noms,
   * modifiables comme dans un tableur ; la barre suit. Sur ordinateur seulement.
   */
  sheet?: SheetSource & {
    /** Colonnes ajoutées par la personne (0.4.0) ; sans elles, les six du tableur */
    extra?: readonly ExtraKey[]
  }
}

/** Déplacement d'une barre choisie avec d'autres (0.4.0) : toute la sélection suit, en un envoi. */
const inGroup = (selected: ReadonlySet<string>, id: string) => selected.size > 1 && selected.has(id)

/** « 3 éléments décalés de +2 j », « 1 élément décalé de −1 j » (relecture ergonome 0.4.0) */
const groupLabel = (n: number, delta: number) => {
  const d = delta > 0 ? `+${delta}` : `−${-delta}`
  return n === 1 ? tr('1 élément décalé de {delta} j', { delta: d }) : tr('{n} éléments décalés de {delta} j', { n, delta: d })
}

function apply(tasks: Task[], drag: Drag | null, selected: ReadonlySet<string> = new Set()): Task[] {
  if (!drag || drag.delta === 0) return tasks
  if (drag.mode === 'move' && inGroup(selected, drag.id)) return moveTasks(tasks, selected, drag.delta)
  if (drag.mode === 'move') return moveTask(tasks, drag.id, drag.start0 + drag.delta)
  if (drag.mode === 'resize') return resizeTask(tasks, drag.id, drag.duration0 + drag.delta)
  if (drag.mode === 'phase') return movePhase(tasks, drag.id, drag.delta)
  return tasks
}

/**
 * Gantt éditable : glisser une barre la déplace, étirer son bord droit change sa durée, tirer le
 * point à sa droite vers une autre barre crée une dépendance. Au clavier : flèches pour déplacer,
 * Maj + flèches pour la durée. Seules les lignes visibles sont dessinées (rendu virtualisé).
 */
export function GanttChart(props: GanttProps) {
  const { tasks, origin, scale, rowHeight, showCritical, directionView, collapsed } = props
  const px = PX[scale]
  const [drag, setDrag] = useState<Drag | null>(null)
  const [rowDrag, setRowDrag] = useState<string | null>(null)
  const [rowOver, setRowOver] = useState<string | null>(null)
  const overlay = useRef<HTMLDivElement>(null)
  const scroller = useRef<HTMLDivElement>(null)
  const [viewport, setViewport] = useState({ top: 0, height: 800, width: 1200 })
  const [chosenWidth, setChosenWidth] = useState<number | null>(() => readLabelWidth())
  const resizing = useRef<{ x0: number; w0: number } | null>(null)
  const chooseWidth = (w: number | null) => {
    const next = w === null ? null : clampLabelWidth(w, viewport.width)
    setChosenWidth(next)
    storeLabelWidth(next)
  }
  // Colonnes du tableur tirées à la main (N17), gardées dans le navigateur
  const [chosenCols, setChosenCols] = useState<Chosen>(() => readChosen())
  // Sélection de plusieurs lignes (0.4.0) : Ctrl, Cmd ou Maj + clic sur le nom ; un seul envoi
  const [selected, setSelected] = useState<ReadonlySet<string>>(() => new Set())
  useEscapeClears(selected.size > 0, () => setSelected(new Set())) // Échap, où que soit le focus
  const chooseColumn = (key: SheetKey, w: number | null, keep = true) => {
    setChosenCols((prev) => {
      const next = { ...prev }
      if (w === null) delete next[key]
      else next[key] = clampColumn(key, w)
      if (keep) storeChosen(next)
      return next
    })
  }

  useLayoutEffect(() => {
    const el = scroller.current
    if (!el) return
    const measure = () => setViewport({ top: el.scrollTop, height: el.clientHeight, width: el.clientWidth })
    measure()
    const observer = new ResizeObserver(measure)
    observer.observe(el)
    return () => observer.disconnect()
  }, [])

  const fmt = (day: number) => {
    const d = new Date(origin + day * 86_400_000)
    return `${d.getUTCDate()} ${months[d.getUTCMonth()]} ${d.getUTCFullYear()}`
  }

  const view = useMemo(() => apply(tasks, drag, selected), [tasks, drag, selected])
  const critical = useMemo(() => (showCritical ? criticalPath(view) : new Set<string>()), [view, showCritical])

  const rows = view.filter((t) => {
    if (directionView) return t.isPhase || t.milestone
    return t.isPhase || !t.phaseId || !collapsed.has(t.phaseId)
  })
  const compact = Boolean(props.compact)
  const sheet = compact ? undefined : props.sheet
  // Colonnes au choix (0.4.0) : sans référence figée, ni écart ni dates réelles
  const columns = sheetColumns(sheet?.extra ?? [], viewport.width, tasks.some((t) => t.refStart !== undefined))
  const naturalSheet = columns.reduce((s, c) => s + (chosenCols[c.key] ?? c.width), 0)
  const room = Math.max(320, viewport.width - (sheet ? naturalSheet : 0))
  // Colonne des noms (#149) : ajustée au nom le plus long, ou à la largeur tirée à la main
  const wantedLabel = compact ? compactLabelWidth(viewport.width) : chosenWidth !== null ? clampLabelWidth(chosenWidth, room) : defaultLabelWidth(rows.map((t) => (t.code ? t.code.padEnd(6) + ' ' : '') + t.name + (t.vendor ? tr(' Presta.') : '') + (props.threadCounts?.[t.id] ? ' 00' : '')), room)
  // Tableur (N17) : noms et colonnes cèdent de la place pour garder la frise lisible à 1366 px
  const fitted = sheet ? fitSheet(viewport.width, wantedLabel, chosenCols, { labelMin: LABEL_MIN, labelChosen: chosenWidth !== null }, columns) : null
  const LABEL_W = fitted ? fitted.label : wantedLabel
  const colWidths = fitted?.widths
  const SHEET = colWidths ? columns.reduce((s, c) => s + colWidths[c.key], 0) : 0
  // Numéro de chaque ligne (N17), comme dans MS Project : sa place dans le planning entier
  const numberOf = new Map(tasks.map((t, i) => [t.id, i + 1]))
  /** Bord gauche de la frise : noms, puis colonnes du tableur */
  const LEFT_W = LABEL_W + SHEET
  const narrow = compact || LABEL_W < 240
  const rowIndex = new Map(rows.map((t, i) => [t.id, i]))
  const days = Math.max(120, Math.max(0, ...view.map(end)) + 28)
  const width = days * px
  const byId = new Map(view.map((t) => [t.id, t]))

  // Fenêtre de lignes réellement dessinées
  const first = Math.max(0, Math.floor((viewport.top - HEADER_H) / rowHeight) - OVERSCAN)
  const last = Math.min(rows.length, Math.ceil((viewport.top + viewport.height) / rowHeight) + OVERSCAN)
  const visible = rows.slice(first, last)
  const shown = new Set(visible.map((t) => t.id))

  const readOnly = Boolean(props.readOnly) || compact
  const openSheet = (task: Task) => {
    if (compact && !task.isPhase) props.onOpenThread?.(task)
  }
  // touch-none : au doigt, le glisser déplace la barre au lieu de faire défiler la page
  const grab = readOnly ? 'cursor-default' : 'cursor-grab touch-none active:cursor-grabbing'
  const progressEditable = (task: Task) => !readOnly || Boolean(props.canEditProgress?.(task))

  const begin = (e: PointerEvent<HTMLElement>, task: Task, mode: Mode) => {
    if (e.button !== 0 || readOnly) return
    e.preventDefault()
    e.stopPropagation()
    e.currentTarget.setPointerCapture(e.pointerId)
    setDrag({ id: task.id, mode, x0: e.clientX, start0: task.start, duration0: task.duration, delta: 0 })
  }

  const track = (e: PointerEvent<HTMLElement>) => {
    if (!drag) return
    const delta = Math.round((e.clientX - drag.x0) / px)
    const rect = overlay.current?.getBoundingClientRect()
    const pointer = rect ? { x: e.clientX - rect.left, y: e.clientY - rect.top } : undefined
    if (delta !== drag.delta || drag.mode === 'link') setDrag({ ...drag, delta, pointer })
  }

  const finish = (e: PointerEvent<HTMLElement>) => {
    if (!drag) return
    const current = drag
    setDrag(null)
    const task = byId.get(current.id)
    if (!task) return
    if (current.mode === 'link') {
      const target = document
        .elementsFromPoint(e.clientX, e.clientY)
        .map((el) => (el as HTMLElement).closest?.('[data-task-id]') as HTMLElement | null)
        .find((el) => el && el.dataset.taskId !== current.id)
      const to = target?.dataset.taskId ? byId.get(target.dataset.taskId) : undefined
      if (!to || to.isPhase) return
      try {
        props.onCommit(addDependency(tasks, current.id, to.id), tr('Lien : « {name} » avant « {name2} »', { name: task.name, name2: to.name }))
      } catch (error) {
        props.onError(error instanceof CycleError ? tr('Ce lien créerait une boucle de dépendances') : String(error))
      }
      return
    }
    if (current.delta === 0) return
    const next = apply(tasks, current, selected)
    const moved = next.find((t) => t.id === current.id)!
    const label =
      current.mode === 'resize'
        ? durationLabel(task.name, moved.duration)
        : current.mode === 'phase'
          ? tr('Phase « {name} » décalée de {delta} jours', { name: task.name, delta: current.delta })
          : inGroup(selected, task.id)
            ? groupLabel(selected.size, current.delta)
            : tr('« {name} » déplacé au {fmt}', { name: task.name, fmt: fmt(moved.start) })
    props.onCommit(next, label)
  }

  /** Enregistre un déplacement ou une durée d'après ce que le calcul a réellement produit (A1) */
  const commitTask = (next: Task[], task: Task, what: 'start' | 'duration') => {
    const moved = next.find((t) => t.id === task.id)!
    if (what === 'start' && moved.start === task.start) return
    if (what === 'duration' && moved.duration === task.duration) return
    props.onCommit(next, what === 'start' ? tr('« {name} » déplacé au {fmt}', { name: task.name, fmt: fmt(moved.start) }) : durationLabel(task.name, moved.duration))
  }

  const onKey = (e: KeyboardEvent<HTMLElement>, task: Task) => {
    // Entrée ouvre la fiche, comme le double-clic (A7)
    if (e.key === 'Enter' && !task.isPhase && props.onOpenThread) {
      e.preventDefault()
      props.onOpenThread(task)
      return
    }
    if (e.key === ' ' && !readOnly && viewport.width >= 640 && !task.isPhase) {
      // Espace : choisir la ligne (sélection multiple au clavier, relecture ergonome 0.4.0)
      e.preventDefault()
      toggleSelected(task)
      return
    }
    const step = e.key === 'ArrowRight' ? 1 : e.key === 'ArrowLeft' ? -1 : 0
    if (!step || readOnly) return
    e.preventDefault()
    if (inGroup(selected, task.id) && !e.shiftKey) shiftGroup(step)
    else if (task.isPhase) props.onCommit(movePhase(tasks, task.id, step), tr('Phase « {name} » décalée', { name: task.name }))
    else if (e.shiftKey && !task.milestone) commitTask(resizeTask(tasks, task.id, task.duration + step), task, 'duration')
    else commitTask(moveTask(tasks, task.id, task.start + step), task, 'start')
  }

  const rename = (task: Task, name: string) => {
    if (!name || name === task.name) return
    props.onCommit(
      tasks.map((t) => (t.id === task.id ? { ...t, name } : t)),
      tr('Renommé : « {name} »', { name }),
    )
  }

  /** Prédécesseurs saisis dans le tableur (N17 ; types et décalages en 0.4.0) : la suite est repoussée, une boucle refusée */
  const linkTo = (task: Task, { ids, links }: { ids: string[]; links: Record<string, Link> }) => {
    const sameLink = (d: string) => linkOf(task, d).type === (links[d]?.type ?? 'FS') && linkOf(task, d).lag === (links[d]?.lag ?? 0)
    if (ids.length === task.deps.length && ids.every((d) => task.deps.includes(d) && sameLink(d))) return
    try {
      const shownList = predecessorText(ids, numberOf, links)
      props.onCommit(
        setPredecessors(tasks, task.id, ids, links),
        shownList ? tr('Prédécesseurs de « {name} » : {list}', { name: task.name, list: shownList }) : tr('Prédécesseurs de « {name} » retirés', { name: task.name }),
      )
    } catch (error) {
      props.onError(error instanceof CycleError ? tr('Ce lien créerait une boucle de dépendances') : String(error))
    }
  }

  // Avancement (0.4.0) : avec une référence figée, quitter 0 % ou atteindre 100 % propose les dates réelles
  const todayDay = props.today ?? Math.floor((Date.now() - origin) / 86_400_000)
  const setProgress = (task: Task, progress: number) =>
    props.onCommit(
      tasks.map((t) => (t.id === task.id ? withProgress(t, progress, todayDay) : t)),
      `« ${task.name} » : ${percent(progress)}`,
    )
  const setActual = (task: Task, field: 'actualStart' | 'actualEnd', day: number | undefined) => {
    if (day === task[field]) return
    const next = { actualStart: task.actualStart, actualEnd: task.actualEnd, [field]: day }
    if (next.actualStart !== undefined && next.actualEnd !== undefined && next.actualEnd < next.actualStart) {
      props.onError(tr('La fin réelle ne peut pas précéder le début réel'))
      return
    }
    props.onCommit(
      tasks.map((t) => (t.id === task.id ? { ...t, [field]: day } : t)),
      day === undefined ? tr('« {name} » : date réelle retirée', { name: task.name }) : tr('« {name} » : {label} au {fmt}', { name: task.name, label: field === 'actualStart' ? tr('début réel') : tr('fin réelle'), fmt: fmt(day) }),
    )
  }

  /** Décale toute la sélection d'un coup (0.4.0) : un seul envoi, la suite recalée une fois */
  const shiftGroup = (delta: number) => {
    const next = moveTasks(tasks, selected, delta)
    if (next !== tasks) props.onCommit(next, groupLabel(selected.size, delta))
  }
  const toggleSelected = (task: Task) =>
    setSelected((prev) => {
      const next = new Set(prev)
      if (next.has(task.id)) next.delete(task.id)
      else next.add(task.id)
      return next
    })

  // Graduations
  const monthTicks: { x: number; label: string }[] = []
  const minorTicks: { x: number; label: string }[] = []
  for (let d = 0; d < days; d++) {
    const date = new Date(origin + d * 86_400_000)
    if (d === 0 || date.getUTCDate() === 1) {
      // Un mois entamé trop près du suivant laisse sa place (évite les étiquettes superposées)
      const previous = monthTicks[monthTicks.length - 1]
      if (previous && d * px - previous.x < 72) monthTicks.pop()
      monthTicks.push({ x: d * px, label: `${months[date.getUTCMonth()]} ${date.getUTCFullYear()}` })
    }
    if (scale === 'day') minorTicks.push({ x: d * px, label: String(date.getUTCDate()) })
    if (scale === 'week' && d % 7 === 0) minorTicks.push({ x: d * px, label: dayMonthShort(date) })
  }
  const grid =
    scale === 'month'
      ? 'none'
      : `repeating-linear-gradient(90deg, transparent 0 ${7 * px - 1}px, var(--sl-line) ${7 * px - 1}px ${7 * px}px)`

  const barH = Math.min(20, Math.round(rowHeight * 0.46))
  const y = (id: string) => (rowIndex.get(id) ?? 0) * rowHeight + rowHeight / 2
  const linkFrom = drag?.mode === 'link' ? byId.get(drag.id) : undefined
  const showToday = props.today !== undefined && props.today >= 0 && props.today < days
  const badgeLow = todayBadgeLow(minorTicks.length)

  // Ouverture sur aujourd'hui (#303, USA-05) : le jour se place au quart gauche de la frise, une
  // fois par échelle ; le bouton « Aujourd'hui » de l'écran y ramène (événement de fenêtre)
  const toToday = (smooth: boolean) => {
    const el = scroller.current
    if (!el || !showToday) return
    const left = Math.max(0, props.today! * px - (el.clientWidth - LEFT_W) * 0.25)
    if (smooth && typeof el.scrollTo === 'function') el.scrollTo({ left, behavior: scrollBehavior() })
    else el.scrollLeft = left
  }
  const placed = useRef<string | null>(null)
  useLayoutEffect(() => {
    const key = `${scale}:${origin}`
    if (!showToday || placed.current === key) return
    placed.current = key
    toToday(false)
  })
  useEffect(() => {
    const go = () => toToday(true)
    window.addEventListener('setline-gantt-today', go)
    return () => window.removeEventListener('setline-gantt-today', go)
  })

  return (
    <>
      {/* Lignes choisies (0.4.0) : les décaler ensemble, en un seul envoi ; rien au téléphone */}
      {selected.size > 0 && !readOnly && (
        <div role="toolbar" aria-label={tr('Lignes choisies')} className="mb-2 flex flex-wrap items-center gap-1.5 rounded-ui border border-line bg-sunken px-3 py-1.5 text-[length:var(--sl-text-small)]">
          <span role="status" className="mr-1 font-medium">{selected.size === 1 ? tr('1 ligne choisie') : tr('{n} lignes choisies', { n: selected.size })}</span>
          {[-7, -1, 1, 7].map((d) => (
            <Button key={d} size="sm" onClick={() => shiftGroup(d)}>
              {Math.abs(d) === 7 ? (d > 0 ? tr('+1 sem.') : tr('−1 sem.')) : d > 0 ? tr('+1 j') : tr('−1 j')}
            </Button>
          ))}
          <Button size="sm" variant="ghost" className="ml-auto" onClick={() => setSelected(new Set())}>
            {tr('Désélectionner')}
          </Button>
        </div>
      )}
    <div
      ref={scroller} data-gantt-scroller
      onScroll={(e) => setViewport({ top: e.currentTarget.scrollTop, height: e.currentTarget.clientHeight, width: e.currentTarget.clientWidth })}
      className={`overflow-auto ${itemBox}`}
      style={{ maxHeight: props.maxHeight ?? '70vh' }}
    >
      <div className="relative" style={{ width: LEFT_W + width }}>
        {/* En-tête */}
        <div className="sticky top-0 z-20 flex border-b border-line bg-surface" style={{ height: HEADER_H }}>
          <div
            className="sticky left-0 z-10 flex shrink-0 items-end justify-between border-r border-line bg-surface px-4 pb-2 text-[length:var(--sl-text-min)] tracking-wide text-muted uppercase"
            style={{ width: LABEL_W }}
          >
            <span>{tr('Élément')}</span>
            {!narrow && <span>{tr('Avanc.')}</span>}
            {!compact && (
              // Bord de la colonne (#149) : tirer pour élargir les noms, double-clic pour revenir à l'ajustement
              <span
                role="separator"
                aria-orientation="vertical"
                aria-label={tr('Largeur de la colonne des noms')}
                aria-valuenow={LABEL_W}
                tabIndex={0}
                title={tr('Tirer pour élargir la colonne des noms ; double-clic pour l\'ajuster au nom le plus long')}
                onPointerDown={(e) => {
                  if (e.button !== 0) return
                  e.preventDefault()
                  e.currentTarget.setPointerCapture(e.pointerId)
                  resizing.current = { x0: e.clientX, w0: LABEL_W }
                }}
                onPointerMove={(e) => {
                  const r = resizing.current
                  if (r) setChosenWidth(clampLabelWidth(r.w0 + e.clientX - r.x0, viewport.width))
                }}
                onPointerUp={(e) => {
                  const r = resizing.current
                  resizing.current = null
                  if (r && e.clientX !== r.x0) chooseWidth(r.w0 + e.clientX - r.x0)
                }}
                onDoubleClick={() => chooseWidth(null)}
                onKeyDown={(e) => {
                  const step = e.key === 'ArrowRight' ? 20 : e.key === 'ArrowLeft' ? -20 : 0
                  if (!step) return
                  e.preventDefault()
                  chooseWidth(LABEL_W + step)
                }}
                className="absolute top-0 -right-1.5 bottom-0 z-10 w-3 cursor-col-resize touch-none after:absolute after:inset-y-2 after:left-1/2 after:w-0.5 after:-translate-x-1/2 after:rounded-full after:bg-transparent hover:after:bg-accent focus-visible:after:bg-accent"
              />
            )}
          </div>
          {sheet && colWidths && (
            <SheetHeader columns={columns} widths={colWidths} left={LABEL_W} onWidth={chooseColumn} />
          )}
          <div className="relative" style={{ width }}>
            {monthTicks.map((t) => {
              // Un mois qui commence sous la pastille « Aujourd'hui » s'écrit après elle (C11)
              const shift = monthLabelShift(t.x, showToday ? props.today! * px : null, badgeLow)
              return (
                <span key={t.x} className="absolute top-1.5 border-l border-line pl-1.5 text-[length:var(--sl-text-small)] font-medium whitespace-nowrap" style={{ left: t.x, paddingLeft: shift ? shift + 6 : undefined }}>
                  {t.label}
                </span>
              )
            })}
            {minorTicks.map((t) => (
              <span key={t.x} className="absolute bottom-1.5 text-center font-data text-[length:var(--sl-text-min)] text-muted" style={{ left: t.x, width: scale === 'day' ? px : undefined }}>
                {t.label}
              </span>
            ))}
            {showToday && (
              // Pastille dans la ligne des mois, à droite du trait : elle ne cache plus les dates des semaines (0.1.13) ;
              // en vue Mois, sans dates en dessous, elle descend dans la moitié basse (C11, 0.2.2)
              <span className={cn('absolute z-10 h-1/2 border-l-2 border-accent', badgeLow ? 'top-1/2' : 'top-0')} style={{ left: props.today! * px }}>
                <span className="absolute top-1 left-1 rounded-ui-sm bg-accent px-1.5 py-0.5 text-[length:var(--sl-text-min)] leading-tight font-semibold whitespace-nowrap text-accent-ink">{tr('Aujourd\'hui')}</span>
              </span>
            )}
          </div>
        </div>

        {/* Sprints : une bande au-dessus des lignes, le sprint en cours mis en avant */}
        {props.sprints && props.sprints.length > 0 && (
          <div className="sticky z-20 flex border-b border-line bg-surface" style={{ top: HEADER_H, height: 28 }}>
            <div className="sticky left-0 z-10 flex shrink-0 items-center border-r border-line bg-surface px-4 text-[length:var(--sl-text-min)] tracking-wide text-muted uppercase" style={{ width: LABEL_W }}>{tr('Sprints')}</div>
            {sheet && <div className="sticky z-10 shrink-0 border-r border-line bg-surface" style={{ left: LABEL_W, width: SHEET }} />}
            <div className="relative" style={{ width }}>
              {props.sprints.map((sp) => (
                <span
                  key={sp.id}
                  title={tr('{name} : du {fmt} au {fmt2}', { name: sp.code ? `${sp.code} ${sp.name}` : sp.name, fmt: fmt(sp.start), fmt2: fmt(sp.end - 1) })}
                  className={cn(
                    'absolute top-1/2 flex h-5 -translate-y-1/2 items-center overflow-hidden rounded-ui-xs px-1.5 text-[length:var(--sl-text-min)] whitespace-nowrap',
                    sp.kind === 'lull'
                      ? 'border border-dashed border-line-strong text-muted'
                      : sp.status === 'active'
                        ? 'bg-accent font-semibold text-accent-ink'
                        : sp.status === 'closed'
                          ? 'bg-sunken text-muted'
                          : 'border border-accent/50 text-accent',
                  )}
                  style={{ left: sp.start * px + 1, width: Math.max((sp.end - sp.start) * px - 2, 6) }}
                >
                  <CodeMark code={sp.code} />{sp.name}
                </span>
              ))}
            </div>
          </div>
        )}

        {/* Lignes (seules les visibles sont dessinées) */}
        <div className="relative" style={{ height: rows.length * rowHeight }}>
          <div style={{ height: first * rowHeight }} />
          {visible.map((task) => {
            const dragging = drag?.id === task.id && drag.mode !== 'link'
            const isCritical = critical.has(task.id)
            const broken = task.protected && task.due !== undefined && task.start > task.due
            const gap = referenceGap(task)
            return (
              <div key={task.id} className="group/row flex border-b border-line/70" style={{ height: rowHeight }}>
                <div
                  className={cn(
                    'sticky left-0 z-10 flex shrink-0 items-center gap-1.5 border-r border-line pr-2',
                    selected.has(task.id) ? 'bg-accent-soft' : 'bg-surface',
                    task.isPhase ? 'pl-2 font-semibold' : task.phaseId ? (compact ? 'pl-5' : 'pl-9') : 'pl-3',
                    compact && 'text-[length:var(--sl-text-small)]',
                  )}
                  style={{ width: LABEL_W }}
                  title={readOnly || task.isPhase ? undefined : tr('Ctrl, Cmd ou Maj et un clic : choisir plusieurs lignes à décaler ensemble')}
                  onClickCapture={(e) => {
                    // Ctrl, Cmd ou Maj + clic : choisir plusieurs lignes à décaler ensemble (0.4.0)
                    if (readOnly || viewport.width < 640 || task.isPhase || !(e.ctrlKey || e.metaKey || e.shiftKey)) return
                    e.preventDefault()
                    e.stopPropagation()
                    toggleSelected(task)
                  }}
                  onDragOver={(e) => {
                    if (!rowDrag || rowDrag === task.id || !props.onReorder) return
                    e.preventDefault()
                    setRowOver(task.id)
                  }}
                  onDragLeave={() => setRowOver((o) => (o === task.id ? null : o))}
                  onDrop={(e) => {
                    e.preventDefault()
                    const src = tasks.find((x) => x.id === rowDrag)
                    setRowDrag(null)
                    setRowOver(null)
                    if (!src || src.id === task.id || !props.onReorder) return
                    if (task.isPhase) props.onReorder(src, task.id, null)
                    else props.onReorder(src, task.phaseId ?? null, task.id)
                  }}
                >
                  {rowOver === task.id && <span aria-hidden="true" className={cn('pointer-events-none absolute inset-x-0', task.isPhase ? 'inset-y-0 bg-accent-soft/60' : 'top-0 h-0.5 bg-accent')} />}
                  {props.onReorder && !readOnly && !task.isPhase && (
                    <span
                      draggable
                      onDragStart={(e) => {
                        e.dataTransfer.effectAllowed = 'move'
                        e.dataTransfer.setData('text/plain', task.id)
                        setRowDrag(task.id)
                      }}
                      onDragEnd={() => {
                        setRowDrag(null)
                        setRowOver(null)
                      }}
                      title={tr('Glisser pour ranger, ou déposer sur un lot')}
                      aria-hidden="true"
                      className="-ml-2 cursor-grab text-muted opacity-0 group-hover/row:opacity-100"
                    >
                      ⠿
                    </span>
                  )}
                  {task.isPhase && (
                    <button
                      type="button"
                      aria-label={collapsed.has(task.id) ? tr('Déplier {name}', { name: task.name }) : tr('Replier {name}', { name: task.name })}
                      aria-expanded={!collapsed.has(task.id)}
                      onClick={() => props.onToggle(task.id)}
                      className="flex size-[var(--sl-target-min)] shrink-0 items-center justify-center rounded text-muted hover:bg-sunken"
                      disabled={directionView}
                    >
                      {collapsed.has(task.id) || directionView ? '▸' : '▾'}
                    </button>
                  )}
                  {task.milestone && <span aria-hidden="true" className="h-2 w-2 shrink-0 rotate-45" style={{ background: task.protected ? 'var(--sl-ink)' : 'var(--sl-accent)' }} />}<CodeMark fixed={!compact} code={task.code} className="text-[length:var(--sl-text-min)]" />
                  {compact ? (
                    task.isPhase ? (
                      <span className="min-w-0 flex-1 truncate" title={task.name}>{task.name}</span>
                    ) : (
                      <button type="button" title={task.name} onClick={() => openSheet(task)} className={cn('min-w-0 flex-1 truncate bg-transparent text-left', task.milestone ? 'text-muted' : 'text-ink')}>
                        {task.name}
                      </button>
                    )
                  ) : (
                  <div className="min-w-0 flex-1 truncate" title={task.name}>
                    <EditableText label={tr('Nom')} value={task.name} disabled={readOnly} autoEdit={task.id === props.editTaskId} onSave={(name) => rename(task, name)} className={cn('truncate [&>span]:min-w-0 [&>span]:truncate', task.milestone && 'text-muted')} />
                  </div>
                  )}
                  {!compact && props.threadCounts?.[task.id] && (
                    <button type="button" onClick={() => props.onOpenThread?.(task)} className="shrink-0" aria-label={tr('Échanges et documents de {name}{threadTotal}', { name: task.name, threadTotal: threadTotal(props.threadCounts[task.id]) })}>
                      <ThreadBadge counts={props.threadCounts[task.id]} />
                    </button>
                  )}
                  {/* Au doigt, la marque céderait sa place au nom : les hachures et le menu « … » la portent */}
                  {props.mine?.has(task.id) && <span className="shrink-0 rounded-full bg-accent px-1.5 text-[length:var(--sl-text-min)] font-semibold text-accent-ink" title={tr('Une de vos tâches')}>{tr('Moi')}</span>}
                  {!compact && task.vendor && <span className="shrink-0 rounded-full border border-line-strong px-1.5 text-[length:var(--sl-text-min)] text-muted pointer-coarse:hidden" title={tr('Confiée à un prestataire')}>{tr('Presta.')}</span>}
                  {!compact && task.exceptional && <span className="shrink-0 rounded-full border border-dashed border-line-strong px-1.5 text-[length:var(--sl-text-min)] text-muted pointer-coarse:hidden" title={tr('Intervention exceptionnelle (jour non travaillé)')}><span aria-hidden="true">{tr('Except.')}</span><span className="sr-only">{tr('Intervention exceptionnelle')}</span></span>}
                  {/* Au survol, les commandes se posent sur la fin du nom : la marque s'efface au lieu d'être recouverte (P28) */}
                  {broken && <span className="shrink-0 rounded-full bg-rough/12 px-1.5 text-[length:var(--sl-text-min)] font-medium text-rough group-hover/row:opacity-0 pointer-coarse:group-hover/row:opacity-100">{tr('Dépassée')}</span>}
                  {/* Au doigt (tablette, téléphone), le nom passe avant les commandes : elles sont
                      rangées derrière « … », et la suppression n'est jamais à un seul appui
                      (audit U08, étude gestion de projet G3) */}
                  {/* L'enveloppe porte le masquage : le bouton a déjà son propre « inline-flex », qui
                      l'emportait sur « hidden » et le montrait sous la croix de suppression (audit 0.1.9, B2) */}
                  {!compact && (
                    <span className="hidden shrink-0 pointer-coarse:inline-flex">
                    <ActionsButton
                      label={tr('Actions de {name}', { name: task.name })}
                      actions={[
                        { heading: task.vendor ? tr('{name} · confiée à un prestataire', { name: task.name }) : task.name },
                        ...(props.onOpenThread ? [{ label: tr('Échanges et documents'), onSelect: () => props.onOpenThread!(task) }] : []),
                        ...(task.isPhase && props.onAddTask && !readOnly ? [{ label: tr('Ajouter une tâche'), onSelect: () => props.onAddTask!(task) }] : []),
                        ...(props.onDelete && !readOnly ? (['separator', { label: tr('Supprimer'), danger: true, onSelect: () => props.onDelete!(task) }] as Action[]) : []),
                      ]}
                    />
                    </span>
                  )}
                  {/* Commandes au survol, posées par-dessus la fin du nom (#149) : invisibles, elles
                      réservaient ~130 px et tronquaient même les noms courts */}
                  <span className={cn('pointer-events-none absolute top-1/2 flex -translate-y-1/2 items-center gap-0.5 rounded bg-surface opacity-0 transition-opacity group-hover/row:pointer-events-auto group-hover/row:opacity-100 focus-within:pointer-events-auto focus-within:opacity-100 pointer-coarse:hidden', narrow ? 'right-2' : 'right-16', compact && 'hidden')}>
                    {props.onOpenThread && (
                      <button type="button" aria-label={tr('Échanges et documents de {name}', { name: task.name })} title={tr('Échanges et documents')} onClick={() => props.onOpenThread!(task)} className="flex size-[var(--sl-target-min)] items-center justify-center rounded text-muted hover:bg-sunken hover:text-ink">
                        <svg aria-hidden="true" viewBox="0 0 16 16" width="14" height="14" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinejoin="round"><path d="M2.5 3.5h11v7h-6l-3 2.5v-2.5h-2z" /></svg>
                      </button>
                    )}
                    {task.isPhase && props.onAddTask && !readOnly && (
                      <button type="button" aria-label={tr('Ajouter une tâche à {name}', { name: task.name })} title={tr('Ajouter une tâche')} onClick={() => props.onAddTask!(task)} className="flex size-[var(--sl-target-min)] items-center justify-center rounded text-muted hover:bg-sunken hover:text-ink">
                        +
                      </button>
                    )}
                    {props.onDelete && !readOnly && (
                      <button type="button" aria-label={tr('Supprimer {name}', { name: task.name })} title={tr('Supprimer')} onClick={() => props.onDelete!(task)} className="flex size-[var(--sl-target-min)] items-center justify-center rounded text-muted hover:bg-sunken hover:text-rough">
                        ×
                      </button>
                    )}
                  </span>
                  <span className={cn('w-14 shrink-0 whitespace-nowrap text-right font-data text-[length:var(--sl-text-small)] text-muted', narrow && 'hidden')}>
                    {!task.isPhase && !task.milestone ? (
                      <EditableNumber label={tr('Avancement de {name}', { name: task.name })} value={task.progress ?? 0} min={0} max={100} display={percent(task.progress ?? 0)} disabled={!progressEditable(task)} onSave={(v) => setProgress(task, v)} />
                    ) : task.isPhase ? (
                      percent(task.progress ?? 0)
                    ) : null}
                  </span>
                </div>

                {sheet && colWidths && (
                  <SheetCells
                    task={task}
                    sheet={sheet}
                    columns={columns}
                    readOnly={readOnly}
                    progressEditable={progressEditable(task)}
                    selected={selected.has(task.id)}
                    origin={origin}
                    fmt={fmt}
                    widths={colWidths}
                    number={numberOf.get(task.id) ?? 0}
                    preds={predecessorText(task.deps, numberOf, task.links)}
                    onError={props.onError}
                    onStart={(d) => commitTask(moveTask(tasks, task.id, d), task, 'start')}
                    onDuration={(n) => commitTask(resizeTask(tasks, task.id, n), task, 'duration')}
                    parsePreds={(raw) => {
                      const r = parsePredecessors(raw, task.id, tasks)
                      return r.ok ? { ok: true, value: { ids: r.ids, links: r.links } } : r
                    }}
                    onPreds={(value) => linkTo(task, value)}
                    onProgress={(v) => setProgress(task, v)}
                    onActual={(field, day) => setActual(task, field, day)}
                    left={LABEL_W}
                  />
                )}
                <div className="relative" style={{ width, backgroundImage: grid }}>
                  {/* Référence figée au lancement (N17) : barre fantôme sous la barre réelle */}
                  {task.refStart !== undefined && task.refEnd !== undefined && !task.isPhase && (
                    task.milestone ? (
                      gap !== 0 && (
                        <span aria-hidden="true" data-reference className="pointer-events-none absolute top-1/2 h-3 w-3 -translate-x-1/2 -translate-y-1/2 rotate-45 rounded-ui-xs border-2 border-dashed border-line-strong" style={{ left: task.refStart * px }} />
                      )
                    ) : (
                      <span aria-hidden="true" data-reference className="pointer-events-none absolute h-1 rounded-full bg-line-strong" style={{ left: task.refStart * px, width: Math.max((task.refEnd - task.refStart) * px, 4), top: `calc(50% + ${barH / 2 + 2}px)` }} />
                    )
                  )}
                  {!compact && !dragging && gap !== undefined && gap !== 0 && (
                    <span
                      className={cn('pointer-events-none absolute top-1/2 -translate-y-1/2 font-data text-[length:var(--sl-text-min)] font-semibold whitespace-nowrap', gap > 0 ? 'text-rough' : 'text-calm')}
                      style={{ left: Math.max(end(task), task.refEnd ?? 0) * px + (task.milestone ? 12 : 22) }}
                      title={tr('Écart à la référence : {gap} j', { gap: gap > 0 ? `+${gap}` : gap })}
                    >
                      {tr('{n} j', { n: gap > 0 ? `+${gap}` : gap })}
                    </span>
                  )}
                  {task.milestone ? (
                    <button
                      type="button"
                      data-task-id={task.id}
                      aria-label={tr('Jalon {name}, {fmt}{v}', { name: coded(task), fmt: fmt(task.start), v: task.protected ? tr(', date protégée au {fmt}', { fmt: fmt(task.due ?? task.start) }) : '' })}
                      onPointerDown={(e) => begin(e, task, 'move')}
                      onPointerMove={track}
                      onPointerUp={finish}
                      onKeyDown={(e) => onKey(e, task)}
                      onClick={() => openSheet(task)}
                      onDoubleClick={() => props.onOpenThread?.(task)}
                      className={cn('sl-gantt-task absolute top-1/2 flex size-[var(--sl-target-min)] -translate-x-1/2 -translate-y-1/2 items-center justify-center rounded-ui-xs', grab)}
                      style={{ left: task.start * px }}
                    >
                      <MilestoneMark tone={broken ? 'var(--sl-rough)' : task.protected ? 'var(--sl-ink)' : 'var(--sl-accent)'} critical={isCritical} />
                    </button>
                  ) : task.isPhase ? (
                    <button
                      type="button"
                      data-task-id={task.id}
                      aria-label={tr('Phase {name}, du {fmt} au {fmt2}', { name: coded(task), fmt: fmt(task.start), fmt2: fmt(end(task) - 1) })}
                      onPointerDown={(e) => begin(e, task, 'phase')}
                      onPointerMove={track}
                      onPointerUp={finish}
                      onKeyDown={(e) => onKey(e, task)}
                      className={cn('sl-gantt-task absolute top-1/2 flex h-[var(--sl-target-min)] -translate-y-1/2 items-center rounded-full', grab)}
                      style={{ left: task.start * px, width: Math.max(task.duration * px, 4) }}
                    >
                      <PhaseMark />
                    </button>
                  ) : (
                    <div className="group absolute top-1/2 -translate-y-1/2" style={{ left: task.start * px, width: Math.max(task.duration * px, 6), height: barH }}>
                      <button
                        type="button"
                        data-task-id={task.id}
                        aria-label={((a) => (readOnly ? tr('{name}, du {fmt} au {fmt2}, {duration} jours.', a) : tr('{name}, du {fmt} au {fmt2}, {duration} jours. Entrée pour ouvrir, flèches pour déplacer, Maj et flèches pour la durée, Espace pour choisir.', a)))({ name: coded(task), fmt: fmt(task.start), fmt2: fmt(end(task) - 1), duration: task.duration }) + (isCritical ? ` ${tr('Sur le chemin critique.')}` : '') + (task.exceptional ? ` ${tr('Intervention exceptionnelle.')}` : '')}
                        aria-pressed={selected.size ? selected.has(task.id) : undefined} data-critical={isCritical || undefined}
                        onPointerDown={(e) => begin(e, task, 'move')}
                        onPointerMove={track}
                        onPointerUp={finish}
                        onKeyDown={(e) => onKey(e, task)}
                        onClick={() => openSheet(task)}
                        onDoubleClick={() => props.onOpenThread?.(task)}
                        title={props.onOpenThread && !compact ? tr('Double-clic : ouvrir la fiche') : undefined}
                        className={cn('sl-gantt-task absolute inset-0 overflow-hidden rounded-full', grab, selected.has(task.id) ? 'ring-2 ring-ink' : (dragging || props.mine?.has(task.id)) && 'ring-2 ring-accent')}
                        style={{
                          background: task.exceptional ? EXCEPTIONAL_STRIPES : task.vendor ? VENDOR_STRIPES : 'var(--sl-accent-soft)',
                          outline: isCritical ? '2px solid var(--sl-rough)' : undefined,
                          outlineOffset: 1,
                        }}
                      >
                        <span className="block h-full bg-accent" style={{ width: `${task.progress ?? 0}%` }} />
                      </button>
                      {!readOnly && (
                      <span aria-hidden="true" onPointerDown={(e) => begin(e, task, 'resize')} onPointerMove={track} onPointerUp={finish} className="absolute top-0 right-0 h-full w-2.5 cursor-ew-resize touch-none rounded-r-full pointer-coarse:-right-2 pointer-coarse:w-5" />
                      )}
                      {!readOnly && (
                      <span
                        aria-hidden="true"
                        title={tr('Tirer vers une autre tâche pour créer une dépendance')}
                        onPointerDown={(e) => begin(e, task, 'link')}
                        onPointerMove={track}
                        onPointerUp={finish}
                        className="absolute top-1/2 -right-4 h-3 w-3 -translate-y-1/2 cursor-crosshair touch-none rounded-full border-2 border-accent bg-surface opacity-0 transition-opacity group-hover:opacity-100 [@media(hover:none)]:opacity-100 pointer-coarse:-right-6 pointer-coarse:h-4 pointer-coarse:w-4 pointer-coarse:opacity-70"
                      />
                      )}
                    </div>
                  )}
                  {/* Téléphone : le nom suit la barre, la colonne de gauche étant étroite */}
                  {compact && !task.isPhase && (
                    <span aria-hidden="true" className="pointer-events-none absolute top-1/2 -translate-y-1/2 text-[length:var(--sl-text-min)] whitespace-nowrap text-muted" style={{ left: (task.milestone ? task.start : end(task)) * px + (task.milestone ? 12 : 6) }}>
                      {coded(task)}
                    </span>
                  )}
                  {dragging && (
                    <span className="pointer-events-none absolute top-1/2 z-10 -translate-y-1/2 rounded-ui-sm bg-ink px-2 py-0.5 font-data text-[length:var(--sl-text-min)] whitespace-nowrap text-bg" style={{ left: end(task) * px + 22 }}>
                      {task.milestone ? fmt(task.start) : `${fmt(task.start)} → ${fmt(end(task) - 1)} · ${task.duration} j`}
                    </span>
                  )}
                </div>
              </div>
            )
          })}

          {/* Liens et repères (dessinés pour les lignes visibles) */}
          <div ref={overlay} className="pointer-events-none absolute top-0" style={{ left: LEFT_W, width, height: rows.length * rowHeight }}>
            <svg width={width} height={rows.length * rowHeight} className="absolute inset-0" aria-hidden="true">
              <defs>
                <marker id="gantt-arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
                  <path d="M0 0L10 5L0 10z" fill="var(--sl-line-strong)" />
                </marker>
                <marker id="gantt-arrow-critical" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
                  <path d="M0 0L10 5L0 10z" fill="var(--sl-rough)" />
                </marker>
              </defs>
              {/* Le passé, grisé : on voit d'un coup d'œil ce qui reste à faire */}
              {showToday && <rect x={0} y={0} width={props.today! * px} height={rows.length * rowHeight} fill="var(--sl-ink)" fillOpacity="0.04" />}
              {showToday && (
                <line x1={props.today! * px} x2={props.today! * px} y1={0} y2={rows.length * rowHeight} stroke="var(--sl-accent)" strokeWidth="1.5" strokeDasharray="4 4" />
              )}
              {!directionView &&
                rows.flatMap((task) =>
                  task.deps
                    .filter((d) => rowIndex.has(d) && (shown.has(d) || shown.has(task.id)))
                    .map((d) => {
                      const pred = byId.get(d)!
                      // Type du lien (0.4.0) : l'arc part du début ou de la fin du prédécesseur et
                      // arrive au début ou à la fin de la suivante (DD, FF, DF comme dans MS Project)
                      const { type } = linkOf(task, d)
                      const x1 = (type[0] === 'S' ? pred.start : end(pred)) * px
                      const x2 = type[1] === 'S' ? task.start * px - (task.milestone ? 8 : 0) : (task.milestone ? task.start * px + 8 : end(task) * px)
                      const out = type[0] === 'S' ? x1 - 8 : x1 + 8
                      const hot = critical.has(d) && critical.has(task.id)
                      return (
                        <path
                          key={`${d}-${task.id}`}
                          d={`M${x1} ${y(d)} H${out} V${y(task.id)} H${x2}`}
                          fill="none"
                          stroke={hot ? 'var(--sl-rough)' : 'var(--sl-line-strong)'}
                          strokeWidth="1.25"
                          markerEnd={`url(#${hot ? 'gantt-arrow-critical' : 'gantt-arrow'})`}
                        />
                      )
                    }),
                )}
              {linkFrom && drag?.pointer && (
                <line x1={end(linkFrom) * px + 16} y1={y(linkFrom.id)} x2={drag.pointer.x} y2={drag.pointer.y} stroke="var(--sl-accent)" strokeWidth="2" strokeDasharray="5 4" />
              )}
            </svg>
          </div>
        </div>
      </div>
    </div>
    </>
  )
}
