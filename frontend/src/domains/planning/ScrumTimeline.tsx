import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'

import type { ReactNode } from 'react'

import { api, type Epic } from '../../api'
import { cn } from '../../lib/cn'
import { day, localToday } from '../../lib/format'
import { storePlan } from '../../lib/planCache'
import { target as linkTarget } from '../../lib/hashTarget'
import { forecastAll } from '../../lib/releases'
import { QueryState } from '../../components/ui/QueryState'
import { ProjectSubHead } from '../../components/ProjectTabs'
import { Button } from '../../components/ui/Button'
import { Card } from '../../components/ui/Card'
import { Input, Select } from '../../components/ui/Field'
import { toast } from '../../components/ui/toast'
import { tr, locale } from '../../lib/i18n'
import { ProtectedMark } from '../../components/ui/ProtectedMark'
import { CodeMark } from '../../components/ui/CodeMark'

const DAY = 86_400_000
const kindLabel: Record<string, string> = { kickoff: tr('Amorçage'), lull: tr('Inter-sprint'), sprint: tr('Sprint') }

/**
 * Frise d'un projet Scrum (lot CD, décision du 30 octobre) : l'amorçage, les sprints, les
 * jalons de livraison entre eux, et les épics qui les visent, avec la prévision au rythme de la
 * vélocité. Pas de phases : elles appartiennent au cycle en V.
 */
export function ScrumTimeline({ id }: { id: string }) {
  const qc = useQueryClient()
  const project = useQuery({ queryKey: ['project', id], queryFn: () => api.project.get(id) })
  const agile = useQuery({ queryKey: ['agile', id], queryFn: () => api.agile.get(id) })
  const plan = useQuery({ queryKey: ['plan', id], queryFn: () => api.plan.get(id) })
  const epics = useQuery({ queryKey: ['epics', id], queryFn: () => api.items.epics(id) })
  const metrics = useQuery({ queryKey: ['agile-metrics', id], queryFn: () => api.agile.metrics(id) })
  const [name, setName] = useState('')
  const [date, setDate] = useState('')
  const [contract, setContract] = useState(false)
  if (!agile.data || !plan.data)
    return (
      <QueryState query={agile.data ? plan : agile} shape="block" fallback={tr('La frise ne s’est pas chargée.')}>
        {() => null}
      </QueryState>
    )

  const today = localToday()
  const a = agile.data
  const canEdit = a.can_edit
  const releases = plan.data.tasks.filter((t) => t.kind === 'milestone').sort((x, y) => x.start_date.localeCompare(y.start_date))
  const sprints = [...a.sprints].sort((x, y) => x.start_date.localeCompare(y.start_date))
  const velocity = metrics.data?.velocity.average ?? null
  const list: Epic[] = epics.data ?? []
  const forecasts = forecastAll(
    releases.map((r) => ({ id: r.id, date: r.start_date, epicIds: list.filter((e) => e.release_id === r.id).map((e) => e.id) })),
    a.stories,
    sprints,
    velocity,
    today,
  )
  const dates = [today, ...sprints.flatMap((s) => [s.start_date, s.end_date]), ...releases.map((r) => r.start_date), ...[...forecasts.values()].map((f) => f.reach ?? today)]
  const from = Math.min(...dates.map((d) => Date.parse(d))) - 3 * DAY
  const to = Math.max(...dates.map((d) => Date.parse(d))) + 7 * DAY
  const x = (d: string) => `${(100 * (Date.parse(d) - from)) / (to - from)}%`
  const w = (s: string, e: string) => `${(100 * (Date.parse(e) - Date.parse(s) + DAY)) / (to - from)}%`
  const months: string[] = []
  // Mois en UTC : dates ISO sans fuseau, sinon un jour d'écart fait changer le mois affiché
  for (let t = new Date(from); t.getTime() <= to; t = new Date(Date.UTC(t.getUTCFullYear(), t.getUTCMonth() + 1, 1))) {
    const m = new Date(Date.UTC(t.getUTCFullYear(), t.getUTCMonth(), 1)).toISOString().slice(0, 10)
    if (Date.parse(m) >= from) months.push(m)
  }

  const span = (e: Epic) => {
    const own = a.stories.filter((s) => s.epic_id === e.id)
    const inSprints = sprints.filter((sp) => own.some((s) => s.sprint_id === sp.id))
    const done = own.filter((s) => s.status === 'done').reduce((n, s) => n + (s.points ?? 0), 0)
    const total = own.reduce((n, s) => n + (s.points ?? 0), 0)
    return { first: inSprints[0]?.start_date, last: inSprints[inSprints.length - 1]?.end_date, done, total, backlog: own.some((s) => !s.sprint_id) }
  }
  const addRelease = async () => {
    if (!name.trim() || !date) return
    try {
      await storePlan(qc, id, await api.plan.add(id, { name: name.trim(), kind: 'milestone', start_date: date, milestone_kind: contract ? 'contractual' : 'internal' }))
      setName('')
      setDate('')
      toast.success(tr('Livraison ajoutée'))
    } catch (e) {
      toast.error((e as Error).message)
    }
  }
  const target = async (epic: Epic, release: string) => {
    try {
      qc.setQueryData(['epics', id], await api.items.patchEpic(epic.id, { release_id: release || null }))
    } catch (e) {
      toast.error((e as Error).message)
    }
  }

  return (
    <div className="flex flex-col gap-5">
      <ProjectSubHead
        id={id}
        name={a.project}
        project={project.data}
        active="planning"
        subtitle={tr('Frise Scrum · {length} sprints · {length2} livraisons{v}', { length: sprints.filter((s) => s.kind === 'sprint').length, length2: releases.length, v: velocity ? tr(' · vélocité {velocity} pts', { velocity }) : '' })}
      />

      <div className="grid gap-3 lg:grid-cols-2 xl:grid-cols-3">
        {releases.map((r) => {
          const f = forecasts.get(r.id)!
          const late = f.lateWeeks !== null && f.lateWeeks > 0
          return (
            // Un « Ouvrir » sur ce jalon (agenda, notification : …/planning?tache=…) éclaire sa
            // livraison : la frise n'ouvre pas de fiche de tâche (constaté le 4 novembre)
            <Card key={r.id} {...linkTarget('tache', r.id)} className={cn('flex flex-col gap-1.5 p-4', late && 'border-rough/50')}>
              <span className="flex items-center gap-2">
                <span aria-hidden="true" className={r.protected ? 'text-ink' : 'text-accent'}>
                  ◆
                </span>
                <strong className="font-semibold"><CodeMark code={r.code} />{r.name}</strong>
                {r.protected && <ProtectedMark label={tr('contractuelle')} />}
                <span className="ml-auto text-muted">{day(r.start_date)}</span>
              </span>
              <span className="text-[length:var(--sl-text-small)] text-muted">
                {f.epics ? tr('{done} / {total} épics finis · {points} pts restants', { done: f.epicsDone, total: f.epics, points: f.remaining }) : tr('Aucun épic ne vise cette livraison')}
              </span>
              {f.epics > 0 && f.remaining > 0 && (
                <span className={cn('text-[length:var(--sl-text-small)]', late ? 'font-semibold text-rough' : 'text-calm')}>
                  {f.reach === null
                    ? tr('Vélocité inconnue : pas encore de prévision')
                    : tr('Au rythme actuel : {day}{v}', { day: day(f.reach), v: f.lateWeeks ? (f.lateWeeks > 0 ? tr(' · {lateWeeks} sem. de retard', { lateWeeks: f.lateWeeks }) : tr(' · {v} sem. d’avance', { v: -f.lateWeeks })) : tr(' · à l’heure') })}
                </span>
              )}
            </Card>
          )
        })}
      </div>

      <Card role="region" tabIndex={0} aria-label={tr('Calendrier des sprints, défilant')} className="min-w-0 overflow-x-auto p-4">
        <div className="relative min-w-[880px]">
          <Row label={<span className="text-muted">{tr('Aujourd’hui · {day}', { day: day(today) })}</span>} today={x(today)} short>
            {months.map((m) => (
              <span key={m} className="absolute top-0 border-l border-line pl-1 text-[length:var(--sl-text-min)] text-muted" style={{ left: x(m) }}>
                {new Date(m).toLocaleDateString(locale(), { month: 'short', year: '2-digit', timeZone: 'UTC' })}
              </span>
            ))}
          </Row>

          <Row label={tr('Sprints')} today={x(today)}>
            {sprints.map((s) => (
              <span
                key={s.id}
                title={`${s.name} · ${day(s.start_date, false)} → ${day(s.end_date)}`}
                className={cn(
                  'absolute top-1 flex h-7 items-center overflow-hidden rounded-ui-xs border px-1.5 text-[length:var(--sl-text-min)] whitespace-nowrap',
                  s.kind === 'sprint' ? (s.id === a.current_sprint_id ? 'border-accent bg-accent text-accent-ink' : s.status === 'closed' ? 'border-accent/40 bg-accent-soft text-ink' : 'border-accent/40 bg-surface') : 'border-line bg-sunken text-muted',
                )}
                style={{ left: x(s.start_date), width: w(s.start_date, s.end_date) }}
              >
                {s.kind === 'sprint' ? s.name.replace('Sprint ', 'S') : kindLabel[s.kind]}
              </span>
            ))}
          </Row>
          <Row label={tr('Livraisons')} today={x(today)}>
            {releases.map((r) => (
              <span
                key={r.id}
                className={cn('absolute top-1 flex flex-col text-[length:var(--sl-text-min)] whitespace-nowrap', parseFloat(x(r.start_date)) > 85 ? '-translate-x-full items-end' : '-translate-x-1/2 items-center')}
                style={{ left: x(r.start_date) }}
              >
                <span aria-hidden="true" className={cn('text-[length:var(--sl-panel-title)] leading-none', r.protected ? 'text-ink' : 'text-accent')}>
                  ◆
                </span>
                <span><CodeMark code={r.code} />{r.name}</span>
              </span>
            ))}
          </Row>
          {list.map((e) => {
            const s = span(e)
            const release = releases.find((r) => r.id === e.release_id)
            const f = release ? forecasts.get(release.id) : undefined
            return (
              <Row
                key={e.id}
                today={x(today)}
                label={
                  <span className="flex min-w-0 flex-col">
                    <span className="truncate font-medium" title={e.name}>{e.name}</span>
                    {canEdit ? (
                      <Select aria-label={tr('Livraison visée par {name}', { name: e.name })} value={e.release_id ?? ''} onChange={(ev) => target(e, ev.target.value)} className="h-7 text-[length:var(--sl-text-min)]">
                        <option value="">{tr('Sans livraison')}</option>
                        {releases.map((r) => (
                          <option key={r.id} value={r.id}>
                            {r.name}
                          </option>
                        ))}
                      </Select>
                    ) : (
                      <span className="text-[length:var(--sl-text-min)] text-muted">{release?.name ?? tr('Sans livraison')}</span>
                    )}
                  </span>
                }
              >
                {s.first && s.last && (
                  <span
                    className="absolute top-2 h-5 overflow-hidden rounded-full bg-sunken"
                    style={{ left: x(s.first), width: w(s.first, s.last) }}
                    title={`${s.done} / ${s.total} pts finis`}
                  >
                    <span className="block h-full bg-calm/70" style={{ width: `${s.total ? (100 * s.done) / s.total : 0}%` }} />
                  </span>
                )}
                {s.backlog && f?.reach && s.last && f.reach > s.last && (
                  <span className="absolute top-[18px] border-t-2 border-dashed border-line-strong" style={{ left: x(s.last), width: w(s.last, f.reach) }} title={tr('Reste au backlog, au rythme actuel')} />
                )}
                <span className="absolute top-2 z-[1] bg-surface px-1 leading-5 text-[length:var(--sl-text-min)] text-muted" style={{ left: `calc(${x(s.last ?? today)} + 4px)` }}>{tr('{done}/{total} pts', { done: s.done, total: s.total })}</span>
              </Row>
            )
          })}
        </div>
      </Card>

      {canEdit && (
        <Card className="flex flex-wrap items-end gap-3 p-4">
          <span className="font-semibold">{tr('Nouvelle livraison')}</span>
          <Input aria-label={tr('Nom de la livraison')} placeholder={tr('MVP, démonstration, mise en ligne…')} value={name} onChange={(e) => setName(e.target.value)} className="min-w-[220px] flex-1" />
          <Input aria-label={tr('Date de la livraison')} type="date" value={date} onChange={(e) => setDate(e.target.value)} className="w-44" />
          <label className="flex items-center gap-2 text-muted">
            <input type="checkbox" checked={contract} onChange={(e) => setContract(e.target.checked)} className="accent-[var(--sl-accent)]" />{' '}{tr('Date contractuelle')}</label>
          <Button onClick={addRelease} disabled={!name.trim() || !date}>{tr('Ajouter')}</Button>
        </Card>
      )}
      <p className="m-0 text-[length:var(--sl-text-small)] text-muted">{tr('Une livraison se pose entre deux sprints ; chaque épic en vise une. La prévision compte les points restants des épics visés au rythme de la vélocité moyenne. Barre verte : points finis ; pointillés : ce qui reste au backlog.')}</p>
    </div>
  )
}

function Row({ label, children, today, short = false }: { label: ReactNode; children: ReactNode; today: string; short?: boolean }) {
  return (
    <div className="grid grid-cols-[180px_minmax(0,1fr)] items-start gap-3 border-b border-line py-1.5 last:border-0">
      <div className="pt-1 text-[length:var(--sl-text-small)]">{label}</div>
      <div className={cn('relative', short ? 'h-5' : 'h-11')}>
        <span aria-hidden="true" className="pointer-events-none absolute -top-1.5 -bottom-1.5 z-10 border-l-2 border-rough/50" style={{ left: today }} />
        {children}
      </div>
    </div>
  )
}

