import { dateOf } from '../../gantt/adapter'
import type { Task } from '../../gantt/schedule'
import { cn } from '../../lib/cn'
import { day, pct } from '../../lib/format'
import { useState } from 'react'

import { nextMilestone, phaseTasks, planOutline, type OutlineRow, type OutlineState } from '../../lib/planList'
import { Button } from '../../components/ui/Button'
import { tr } from '../../lib/i18n'
import { ProtectedMark } from '../../components/ui/ProtectedMark'
import { cardBox } from '../../components/ui/Card'
import { CodeMark } from '../../components/ui/CodeMark'

const stateLabel: Record<OutlineState, string> = { done: tr('terminé'), late: tr('en retard'), current: tr('en cours'), future: tr('à venir') }
const stateTone: Record<OutlineState, string> = { done: 'text-calm', late: 'font-semibold text-rough', current: 'text-accent', future: 'text-muted' }

/**
 * Planning au téléphone (lot DC, P2.3) : phases et jalons dans l'ordre du temps, avec leur état
 * et la marge d'un jalon protégé. Une phase se déplie sur ses tâches, et une tâche ouvre sa fiche
 * (rc.13, étude gestion de projet G1) ; la phase en cours est dépliée d'emblée. « Voir le Gantt »
 * ouvre le Gantt habituel.
 */
export function PlanOutline({ tasks, done, origin, today, onGantt, risks, onOpenTask }: { tasks: Task[]; done: Set<string>; origin: number; today: number; onGantt: () => void; risks?: Map<string, number>; onOpenTask?: (id: string) => void }) {
  const rows = planOutline(tasks, today, done)
  const [open, setOpen] = useState<Set<string>>(() => new Set(rows.filter((r) => r.kind === 'phase' && (r.state === 'current' || r.state === 'late')).map((r) => r.id)))
  const toggle = (id: string) =>
    setOpen((prev) => {
      const next = new Set(prev)
      if (next.has(id)) next.delete(id)
      else next.add(id)
      return next
    })
  const next = nextMilestone(rows)
  const date = (d: number) => day(dateOf(origin, d), false)
  return (
    <section aria-label={tr('Phases et jalons')} className="flex flex-col gap-3">
      {next && (
        <p className={`m-0 ${cardBox} px-4 py-3`}>
          <span className="text-muted">{tr('Prochain jalon :')}</span>{' '}
          <CodeMark code={next.code} /><strong className="font-semibold">{next.name}</strong> · {date(next.start)}
          {next.state === 'late' && <span className="font-semibold text-rough"> {tr('· non atteint, date passée')}</span>}
          {next.margin !== null && <span className={cn(next.margin < 0 ? 'text-rough' : 'text-muted')}> · {next.margin < 0 ? tr('dépasse de {v} j sa date protégée', { v: -next.margin }) : tr('{margin} j de marge', { margin: next.margin })}</span>}
        </p>
      )}
      <ul className={`m-0 flex list-none flex-col ${cardBox} p-0`}>
        {rows.map((r) => {
          const children = r.kind === 'phase' ? phaseTasks(tasks, r.id, today, done) : []
          const expanded = open.has(r.id)
          return (
            <li key={r.id} className="border-b border-line last:border-0">
              {r.kind === 'phase' && children.length > 0 ? (
                <button type="button" aria-expanded={expanded} onClick={() => toggle(r.id)} className="flex min-h-row w-full items-center gap-3 bg-transparent px-4 py-2 text-left text-ink">
                  <OutlineLine r={r} date={date} risks={risks} mark={expanded ? '▾' : '▸'} />
                </button>
              ) : (
                <div className={cn('flex min-h-row items-center gap-3 px-4 py-2', r.kind === 'milestone' && 'pl-8')}>
                  <OutlineLine r={r} date={date} risks={risks} />
                </div>
              )}
              {expanded && children.length > 0 && (
                <ul aria-label={tr('Tâches de {name}', { name: r.name })} className="m-0 list-none border-t border-line bg-sunken/40 p-0">
                  {children.map((c) => (
                    <li key={c.id} className="border-b border-line last:border-0">
                      {onOpenTask ? (
                        <button type="button" onClick={() => onOpenTask(c.id)} className="flex min-h-row w-full items-center gap-3 bg-transparent py-2 pr-4 pl-8 text-left text-ink">
                          <OutlineLine r={c} date={date} risks={risks} />
                        </button>
                      ) : (
                        <div className="flex min-h-row items-center gap-3 py-2 pr-4 pl-8">
                          <OutlineLine r={c} date={date} risks={risks} />
                        </div>
                      )}
                    </li>
                  ))}
                </ul>
              )}
            </li>
          )
        })}
        {rows.length === 0 && <li className="px-4 py-3 text-muted">{tr('Ni phase ni jalon dans ce planning.')}</li>}
      </ul>
      <Button className="justify-center" onClick={onGantt}>{tr('Voir le Gantt')}</Button>
      <p className="m-0 text-[length:var(--sl-text-min)] text-muted">{tr('Le Gantt se lit mieux en paysage ou sur tablette ; il s\'y modifie comme sur ordinateur.')}</p>
    </section>
  )
}

/** Une ligne de la liste : repère, nom, dates et avancement, état. */
function OutlineLine({ r, date, risks, mark }: { r: OutlineRow; date: (d: number) => string; risks?: Map<string, number>; mark?: string }) {
  const open = risks?.get(r.id) ?? 0
  return (
    <>
      <span aria-hidden="true" className={cn('w-3 shrink-0 text-center', r.protected ? 'text-ink' : 'text-muted')}>
        {mark ?? (r.kind === 'milestone' ? '◆' : r.kind === 'task' ? '·' : '▬')}
      </span>
      <span className="flex min-w-0 flex-1 flex-col">
        <span className={cn('line-clamp-2', r.kind === 'phase' && 'font-semibold')}>
          <CodeMark code={r.code} fixed />{r.name}{r.protected && <ProtectedMark className="ml-2 align-middle" label={tr('Protégé')} />}
        </span>
        <span className="text-[length:var(--sl-text-min)] text-muted">
          {r.kind === 'milestone' ? date(r.start) : `${date(r.start)} → ${date(r.end - (r.kind === 'task' ? 1 : 0))} · ${pct(r.progress)}`}
          {r.margin !== null && ` · ${r.margin < 0 ? tr('dépasse de {v} j', { v: -r.margin }) : tr('{margin} j de marge', { margin: r.margin })}`}
          {/* Risques (rc.10) : risques ouverts qui menacent l'élément */}
          {open > 0 && r.state !== 'done' && <span className="text-rough">{tr('· {open} risque{v} ouvert{v2}', { open, v: open > 1 ? 's' : '', v2: open > 1 ? 's' : '' })}</span>}
        </span>
      </span>
      <span className={cn('shrink-0 text-[length:var(--sl-text-min)]', stateTone[r.state])}>{stateLabel[r.state]}</span>
    </>
  )
}
