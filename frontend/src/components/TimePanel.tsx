import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'

import { api, type ExceptionalKind } from '../api'
import { cn } from '../lib/cn'
import { day as frDay } from '../lib/format'
import { lastWorkdays, halfLabel, daysLabel, kindLabel, kindToSend } from '../lib/timesheet'
import { TimeKindPicker } from './TimeKindPicker'
import { Badge } from './ui/Badge'
import { Button } from './ui/Button'
import { Input } from './ui/Field'
import { toast } from './ui/toast'
import { tr } from '../lib/i18n'

/**
 * Temps passés sur une tâche (lot U) : à la demi-journée, sans validation. Le reste à faire,
 * facultatif, met à jour l'avancement (passé ÷ (passé + reste)). Un jour non travaillé (férié,
 * fermeture) se saisit avec un type (1.1.8).
 */
export function TimePanel({ taskId, projectId }: { taskId: string; projectId: string }) {
  const qc = useQueryClient()
  const q = useQuery({ queryKey: ['time', taskId], queryFn: () => api.time.task(taskId) })
  const choices = lastWorkdays(5)
  const [day, setDay] = useState(choices[0])
  const [remaining, setRemaining] = useState('')
  const [comment, setComment] = useState('')
  /** Facturable (lot PB) : choix explicite, sinon celui du jour ou du projet client */
  const [billable, setBillable] = useState<boolean | null>(null)
  const [chosen, setChosen] = useState<ExceptionalKind | null>(null)
  const kinds: ExceptionalKind[] = q.data?.kinds ?? ['on_call', 'overtime', 'intervention']
  const kind: ExceptionalKind = chosen && kinds.includes(chosen) ? chosen : (kinds[0] ?? 'on_call')
  const held = q.data?.mine.find((e) => e.day === day)
  const save = useMutation({
    mutationFn: (half: number) =>
      api.time.log({
        task_id: taskId,
        day,
        half_days: half,
        remaining_half_days: remaining === '' ? null : Math.round(Number(remaining.replace(',', '.')) * 2),
        comment: comment.trim() || null,
        billable: billable ?? undefined,
        kind: kindToSend(q.data?.off_days, day, held?.kind, !!held?.half_days, kind) as ExceptionalKind | undefined,
      }),
    onSuccess: (out, half) => {
      qc.setQueryData(['time', taskId], out)
      for (const key of [['me', 'work'], ['me', 'time'], ['plan', projectId], ['project', projectId], ['thread', taskId], ['project-time', projectId]])
        qc.invalidateQueries({ queryKey: key })
      setRemaining('')
      setComment('')
      setBillable(null)
      toast.success(half ? `${halfLabel(half)} le ${frDay(day, false)}` : tr('Temps du {frDay} effacé', { frDay: frDay(day, false) }))
    },
    onError: (e: Error) => toast.error(e.message),
  })
  if (q.isPending || !q.data) return null
  const t = q.data
  const entry = t.mine.find((e) => e.day === day)
  const current = entry?.half_days ?? 0
  const isBillable = billable ?? (entry ? !!entry.billable : !!t.client_project)
  const showBillable = !!t.client_project || t.mine.some((e) => e.billable)
  return (
    <section aria-label={tr('Temps passés')} className="flex flex-col gap-3 border-b border-line px-5 py-4">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <span className="flex items-center gap-2 font-semibold">{tr('Temps passés')}{' '}{t.required && <Badge tone="swell">{tr('saisie demandée')}</Badge>}
        </span>
        <span className="text-[length:var(--sl-text-small)] text-muted">{tr('{daysLabel} au total{v} · vous {daysLabel2}', { daysLabel: daysLabel(t.spent_days), v: t.planned_days ? tr(' sur {daysLabel} prévus', { daysLabel: daysLabel(t.planned_days) }) : '', daysLabel2: daysLabel(t.my_days) })}</span>
      </div>
      {t.can_log && (
        <>
          <div className="flex flex-wrap gap-1.5" role="radiogroup" aria-label={tr('Jour')}>
            {choices.map((d) => {
              const half = t.mine.find((e) => e.day === d)?.half_days ?? 0
              return (
                <button
                  key={d}
                  type="button"
                  role="radio"
                  aria-checked={day === d}
                  onClick={() => setDay(d)}
                  className={cn(
                    'flex h-11 min-w-16 flex-col items-center justify-center rounded-ui-sm border px-2 text-[length:var(--sl-text-min)]',
                    day === d ? 'border-accent bg-accent-soft text-accent' : 'border-line-strong bg-surface text-ink hover:bg-sunken',
                  )}
                >
                  {frDay(d, false)}
                  <span className="text-[length:var(--sl-text-min)] text-muted">{half ? halfLabel(half) : t.off_days?.includes(d) ? tr('non travaillé') : '—'}</span>
                </button>
              )
            })}
          </div>
          {t.off_days?.includes(day) &&
            (entry?.half_days ? (
              <p className="m-0 text-[length:var(--sl-text-small)] text-muted">{tr('Jour non travaillé : saisi comme {kind}', { kind: kindLabel(entry.kind ?? 'normal').toLowerCase() })}</p>
            ) : (
              <TimeKindPicker kinds={kinds} value={kind} onChange={setChosen} />
            ))}
          <div className="flex flex-wrap items-end gap-2">
            <label className="flex flex-col gap-1 text-[length:var(--sl-text-small)] text-muted">{tr('Reste à faire (jours, facultatif)')}<Input inputMode="decimal" placeholder={tr('ex. 3,5')} value={remaining} onChange={(e) => setRemaining(e.target.value)} className="w-32" />
            </label>
            <label className="flex min-w-40 flex-1 flex-col gap-1 text-[length:var(--sl-text-small)] text-muted">{tr('Commentaire')}<Input value={comment} maxLength={300} onChange={(e) => setComment(e.target.value)} />
            </label>
            {showBillable && (
              <label className="flex h-11 items-center gap-2 text-[length:var(--sl-text-small)]">
                <input type="checkbox" checked={isBillable} onChange={(e) => setBillable(e.target.checked)} className="size-4 accent-[var(--sl-accent)]" />{tr('Facturable')}</label>
            )}
          </div>
          <div className="flex flex-wrap gap-2">
            <Button variant={current === 1 ? 'primary' : 'secondary'} disabled={save.isPending} onClick={() => save.mutate(1)}>{tr('Une demi-journée')}</Button>
            <Button variant={current === 2 ? 'primary' : 'secondary'} disabled={save.isPending} onClick={() => save.mutate(2)}>{tr('La journée')}</Button>
            {current > 0 && (
              <Button variant="ghost" disabled={save.isPending} onClick={() => save.mutate(0)}>{tr('Effacer ce jour')}</Button>
            )}
          </div>
          <p className="m-0 text-[length:var(--sl-text-min)] text-muted">{tr('Le reste à faire, s’il est donné, fait monter l’avancement jusqu’à passé ÷ (passé + reste), sans jamais le baisser.')}</p>
        </>
      )}
      {t.people && t.people.length > 0 && (
        <p className="m-0 text-[length:var(--sl-text-small)] text-muted">{tr('Par personne : {join}', { join: t.people.map((p) => `${p.name} ${daysLabel(p.days)}`).join(' · ') })}</p>
      )}
    </section>
  )
}
