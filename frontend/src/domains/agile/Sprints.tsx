import { useRef, useState } from 'react'

import { api, type AgileData, type SprintItem } from '../../api'
import { Badge } from '../../components/ui/Badge'
import { Button } from '../../components/ui/Button'
import { askConfirm } from '../../components/ui/confirm'
import { Card, CardHeader } from '../../components/ui/Card'
import { CodeMark } from '../../components/ui/CodeMark'
import { EditableText } from '../../components/ui/Editable'
import { RichText } from '../../components/ui/RichText'
import { Field, Input } from '../../components/ui/Field'
import { Segmented } from '../../components/ui/Tabs'
import { toast } from '../../components/ui/toast'
import { CloseSprint } from './CloseSprint'
import { DEFAULT_DAYS, addDays, canReschedule, lastPeriod, nextPeriod, overlapping, rescheduleProblem, workingDays, type Run } from '../../lib/agile'
import { cn } from '../../lib/cn'
import { localToday } from '../../lib/format'
import { target } from '../../lib/hashTarget'
import { tr } from '../../lib/i18n'
import { frDate } from '../../lib/instances'
import { scrollBehavior } from '../../lib/motion'

/**
 * Sprints et inter-sprints (§ 12.37, 0.6.5) : « Planification » montre les périodes à venir et le
 * formulaire qui planifie la suite ; « Rapports » garde les sprints clos, en lecture.
 */
export function Sprints({ data, run, scope = 'upcoming' }: { data: AgileData; run: Run; scope?: 'upcoming' | 'closed' }) {
  const today = localToday()
  const [kind, setKind] = useState<'sprint' | 'lull'>('sprint')
  const [days, setDays] = useState<Record<'sprint' | 'lull', number>>({ ...DEFAULT_DAYS })
  // Une date choisie à la main reste maîtrisée ; sinon la proposition suit la séquence
  const [manual, setManual] = useState<{ start: string; end: string } | null>(null)
  const [goal, setGoal] = useState('')
  const proposed = nextPeriod(data.sprints, days[kind], today)
  const start = manual?.start ?? proposed.start
  const end = manual?.end ?? proposed.end
  const clash = start && end ? overlapping(data.sprints, start, end) : null
  const invalid = !start || !end || end < start
  const last = lastPeriod(data.sprints)
  const formRef = useRef<HTMLFormElement>(null)
  const follow = (k: 'sprint' | 'lull') => {
    setKind(k)
    setManual(null)
    formRef.current?.scrollIntoView({ behavior: scrollBehavior(), block: 'center' })
    formRef.current?.querySelector('input')?.focus({ preventScroll: true })
  }
  const closed = scope === 'closed'
  const periods = data.sprints.filter((sp) => (sp.status === 'closed') === closed)
  // Liste vide cachée (règle des panneaux) : pas de sprint clos, pas de bloc dans les rapports
  const planner = !closed && data.can_edit
  if (!periods.length && !planner) return null
  return (
    <div className={cn('grid gap-5 [&>*]:min-w-0', planner && periods.length > 0 && 'lg:grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)]')}>
      {periods.length > 0 && <Card>
        <CardHeader
          title={closed ? tr('Sprints clos') : tr('Sprints et inter-sprints à venir')}
          subtitle={closed ? tr('Engagé et livré de chaque sprint terminé ; la vélocité en part.') : tr('L’inter-sprint est la pause entre deux sprints : finaliser, préparer, se former, traiter le run. Il est hors vélocité.')}
          actions={
            planner && last ? (
              <span className="flex flex-wrap gap-2">
                <Button size="sm" variant="secondary" onClick={() => follow('sprint')}>{tr('+ Sprint à la suite')}</Button>
                <Button size="sm" variant="secondary" onClick={() => follow('lull')}>{tr('+ Inter-sprint à la suite')}</Button>
              </span>
            ) : undefined
          }
        />
        <ol className="m-0 flex list-none flex-col p-0">
          {[...periods].reverse().map((sp) => (
            <li key={sp.id} {...target('sprint', sp.id)} className={cn('flex flex-col gap-1.5 border-b border-line px-5 py-3 last:border-0', sp.kind === 'lull' && 'bg-sunken/50')}>
              <span className="flex flex-wrap items-center gap-2">
                <CodeMark code={sp.code} fixed />
                {data.can_edit && canReschedule(sp) ? (
                  <EditableText label={tr('Nom de la période')} value={sp.name} className="font-semibold" onSave={(name) => name.trim() && run(() => api.agile.patchSprint(sp.id, { name: name.trim() }))} />
                ) : (
                  <span className="font-semibold">{sp.name}</span>
                )}
                <Badge tone={sp.status === 'active' ? 'accent' : sp.status === 'closed' ? 'neutral' : 'swell'}>
                  {sp.status === 'active' ? tr('En cours') : sp.status === 'closed' ? tr('Clos') : tr('Planifié')}
                </Badge>
                <span className="text-[length:var(--sl-text-small)] text-muted">
                  {frDate(sp.start_date, false)} → {frDate(sp.end_date)}
                </span>
                {data.can_edit && canReschedule(sp) && <Reschedule data={data} sp={sp} run={run} />}
                {sp.kind === 'sprint' && (
                  <span className="ml-auto font-data text-[length:var(--sl-text-small)]">
                    {sp.status === 'closed' ? `${sp.done_points ?? 0} / ${sp.committed_points ?? 0} pts` : `${sp.points_done} / ${sp.points} pts`}
                  </span>
                )}
              </span>
              {sp.kind === 'sprint' ? (
                data.can_edit && sp.status !== 'closed' ? (
                  <EditableText label={tr('Objectif')} value={sp.goal ?? ''} placeholder={tr('Objectif du sprint…')} onSave={(g) => run(() => api.agile.patchSprint(sp.id, { goal: g }))} />
                ) : (
                  sp.goal && <span className="text-muted">{tr('Objectif : {goal}', { goal: sp.goal })}</span>
                )
              ) : data.can_edit ? (
                <EditableText label={tr('Contenu de l’inter-sprint')} multiline value={sp.notes ?? ''} placeholder={tr('Finaliser, préparer, se former, run…')} onSave={(n) => run(() => api.agile.patchSprint(sp.id, { notes: n }))} />
              ) : (
                sp.notes && <RichText text={sp.notes} className="text-muted" />
              )}
              {data.can_edit && sp.kind === 'sprint' && sp.status !== 'closed' && (
                <span className="flex gap-2">
                  {sp.status === 'planned' && (
                    <>
                      <Button size="sm" onClick={() => run(() => api.agile.patchSprint(sp.id, { status: 'active' }))}>{tr('Démarrer')}</Button>
                      <Button size="sm" variant="ghost" onClick={async () => (await askConfirm(tr('Supprimer « {name} » ?', { name: sp.name }), tr('Ses stories retournent au backlog.'))) && run(() => api.agile.deleteSprint(sp.id))}>{tr('Supprimer')}</Button>
                    </>
                  )}
                  {sp.status === 'active' && (
                    <CloseSprint data={data} sprint={sp} run={run} />
                  )}
                </span>
              )}
              {data.can_edit && sp.kind === 'lull' && sp.status !== 'closed' && (
                <span>
                  <Button size="sm" variant="ghost" onClick={() => run(() => api.agile.patchSprint(sp.id, { status: 'closed' }))}>{tr('Terminer l’inter-sprint')}</Button>
                </span>
              )}
            </li>
          ))}
        </ol>
      </Card>}
      {planner && (
        <Card className="order-first lg:order-none">
          <CardHeader
            title={last ? tr('Planifier la suite de {name}', { name: last.name }) : tr('Planifier la première période')}
            subtitle={tr('La période proposée commence le lendemain de la précédente ; la durée se règle ici.')}
          />
          <form
            ref={formRef}
            className="flex flex-col gap-3 px-5 py-4"
            onSubmit={(e) => {
              e.preventDefault()
              if (invalid || clash) return
              const label = kind === 'sprint' ? tr('Sprint') : tr('Inter-sprint')
              run(async () => {
                const next = await api.agile.addSprint(data.project_id, { kind, start_date: start, end_date: end, ...(kind === 'sprint' ? { goal } : { notes: goal }) })
                toast.success(tr('{label} planifié du {frDate} au {frDate2}', { label, frDate: frDate(start, false), frDate2: frDate(end) }))
                // Après succès, la proposition suivante repart de la nouvelle fin
                setManual(null)
                setGoal('')
                return next
              })
            }}
          >
            <Segmented
              label={tr('Type')}
              value={kind}
              options={[
                ['sprint', tr('Sprint')],
                ['lull', tr('Inter-sprint')],
              ]}
              onChange={(k) => {
                setKind(k)
                setManual(null)
              }}
            />
            <div className="grid grid-cols-[minmax(0,1fr)_minmax(0,1fr)_96px] items-end gap-3">
              <Field label={tr('Début')}>
                {(fid) => (
                  <Input
                    id={fid}
                    type="date"
                    value={start}
                    onChange={(e) => e.target.value && setManual({ start: e.target.value, end: addDays(e.target.value, days[kind] - 1) })}
                  />
                )}
              </Field>
              <Field label={tr('Fin (incluse)')}>
                {(fid) => <Input id={fid} type="date" value={end} min={start} onChange={(e) => e.target.value && setManual({ start, end: e.target.value })} />}
              </Field>
              <Field label={tr('Durée (j)')}>
                {(fid) => (
                  <Input
                    id={fid}
                    type="number"
                    min={1}
                    max={90}
                    value={days[kind]}
                    onChange={(e) => {
                      const n = Math.max(1, Math.min(90, Number(e.target.value) || 1))
                      setDays((d) => ({ ...d, [kind]: n }))
                      setManual(manual ? { start: manual.start, end: addDays(manual.start, n - 1) } : null)
                    }}
                  />
                )}
              </Field>
            </div>
            {!invalid && (
              <p className={cn('m-0 text-[length:var(--sl-text-small)]', clash ? 'text-rough' : 'text-muted')} aria-live="polite">
                {clash
                  ? tr('Ces dates chevauchent {name} ({frDate} → {frDate2}).', { name: clash.name, frDate: frDate(clash.start_date, false), frDate2: frDate(clash.end_date, false) })
                  : tr('Du {frDate} au {frDate2} · {v} jours calendaires, {workingDays} ouvrés{v2}', { frDate: frDate(start, false), frDate2: frDate(end), v: Math.round((Date.parse(end) - Date.parse(start)) / 86_400_000) + 1, workingDays: workingDays(start, end), v2: manual ? tr(' · dates choisies à la main') : '' })}
                {manual && (
                  <button type="button" className="ml-2 text-accent hover:underline" onClick={() => setManual(null)}>{tr('Revenir à la suite proposée')}</button>
                )}
              </p>
            )}
            <Field label={kind === 'sprint' ? tr('Objectif') : tr('Contenu prévu')}>{(fid) => <Input id={fid} value={goal} onChange={(e) => setGoal(e.target.value)} />}</Field>
            <Button type="submit" disabled={invalid || Boolean(clash)}>
              {kind === 'sprint' ? tr('Planifier le sprint') : tr('Planifier l’inter-sprint')}
            </Button>
          </form>
        </Card>
      )}
    </div>
  )
}

/** Dates d'une période pas encore démarrée (lot DD) : on la décale tant qu'elle n'a pas commencé. */
function Reschedule({ data, sp, run }: { data: AgileData; sp: SprintItem; run: Run }) {
  const [open, setOpen] = useState(false)
  const [start, setStart] = useState(sp.start_date)
  const [end, setEnd] = useState(sp.end_date)
  const problem = rescheduleProblem(data.sprints, sp.id, start, end)
  const unchanged = start === sp.start_date && end === sp.end_date
  if (!open)
    return (
      <button
        type="button"
        className="text-[length:var(--sl-text-small)] text-accent hover:underline"
        onClick={() => {
          setStart(sp.start_date)
          setEnd(sp.end_date)
          setOpen(true)
        }}
      >{tr('Modifier les dates')}</button>
    )
  return (
    <form
      className="flex w-full flex-wrap items-end gap-3"
      aria-label={tr('Dates de {name}', { name: sp.name })}
      onSubmit={(e) => {
        e.preventDefault()
        if (problem || unchanged) return
        run(async () => {
          const next = await api.agile.patchSprint(sp.id, { start_date: start, end_date: end })
          toast.success(tr('{name} replanifié du {frDate} au {frDate2}', { name: sp.name, frDate: frDate(start, false), frDate2: frDate(end) }))
          setOpen(false)
          return next
        })
      }}
    >
      <Field label={tr('Début')}>{(fid) => <Input id={fid} type="date" value={start} onChange={(e) => setStart(e.target.value)} />}</Field>
      <Field label={tr('Fin (incluse)')}>{(fid) => <Input id={fid} type="date" value={end} min={start} onChange={(e) => setEnd(e.target.value)} />}</Field>
      <span className="flex gap-2">
        <Button size="sm" type="submit" disabled={Boolean(problem) || unchanged}>{tr('Enregistrer les dates')}</Button>
        <Button size="sm" variant="ghost" type="button" onClick={() => setOpen(false)}>{tr('Annuler')}</Button>
      </span>
      <p className={cn('m-0 w-full text-[length:var(--sl-text-small)]', problem ? 'text-rough' : 'text-muted')} aria-live="polite">
        {problem ?? tr('{workingDays} jours ouvrés', { workingDays: workingDays(start, end) })}
      </p>
    </form>
  )
}

