import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useState, type ClipboardEvent, type KeyboardEvent } from 'react'

import { api, type TaskLine, type TaskLinePatch } from '../api'
import { cn } from '../lib/cn'
import { parseLines, type Line } from '../lib/lines'
import { useMe } from '../lib/session'
import { Button } from './ui/Button'
import { CodeMark } from './ui/CodeMark'
import { Initials } from './ui/Initials'
import { askConfirm } from './ui/confirm'
import { toast } from './ui/toast'
import { tr } from '../lib/i18n'

type Holder = { story_id: string } | { task_id: string }

/**
 * Tâches et sous-tâches, la même liste partout (lot BC) : sous une story (Scrum), une carte
 * (Kanban) ou une tâche du cycle en V. Une ligne vide en bas : Entrée crée, Tab décale en
 * sous-tâche ; sur une ligne, Tab / Maj+Tab la décale ou la remonte ; coller plusieurs lignes
 * propose de toutes les créer.
 */
export function TaskLines({
  projectId,
  holder,
  canUpdate,
  canDelete,
  label = tr('Tâches'),
  estimates = false,
  onChange,
}: {
  projectId: string
  holder: Holder
  canUpdate: boolean
  canDelete: boolean
  label?: string
  /** Heures estimées sur chaque ligne (Sprint Planning, lot CJ) */
  estimates?: boolean
  onChange?: () => void
}) {
  const qc = useQueryClient()
  const me = useMe().data
  const key = ['task-lines', projectId, holder]
  const q = useQuery({ queryKey: key, queryFn: () => api.items.list(projectId, holder) })
  const [title, setTitle] = useState('')
  const [depth, setDepth] = useState<0 | 1>(0)
  const [pasted, setPasted] = useState<Line[] | null>(null)
  const [busy, setBusy] = useState(false)
  const items = q.data ?? []
  const tops = items.filter((w) => !w.parent_id)
  const children = (id: string) => items.filter((w) => w.parent_id === id)
  const done = items.filter((w) => w.status === 'done').length

  const after = (next: TaskLine[]) => {
    qc.setQueryData(key, next)
    qc.invalidateQueries({ queryKey: ['me', 'work'] })
    onChange?.()
  }
  const run = async (f: () => Promise<TaskLine[]>) => {
    setBusy(true)
    try {
      after(await f())
      return true
    } catch (e) {
      toast.error((e as Error).message)
      return false
    } finally {
      setBusy(false)
    }
  }
  const create = (lines: Line[]) => {
    const last = tops[tops.length - 1]
    // Une sous-tâche tapée seule va sous la dernière tâche de la liste
    if (lines.length === 1 && lines[0].depth === 1 && last) return run(() => api.items.create(projectId, { parent_id: last.id, lines: [{ title: lines[0].title }] }))
    const fixed = lines.map((l, i) => (i === 0 ? { ...l, depth: 0 as const } : l))
    return run(() => api.items.create(projectId, { ...holder, lines: fixed }))
  }
  const patch = (w: TaskLine, body: TaskLinePatch) => run(() => api.items.patch(w.id, body))

  const onRowKey = (e: KeyboardEvent, w: TaskLine) => {
    if (e.key !== 'Tab' || !canUpdate) return
    if (e.shiftKey && w.parent_id) {
      e.preventDefault()
      patch(w, { outdent: true })
    } else if (!e.shiftKey && !w.parent_id && !children(w.id).length) {
      const i = tops.findIndex((t) => t.id === w.id)
      if (i > 0) {
        e.preventDefault()
        patch(w, { parent_id: tops[i - 1].id })
      }
    }
  }
  const onInputKey = (e: KeyboardEvent) => {
    if (e.key === 'Tab' && tops.length > 0) {
      e.preventDefault()
      setDepth(e.shiftKey ? 0 : 1)
    } else if (e.key === 'Escape') {
      setTitle('')
      setDepth(0)
    }
  }
  const onPaste = (e: ClipboardEvent) => {
    const lines = parseLines(e.clipboardData.getData('text'))
    if (lines.length > 1) {
      e.preventDefault()
      setPasted(lines)
    }
  }

  const row = (w: TaskLine) => (
    <li key={w.id} className={cn('group flex min-h-8 items-center gap-2 border-b border-line', w.parent_id && 'pl-6')}>
      <input
        type="checkbox"
        aria-label={tr('{title} : fait', { title: w.title })}
        checked={w.status === 'done'}
        disabled={!canUpdate || busy}
        onChange={(e) => patch(w, { status: e.target.checked ? 'done' : 'todo' })}
        className="accent-[var(--sl-accent)]"
      />
      <span tabIndex={canUpdate ? 0 : -1} onKeyDown={(e) => onRowKey(e, w)} className={cn('min-w-0 flex-1 truncate rounded-ui-xs outline-offset-2', w.status === 'done' && 'text-muted line-through')}>
        <CodeMark code={w.code} />{w.title}
      </span>
      {estimates && (
        <input
          type="number"
          min={0}
          step={0.5}
          aria-label={tr('Heures estimées pour {title}', { title: w.title })}
          title={tr('Heures estimées')}
          disabled={!canUpdate || busy}
          defaultValue={w.estimate_hours ?? ''}
          placeholder="h"
          onBlur={(e) => {
            const v = e.target.value === '' ? null : Number(e.target.value)
            if (v !== w.estimate_hours) patch(w, { estimate_hours: v })
          }}
          onKeyDown={(e) => e.key === 'Enter' && (e.target as HTMLInputElement).blur()}
          className="h-7 w-14 rounded-ui-sm border border-line bg-surface px-1.5 text-right font-data text-[length:var(--sl-text-small)]"
        />
      )}
      {w.assignee_name ? (
        <button
          type="button"
          disabled={!canUpdate || busy}
          title={tr('Retirer la personne affectée')}
          onClick={() => patch(w, { unassign: true })}
          className="inline-flex items-center gap-1 rounded-full bg-sunken py-0.5 pl-0.5 pr-2 max-lg:pr-0.5 text-[length:var(--sl-text-min)] text-muted hover:text-ink"
        >
          <Initials name={w.assignee_name} size={18} />
          <span className="max-lg:sr-only">{w.assignee_name}</span>
        </button>
      ) : (
        canUpdate &&
        me && (
          <button type="button" disabled={busy} onClick={() => patch(w, { assignee_id: me.user.id })} className="invisible px-1 text-[length:var(--sl-text-min)] text-muted group-hover:visible [@media(hover:none)]:visible group-focus-within:visible hover:text-accent">{tr('Je prends')}</button>
        )
      )}
      {canDelete && (
        <button type="button" aria-label={tr('Supprimer {title}', { title: w.title })} disabled={busy} onClick={async () => {
            const n = children(w.id).length
            if (n && !(await askConfirm(tr('Supprimer « {title} » ?', { title: w.title }), tr('La tâche et ses {n} sous-tâche{v} seront supprimées.', { n, v: n > 1 ? 's' : '' }), undefined, { trash: true }))) return
            run(() => api.items.remove(w.id))
          }} className="invisible px-1 text-muted group-hover:visible [@media(hover:none)]:visible group-focus-within:visible hover:text-rough">
          ×
        </button>
      )}
    </li>
  )

  if (q.isError) return null // un prestataire n'a pas de sous-tâches

  return (
    <section aria-label={label} className="flex flex-col gap-1">
      <div className="flex items-baseline justify-between">
        <span className="font-semibold">{label}</span>
        {items.length > 0 && (
          <span className="font-data text-[length:var(--sl-text-small)] text-muted">
            {done}/{items.length}
          </span>
        )}
      </div>
      <ul className="m-0 flex list-none flex-col p-0">
        {tops.map((t) => [row(t), ...children(t.id).map(row)])}
      </ul>
      {canUpdate &&
        (pasted ? (
          <div className="flex flex-col gap-2 rounded-ui-sm border border-line bg-sunken p-2.5">
            <span>{tr('Créer')}{' '}<strong>{tr('{length} tâches', { length: pasted.length })}</strong>{' '}{tr('à partir du texte collé ?')}</span>
            <ul className="m-0 max-h-40 overflow-auto pl-4 text-[length:var(--sl-text-small)]">
              {pasted.map((l, i) => (
                <li key={i} className={cn(l.depth && 'ml-4 list-[circle]')}>
                  {l.title}
                </li>
              ))}
            </ul>
            <div className="flex justify-end gap-2">
              <Button size="sm" variant="ghost" onClick={() => setPasted(null)}>{tr('Annuler')}</Button>
              <Button size="sm" disabled={busy} onClick={async () => (await create(pasted)) && setPasted(null)}>{tr('Créer {length} tâches', { length: pasted.length })}</Button>
            </div>
          </div>
        ) : (
          <form
            className={cn('flex items-center gap-2', depth && 'pl-6')}
            onSubmit={async (e) => {
              e.preventDefault()
              if (!title.trim() || busy) return
              // Le champ reste actif et se vide aussitôt : on enchaîne les tâches sans perdre de lettre
              // (audit du 16/11, A5) ; en cas d'échec, le titre revient s'il n'a rien été tapé depuis
              const typed = title.trim()
              setTitle('')
              if (!(await create([{ title: typed, depth }]))) setTitle((now) => now || typed)
            }}
          >
            <span aria-hidden="true" className="text-muted">
              +
            </span>
            <input
              aria-label={depth ? tr('Nouvelle sous-tâche') : tr('Nouvelle tâche')}
              placeholder={depth ? tr('Sous-tâche · Maj+Tab pour remonter') : tops.length ? tr('Nouvelle tâche · Tab : sous-tâche · coller plusieurs lignes') : tr('Nouvelle tâche · coller plusieurs lignes')}
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              onKeyDown={onInputKey}
              onPaste={onPaste}
              className="h-8 min-w-0 flex-1 border-0 bg-transparent text-ink outline-none placeholder:text-muted"
            />
          </form>
        ))}
    </section>
  )
}
