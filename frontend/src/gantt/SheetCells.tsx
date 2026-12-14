import { useEffect, useRef, useState, type ReactNode } from 'react'

import { pct as percent } from '../lib/format'
import { cn } from '../lib/cn'
import { tr } from '../lib/i18n'
import { referenceGap, type Link, type Task } from './schedule'
import { parseActual, parseDuration, parseEnd, parseProgress, parseStart } from './sheetInput'
import { OWNER_SHORT_BELOW, shortName, type SheetColumn, type SheetKey } from './sheetColumns'

/**
 * Le Gantt « tableur » (E1, N17 ; colonnes au choix en 0.4.0) : en-tête aux bords réglables et
 * cellules d'une ligne. Sorti de `GanttChart.tsx` pour qu'il garde sa taille.
 */

const DAY_MS = 86_400_000
const isoOf = (origin: number, day: number) => new Date(origin + day * DAY_MS).toISOString().slice(0, 10)
const shown = (iso: string) => iso.split('-').reverse().join('/')

export type Result<T> = { ok: true; value: T } | { ok: false; error: string }

/** Ce que le planning donne au tableur : les personnes à désigner et le responsable affiché. */
export interface SheetSource {
  /** Personnes que l'on peut désigner pour cette tâche : les mêmes que sa fiche (A2) */
  peopleFor: (task: Task) => { id: string; name: string }[]
  /** Personne affectée, ou nom du responsable importé */
  ownerOf: (task: Task) => { id: string | null; name: string | null }
  onAssign?: (task: Task, userId: string | null) => void
}

/**
 * Cellule saisie au clavier comme dans un tableur (A1) : rien ne part pendant la frappe. La valeur
 * est enregistrée à l'Entrée ou à la sortie du champ, si elle est complète et plausible ; sinon un
 * message dit pourquoi et la cellule reprend sa valeur. Échap annule la saisie.
 */
function SheetInput<T>({
  type,
  label,
  value,
  className,
  numeric = true,
  title,
  parse,
  onSave,
  onError,
}: {
  type: 'date' | 'text'
  label: string
  value: string
  className: string
  numeric?: boolean
  title?: string
  parse: (raw: string) => Result<T>
  onSave: (v: T) => void
  onError: (message: string) => void
}) {
  const [draft, setDraft] = useState(value)
  useEffect(() => setDraft(value), [value])
  const commit = () => {
    if (draft === value) return
    const r = parse(draft)
    setDraft(value)
    if (r.ok) onSave(r.value)
    else onError(r.error)
  }
  return (
    <input
      type={type}
      inputMode={type === 'text' && numeric ? 'numeric' : undefined}
      aria-label={label}
      title={title}
      className={className}
      value={draft}
      onChange={(e) => setDraft(e.target.value)}
      onBlur={commit}
      onKeyDown={(e) => {
        if (e.key === 'Enter') {
          e.preventDefault()
          commit()
        } else if (e.key === 'Escape') {
          setDraft(value)
        }
      }}
    />
  )
}

/** En-tête du tableur : un bord par colonne, à tirer, ou aux flèches ; double-clic pour l'ajustement. */
export function SheetHeader({
  columns,
  widths,
  left,
  onWidth,
}: {
  columns: readonly SheetColumn[]
  widths: Record<SheetKey, number>
  left: number
  /** Largeur tirée (`null` : revenir à l'ajustement) ; `keep` : la garder dans le navigateur */
  onWidth: (key: SheetKey, width: number | null, keep?: boolean) => void
}) {
  const resizing = useRef<{ key: SheetKey; x0: number; w0: number } | null>(null)
  const total = columns.reduce((s, c) => s + widths[c.key], 0)
  return (
    <div className="sticky z-10 flex shrink-0 items-end border-r border-line bg-surface pb-2 text-[length:var(--sl-text-min)] tracking-wide text-muted uppercase" style={{ left, width: total }}>
      {columns.map((c) => (
        <span key={c.key} className="relative shrink-0" style={{ width: widths[c.key] }} title={c.title}>
          <span className="block truncate px-2">{c.label}</span>
          {/* Bord de colonne (N17) : tirer pour la régler ; double-clic pour revenir à l'ajustement */}
          <span
            role="separator"
            aria-orientation="vertical"
            aria-label={tr('Largeur de la colonne {name}', { name: c.title })}
            aria-valuenow={widths[c.key]}
            aria-valuemin={c.min}
            aria-valuemax={c.max}
            tabIndex={0}
            title={tr('Tirer pour régler la largeur ; double-clic pour revenir à l’ajustement')}
            onPointerDown={(e) => {
              if (e.button !== 0) return
              e.preventDefault()
              e.currentTarget.setPointerCapture(e.pointerId)
              resizing.current = { key: c.key, x0: e.clientX, w0: widths[c.key] }
            }}
            onPointerMove={(e) => {
              const r = resizing.current
              if (r) onWidth(r.key, r.w0 + e.clientX - r.x0, false)
            }}
            onPointerUp={(e) => {
              const r = resizing.current
              resizing.current = null
              if (r) onWidth(r.key, e.clientX !== r.x0 ? r.w0 + e.clientX - r.x0 : r.w0)
            }}
            onDoubleClick={() => onWidth(c.key, null)}
            onKeyDown={(e) => {
              const step = e.key === 'ArrowRight' ? 8 : e.key === 'ArrowLeft' ? -8 : 0
              if (!step) return
              e.preventDefault()
              onWidth(c.key, widths[c.key] + step)
            }}
            className="absolute top-0 -right-1.5 bottom-0 z-10 w-3 cursor-col-resize touch-none normal-case after:absolute after:inset-y-2 after:left-1/2 after:w-0.5 after:-translate-x-1/2 after:rounded-full after:bg-transparent hover:after:bg-accent focus-visible:after:bg-accent"
          />
        </span>
      ))}
    </div>
  )
}

/**
 * Une ligne du tableur (E1, N17) : numéro, début, fin, durée, prédécesseurs, responsable, puis
 * les colonnes choisies (0.4.0) ; une phase se lit, ne se saisit pas. Les dates réelles et
 * l'avancement suivent la règle de l'avancement (contributeur, prestataire).
 */
export function SheetCells({
  task,
  sheet,
  columns,
  readOnly,
  progressEditable,
  origin,
  left,
  widths,
  number,
  preds,
  fmt,
  onError,
  onStart,
  onDuration,
  parsePreds,
  onPreds,
  onProgress,
  onActual,
  selected = false,
}: {
  task: Task
  sheet: SheetSource
  columns: readonly SheetColumn[]
  readOnly: boolean
  progressEditable: boolean
  origin: number
  left: number
  widths: Record<SheetKey, number>
  number: number
  preds: string
  fmt: (day: number) => string
  onError: (message: string) => void
  onStart: (day: number) => void
  onDuration: (days: number) => void
  parsePreds: (raw: string) => Result<{ ids: string[]; links: Record<string, Link> }>
  onPreds: (value: { ids: string[]; links: Record<string, Link> }) => void
  onProgress: (progress: number) => void
  onActual: (field: 'actualStart' | 'actualEnd', day: number | undefined) => void
  /** Ligne choisie (sélection multiple) : même teinte que son nom */
  selected?: boolean
}) {
  const editable = !readOnly && !task.isPhase
  const work = !task.isPhase && !task.milestone
  const cell = 'flex shrink-0 items-center font-data text-[length:var(--sl-text-small)]'
  const input = 'h-7 w-full min-w-0 rounded-ui-sm border border-transparent bg-transparent px-1 text-ink hover:border-line focus:border-accent'
  const owner = !work ? null : sheet.ownerOf(task)
  const people = owner === null ? [] : sheet.peopleFor(task)
  const last = task.milestone ? task.start : task.start + task.duration - 1
  const total = columns.reduce((s, c) => s + widths[c.key], 0)
  const short = widths.owner < OWNER_SHORT_BELOW
  const muted = (text: ReactNode) => <span className="truncate px-1 text-muted">{text}</span>
  const date = (day: number | undefined) => (day === undefined ? '' : shown(isoOf(origin, day)))
  const gap = referenceGap(task)

  const actual = (field: 'actualStart' | 'actualEnd', label: string) => {
    if (task.isPhase) return null
    const day = task[field]
    if (!progressEditable) return muted(date(day))
    return (
      <SheetInput
        type="date"
        label={tr('{label} de {name}', { label, name: task.name })}
        className={input}
        value={day === undefined ? '' : isoOf(origin, day)}
        parse={(raw) => parseActual(raw, origin)}
        onSave={(d) => onActual(field, d)}
        onError={onError}
      />
    )
  }

  const content: Record<SheetKey, () => ReactNode> = {
    num: () => number,
    start: () =>
      editable ? (
        <SheetInput type="date" label={tr('Début de {name}', { name: task.name })} className={input} value={isoOf(origin, task.start)} parse={(raw) => parseStart(raw, origin, fmt)} onSave={onStart} onError={onError} />
      ) : (
        muted(date(task.start))
      ),
    end: () =>
      task.milestone ? null : editable ? (
        <SheetInput type="date" label={tr('Fin de {name}', { name: task.name })} className={input} value={isoOf(origin, last)} parse={(raw) => parseEnd(raw, origin, task.start, fmt)} onSave={onDuration} onError={onError} />
      ) : (
        muted(date(last))
      ),
    duration: () =>
      task.milestone ? (
        '—'
      ) : editable ? (
        <SheetInput type="text" label={tr('Durée de {name}, en jours', { name: task.name })} className={cn(input, 'text-right')} value={String(task.duration)} parse={parseDuration} onSave={onDuration} onError={onError} />
      ) : (
        <span className="text-muted">{tr('{n} j', { n: task.duration })}</span>
      ),
    preds: () =>
      task.isPhase ? null : editable ? (
        <SheetInput
          type="text"
          numeric={false}
          label={tr('Prédécesseurs de {name}, numéros de ligne', { name: task.name })}
          title={tr('Numéros des lignes qui doivent finir avant, séparés par des virgules ; 3DD+2j : début à début, deux jours après')}
          className={input}
          value={preds}
          parse={parsePreds}
          onSave={onPreds}
          onError={onError}
        />
      ) : (
        muted(preds)
      ),
    owner: () =>
      owner === null ? null : editable && sheet.onAssign && people.length ? (
        <select aria-label={tr('Responsable de {name}', { name: task.name })} className={cn(input, 'font-sans')} value={owner.id ?? ''} onChange={(e) => sheet.onAssign!(task, e.target.value || null)}>
          <option value="">{owner.id || !owner.name ? (short ? '—' : tr('Personne')) : short ? shortName(owner.name) : owner.name}</option>
          {people.map((p) => (
            <option key={p.id} value={p.id} title={p.name}>
              {short ? shortName(p.name) : p.name}
            </option>
          ))}
        </select>
      ) : (
        <span className="truncate px-1 font-sans text-muted" title={owner.name ?? undefined}>
          {owner.name ? (short ? shortName(owner.name) : owner.name) : '—'}
        </span>
      ),
    progress: () =>
      task.milestone ? null : work && progressEditable ? (
        <SheetInput type="text" label={tr('Avancement de {name}', { name: task.name })} className={cn(input, 'text-right')} value={percent(task.progress ?? 0)} parse={parseProgress} onSave={onProgress} onError={onError} />
      ) : (
        muted(percent(task.progress ?? 0))
      ),
    remaining: () => (work ? muted(tr('{n} j', { n: Math.round((task.duration * (100 - (task.progress ?? 0))) / 100) })) : null),
    effort: () => (work && task.effort ? muted(tr('{n} j', { n: task.effort })) : null),
    team: () => (task.team ? <span className="truncate px-1 font-sans text-muted" title={task.team}>{task.team}</span> : null),
    gap: () =>
      gap === undefined || task.isPhase ? null : (
        <span className={cn('px-1 font-semibold', gap > 0 ? 'text-rough' : 'text-muted')}>{tr('{n} j', { n: gap > 0 ? `+${gap}` : gap })}</span>
      ),
    refStart: () => (task.refStart === undefined ? null : muted(date(task.refStart))),
    refEnd: () => (task.refEnd === undefined ? null : muted(date(task.milestone ? task.refEnd : task.refEnd - 1))),
    actualStart: () => actual('actualStart', tr('Début réel')),
    actualEnd: () => (task.milestone ? null : actual('actualEnd', tr('Fin réelle'))),
  }
  const right: readonly SheetKey[] = ['num', 'duration', 'progress', 'remaining', 'effort', 'gap']
  // Dates : marge réduite, pour que « 06/01/2026 » et son calendrier tiennent dans 112 px (vérification 0.4.0)
  const dates: readonly SheetKey[] = ['start', 'end', 'actualStart', 'actualEnd']

  return (
    <div className={cn('sticky z-10 flex shrink-0 items-center border-r border-line', selected ? 'bg-accent-soft' : 'bg-surface')} style={{ left, width: total }}>
      {columns.map((c) => (
        <span key={c.key} className={cn(cell, dates.includes(c.key) ? 'px-0.5' : 'px-1.5', right.includes(c.key) && 'justify-end', c.key === 'num' && 'text-muted')} style={{ width: widths[c.key] }}>
          {content[c.key]()}
        </span>
      ))}
    </div>
  )
}

/** Une sélection vit-elle encore après cette touche ? Échap la vide, sauf dans une fenêtre ou un menu (vérification 0.4.0). */
export function escapeClears(key: string, target: { closest?: (s: string) => unknown } | null): boolean {
  return key === 'Escape' && !target?.closest?.('[role="dialog"],[role="menu"]')
}

/** Échap vide la sélection où que soit le focus (nom, barre, barre d'actions). */
export function useEscapeClears(active: boolean, clear: () => void) {
  useEffect(() => {
    if (!active) return
    const on = (e: globalThis.KeyboardEvent) => escapeClears(e.key, e.target as Element | null) && clear()
    window.addEventListener('keydown', on)
    return () => window.removeEventListener('keydown', on)
  }, [active, clear])
}
