import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useContext, useState } from 'react'

import { api, type TimeWeek, type TimeWeekRow } from '../../api'
import { cn } from '../../lib/cn'
import { ToggleButton } from '../../components/ui/ToggleButton'
import { day as frDay, localToday } from '../../lib/format'
import { daysLabel, halfLabel, mondayOf, nextHalf, nextWorkday, toSend, visibleToManager, weekIsEmpty, weekStatusLabel } from '../../lib/timesheet'
import { Button } from '../../components/ui/Button'
import { Card, CardHeader, InFold, cardBox } from '../../components/ui/Card'
import { FoldButton, useFold } from '../../components/ui/Fold'
import { toast } from '../../components/ui/toast'
import { tr } from '../../lib/i18n'

const today = () => localToday()

/**
 * Ma semaine (lot U) : toutes mes tâches, cinq jours, une case par demi-journée. Un appui fait
 * passer la case de vide à ½ journée puis à la journée. Les jours incomplets sont signalés
 * quand un de mes projets demande la saisie. `fold` la replie au téléphone (lot DC, P1.6) : le volet
 * n'existe que s'il a quelque chose à montrer, sinon il s'ouvrirait sur du vide (retour du 2 novembre).
 *
 * Temps validés (0.4.3) : sur un projet qui le demande, la semaine s'envoie (« Envoyer ma
 * semaine », ici et dans le bouton flottant de l'accueil au téléphone) ; envoyée ou validée, sa
 * ligne est verrouillée ; renvoyée, le motif s'affiche. « Préremplir » reprend mes affectations
 * dans les cases vides. Au téléphone, une journée à l'écran, ½ ou 1 en grand, jour précédent et
 * suivant.
 */
const MY_WEEK_ROWS = 3
const hasTime = (cells: Record<string, number>) => Object.values(cells).some((v) => v > 0)
const hasPlan = (w: TimeWeek) => w.rows.some((r) => !r.locked && Object.entries(r.planned ?? {}).some(([d, h]) => h > 0 && !r.cells[d] && d <= today()))

/** Envoyer la semaine : le geste commun à l'accueil (bouton flottant) et à « Ma semaine ». */
export function useSendWeek() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (start: string) => api.time.submit(start),
    onSuccess: (out) => {
      qc.invalidateQueries({ queryKey: ['me', 'time'] })
      const sent = tr('Semaine envoyée : {projects}', { projects: out.sent.join(', ') })
      // Jours ouvrés incomplets (0.5.0, lot 7) : averti, la semaine part quand même
      const missing = (out.missing ?? []).map((d) => frDay(d, false)).join(', ')
      if (!out.missing?.length) toast.success(sent)
      else toast.warning(`${sent}. ${out.missing.length > 1 ? tr('Jours incomplets : {days}', { days: missing }) : tr('Jour incomplet : {days}', { days: missing })}`)
    },
    onError: (e: Error) => toast.error(e.message),
  })
}

function WeekStates({ w, start, now }: { w: TimeWeek; start: string; now: string }) {
  if (!w.weeks?.length) return null
  return (
    <ul className="m-0 flex list-none flex-col gap-1 px-5 pb-2 text-[length:var(--sl-text-small)]">
      {w.weeks.map((s) => (
        <li key={s.project_id} className={cn(s.status === 'returned' ? 'text-swell' : 'text-muted')}>
          {tr('{project} : semaine {status}', { project: s.project, status: weekStatusLabel(s.status) })}
          {s.status === 'returned' && s.reason ? ` · ${s.reason}` : ''}
          {visibleToManager(s.status, start, now) && <span className="text-swell"> · {tr('non envoyée, visible de votre responsable')}</span>}
        </li>
      ))}
    </ul>
  )
}

function Cell({ row, d, w, onSet, pending }: { row: TimeWeekRow; d: string; w: TimeWeek; onSet: (half: number) => void; pending: boolean }) {
  const half = row.cells[d] ?? 0
  const future = d > today()
  const locked = Boolean(row.locked)
  return (
    <button
      type="button"
      // Pendant l'enregistrement, le bouton reste actif pour garder le focus du
      // clavier (étude gestion de projet, G5) ; le clic est simplement ignoré
      disabled={future || locked}
      aria-disabled={pending || undefined}
      aria-label={
        locked
          ? tr('{task}, {frDay} : {halfLabel}, semaine envoyée', { task: row.task, frDay: frDay(d, false), halfLabel: halfLabel(half) })
          : tr('{task}, {frDay} : {halfLabel}. Appuyer pour changer, Suppr pour effacer', { task: row.task, frDay: frDay(d, false), halfLabel: halfLabel(half) })
      }
      title={locked ? tr('Semaine envoyée ou validée : elle ne change plus') : half ? tr('Cliquer pour changer · Suppr pour effacer') : undefined}
      onClick={() => !pending && onSet(nextHalf(half, 2 - ((w.totals[d] ?? 0) - half)))}
      onKeyDown={(e) => {
        if ((e.key === 'Delete' || e.key === 'Backspace') && half > 0 && !pending && !locked) {
          e.preventDefault()
          onSet(0)
        }
      }}
      className={cn(
        'h-10 w-full rounded-ui-sm border text-[length:var(--sl-text-small)] transition-colors max-lg:h-[var(--sl-target-min)]',
        half === 2 ? 'border-accent bg-accent text-accent-ink' : half === 1 ? 'border-accent bg-accent-soft text-accent' : 'border-line bg-surface text-muted hover:bg-sunken',
        (future || locked) && 'opacity-50',
      )}
    >
      {half === 2 ? daysLabel(1) : half === 1 ? '½' : ''}
    </button>
  )
}

/** Téléphone : une journée, chaque tâche avec ½ et 1 en grand, veille et lendemain ouvrés. */
function DayView({ w, current, setCurrent, onSet, pending }: { w: TimeWeek; current: string; setCurrent: (d: string) => void; onSet: (taskId: string, d: string, half: number) => void; pending: boolean }) {
  const total = w.totals[current] ?? 0
  return (
    <div className="flex flex-col gap-2 px-4 pb-3">
      <div className="flex items-center justify-between gap-2">
        <Button size="sm" variant="ghost" aria-label={tr('Jour précédent')} onClick={() => setCurrent(nextWorkday(current, -1))}>
          ‹
        </Button>
        <span className="font-semibold">
          {frDay(current, false)} · <span className="font-data">{daysLabel(total / 2)}</span>
        </span>
        <Button size="sm" variant="ghost" aria-label={tr('Jour suivant')} disabled={current >= today()} onClick={() => setCurrent(nextWorkday(current, 1))}>
          ›
        </Button>
      </div>
      <ul className="m-0 flex list-none flex-col p-0">
        {w.rows.map((r) => {
          const half = r.cells[current] ?? 0
          const room = 2 - (total - half)
          return (
            <li key={r.task_id} className="flex items-center justify-between gap-3 border-t border-line py-2">
              <span className="min-w-0">
                <span className="block font-medium [overflow-wrap:anywhere]">{r.task}</span>
                <span className="text-[length:var(--sl-text-min)] text-muted">{r.project}{r.locked ? ` · ${tr('semaine verrouillée')}` : ''}</span>
              </span>
              <span className="flex shrink-0 gap-2" role="group" aria-label={r.task}>
                {[1, 2].map((h) => (
                  <ToggleButton
                    key={h}
                    variant="tile"
                    label={halfLabel(h)}
                    title={r.locked ? tr('Semaine envoyée ou validée : elle ne change plus') : h > room && half !== h ? tr('Journée déjà pleine') : undefined}
                    pressed={half === h}
                    disabled={Boolean(r.locked) || pending || (h > room && half !== h)}
                    onPressedChange={() => onSet(r.task_id, current, half === h ? 0 : h)}
                    className={cn(
                      'h-[var(--sl-target-min)] min-w-[var(--sl-target-min)] rounded-ui-sm border px-3 font-semibold',
                      half === h ? 'border-accent bg-accent text-accent-ink' : 'border-line bg-surface text-ink',
                      r.locked && 'opacity-50',
                    )}
                  >
                    {h === 1 ? '½' : '1'}
                  </ToggleButton>
                ))}
              </span>
            </li>
          )
        })}
      </ul>
    </div>
  )
}

export function MyWeek({ fold = false }: { fold?: boolean }) {
  const inFold = useContext(InFold)
  const qc = useQueryClient()
  const [start, setStart] = useState(mondayOf(today()))
  const [current, setCurrent] = useState(() => (new Date().getDay() % 6 === 0 ? nextWorkday(today(), -1) : today()))
  // Au téléphone, la semaine suit le jour affiché
  const shownStart = fold ? mondayOf(current) : start
  const q = useQuery({ queryKey: ['me', 'time', shownStart], queryFn: () => api.time.week(shownStart) })
  const save = useMutation({
    mutationFn: (v: { task_id: string; day: string; half_days: number }) => api.time.log(v),
    onSuccess: (_, v) => {
      qc.invalidateQueries({ queryKey: ['me', 'time'] })
      qc.invalidateQueries({ queryKey: ['time', v.task_id] })
    },
    onError: (e: Error) => toast.error(e.message),
  })
  const prefill = useMutation({
    mutationFn: () => api.time.prefill(shownStart),
    onSuccess: (out) => {
      qc.invalidateQueries({ queryKey: ['me', 'time'] })
      toast.success(out.filled ? tr('{days} reprise{s} de vos affectations', { days: daysLabel(out.filled / 2), s: out.filled > 2 ? 's' : '' }) : tr('Rien à reprendre : les cases sont déjà remplies'))
    },
    onError: (e: Error) => toast.error(e.message),
  })
  const send = useSendWeek()
  const w = q.data
  // Accueil plus court (#149) : les tâches où du temps est saisi cette semaine d'abord, puis
  // trois autres au plus ; « Voir les N autres » pour le reste
  const rows = w ? [...w.rows].sort((a, b) => Number(hasTime(b.cells)) - Number(hasTime(a.cells))) : []
  const shownRows = useFold(rows, MY_WEEK_ROWS, Math.max(MY_WEEK_ROWS, rows.filter((r) => hasTime(r.cells)).length))
  if (!w || weekIsEmpty(w.rows.length, shownStart, today())) return null
  const now = today()
  const pending = toSend(w.weeks)
  const actions = (
    <span className="flex flex-wrap gap-2 px-5 pb-3 max-lg:px-4">
      {hasPlan(w) && (
        <Button size="sm" variant="ghost" disabled={prefill.isPending} onClick={() => prefill.mutate()}>
          {tr('Préremplir depuis mes affectations')}
        </Button>
      )}
      {pending.length > 0 && (
        <Button size="sm" disabled={send.isPending} onClick={() => send.mutate(shownStart)}>
          {tr('Envoyer ma semaine')}
        </Button>
      )}
    </span>
  )
  const card = (
    <Card className="lg:col-span-2">
      <CardHeader
        title={tr('Ma semaine')}
        subtitle={w.missing.length ? tr('{length} jour{v} à compléter : un de vos projets demande la saisie des temps', { length: w.missing.length, v: w.missing.length > 1 ? 's' : '' }) : tr('Temps passés, à la demi-journée. Un appui : ½ journée, deux : la journée.')}
        actions={
          fold ? undefined : (
            <span className="flex gap-1">
              <Button size="sm" variant="ghost" aria-label={tr('Semaine précédente')} onClick={() => setStart(mondayOf(start, -1))}>
                ‹
              </Button>
              <Button size="sm" variant="ghost" aria-label={tr('Semaine suivante')} disabled={start >= mondayOf(now)} onClick={() => setStart(mondayOf(start, 1))}>
                ›
              </Button>
            </span>
          )
        }
      />
      <WeekStates w={w} start={shownStart} now={now} />
      {fold ? (
        <DayView w={w} current={current} setCurrent={setCurrent} pending={save.isPending} onSet={(task_id, d, half_days) => save.mutate({ task_id, day: d, half_days })} />
      ) : (
        <>
          <div role="region" tabIndex={0} aria-label={tr('Temps de la semaine, défilant')} className="overflow-x-auto">
            <table className="w-full min-w-[560px] border-collapse text-[length:var(--sl-text-small)]">
              <caption className="sr-only">{tr('Temps de la semaine')}</caption>
              <thead>
                <tr className="text-[length:var(--sl-text-min)] text-muted">
                  <th className="px-5 py-2 text-left font-normal">{tr('Tâche')}</th>
                  {w.days.map((d) => (
                    <th key={d} className={cn('w-20 px-1 py-2 font-normal', w.missing.includes(d) && 'text-swell')}>
                      {frDay(d, false)}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {shownRows.shown.map((r) => (
                  <tr key={r.task_id} className="border-t border-line">
                    <td className="px-5 py-2">
                      <span className="block font-medium">{r.task}</span>
                      <span className="text-[length:var(--sl-text-min)] text-muted">{r.project}</span>
                    </td>
                    {w.days.map((d) => (
                      <td key={d} className="px-1 py-1.5 text-center">
                        <Cell row={r} d={d} w={w} pending={save.isPending} onSet={(half_days) => save.mutate({ task_id: r.task_id, day: d, half_days })} />
                      </td>
                    ))}
                  </tr>
                ))}
                <tr className="border-t border-line text-[length:var(--sl-text-small)] text-muted">
                  <td className="px-5 py-2">{tr('Total')}</td>
                  {w.days.map((d) => (
                    <td key={d} className={cn('py-2 text-center font-data', w.missing.includes(d) && 'font-semibold text-swell')}>
                      {daysLabel((w.totals[d] ?? 0) / 2)}
                    </td>
                  ))}
                </tr>
              </tbody>
            </table>
          </div>
          <FoldButton {...shownRows} />
        </>
      )}
      {actions}
    </Card>
  )
  // Déjà dans un repli du tableau de bord (BoardFold) : un seul repli et un seul titre (0.7.1,
  // retour du propriétaire : « Ma semaine » repliée deux fois au téléphone)
  return fold && !inFold ? (
    <details className={cardBox}>
      <summary className="cursor-pointer px-4 font-semibold">{tr('Ma semaine · temps passés')}</summary>
      {card}
    </details>
  ) : (
    card
  )
}
