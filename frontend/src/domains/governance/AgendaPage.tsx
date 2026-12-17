import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'

import { api } from '../../api'
import { CalendarSync } from '../../components/CalendarSync'
import { Badge } from '../../components/ui/Badge'
import { Button } from '../../components/ui/Button'
import { Card } from '../../components/ui/Card'
import { DayInput } from '../../components/ui/DayInput'
import { Checkbox, Field } from '../../components/ui/Field'
import { FormShell } from '../../components/ui/FormShell'
import type { Issue } from '../../lib/apiError'
import { toast } from '../../components/ui/toast'
import { QueryState } from '../../components/ui/QueryState'
import { ScreenHeader } from '../../components/ui/ScreenHeader'
import { Segmented } from '../../components/ui/Tabs'
import { ToggleButton } from '../../components/ui/ToggleButton'
import {
  FAMILY_LABEL,
  SCOPE_LABEL,
  WEEKDAYS,
  byDay,
  dayTitle,
  familyOf,
  filterEvents,
  icsUrl,
  localDay,
  range,
  rangeTitle,
  shift,
  timeOf,
  type AgendaEvent,
  type AgendaFamily,
  type AgendaMode,
  type AgendaScope,
} from '../../lib/agenda'
import { useMobile } from '../../lib/breakpoint'
import { holidayOf } from '../../lib/holidays'
import { cn } from '../../lib/cn'
import { useSubView } from '../../lib/useSubView'
import { tr } from '../../lib/i18n'
import { CodeMark } from '../../components/ui/CodeMark'
import { coded } from '../../lib/codes'

const TONE: Record<AgendaFamily, string> = {
  milestone: 'border-l-accent',
  meeting: 'border-l-calm',
  deadline: 'border-l-swell',
  sprint: 'border-l-line-strong',
  plan: 'border-l-brand',
  absence: 'border-l-muted',
}

const MARK: Record<AgendaFamily, string> = {
  milestone: '◆',
  meeting: '●',
  deadline: '▬',
  sprint: '↔',
  plan: '★',
  absence: '○',
}

/**
 * Agenda (lot DL) : jalons, séances, échéances et sprints de ce que la personne peut lire, par
 * semaine ou par mois (en liste par jour au téléphone et sur tablette). Chaque événement ouvre
 * son élément ; « Synchroniser mon agenda » donne le lien d'abonnement personnel.
 */
export function AgendaPage() {
  const mobile = useMobile()
  const [mode, setMode] = useSubView<AgendaMode>(['week', 'month'], 'month', '#/agenda')
  const [anchor, setAnchor] = useState(() => localDay(new Date()))
  const [scope, setScope] = useState<AgendaScope>('projects')
  const [families, setFamilies] = useState<Set<AgendaFamily>>(new Set())
  const [syncOpen, setSyncOpen] = useState(false)
  const [awayOpen, setAwayOpen] = useState(false)
  const r = range(mode, anchor)
  const query = useQuery({
    queryKey: ['agenda', r.start, r.end, scope],
    queryFn: () => api.agenda.list(r.start, r.end, scope),
  })
  const events = filterEvents(query.data ?? [], families)
  const groups = byDay(events)
  const today = localDay(new Date())
  const present = new Set((query.data ?? []).map((e) => familyOf(e.kind)))

  const toggle = (f: AgendaFamily) =>
    setFamilies((current) => {
      const next = new Set(current)
      if (next.has(f)) next.delete(f)
      else next.add(f)
      return next
    })

  return (
    <div className="flex flex-col gap-4">
      <ScreenHeader
        title={tr('Agenda')}
        inline={1}
        secondary={[
          { label: tr('Déclarer une absence'), onSelect: () => setAwayOpen(true) },
          { label: tr('Synchroniser mon agenda'), onSelect: () => setSyncOpen(true), group: 'setting' },
        ]}
      />

      <div className="flex flex-wrap items-center gap-2">
        <div className="flex items-center gap-1">
          <Button size="sm" variant="ghost" aria-label={mode === 'week' ? tr('Semaine précédente') : tr('Mois précédent')} onClick={() => setAnchor(shift(mode, anchor, -1))}>
            ‹
          </Button>
          <Button size="sm" variant="secondary" onClick={() => setAnchor(today)}>{tr('Aujourd’hui')}</Button>
          <Button size="sm" variant="ghost" aria-label={mode === 'week' ? tr('Semaine suivante') : tr('Mois suivant')} onClick={() => setAnchor(shift(mode, anchor, 1))}>
            ›
          </Button>
        </div>
        <h2 className="m-0 flex-1 whitespace-nowrap text-[length:var(--sl-panel-title)] font-display-style first-letter:uppercase" aria-live="polite">
          {rangeTitle(mode, anchor)}
        </h2>
        <Segmented
          label={tr('Affichage')}
          value={mode}
          onChange={setMode}
          options={[
            ['week', tr('Semaine')],
            ['month', tr('Mois')],
          ]}
        />
      </div>

      <div className="flex flex-wrap items-center gap-2">
        <Segmented label={tr('Contenu')} value={scope} onChange={setScope} options={(['mine', 'projects', 'all'] as const).map((s) => [s, SCOPE_LABEL[s]] as const)} />
        <div role="group" aria-label={tr('Type d’événement')} className="sl-wrap flex flex-wrap gap-1.5">
          {(Object.keys(FAMILY_LABEL) as AgendaFamily[])
            .filter((f) => present.has(f) || families.has(f))
            .map((f) => (
              <ToggleButton
                key={f}
                pressed={families.has(f)}
                onPressedChange={() => toggle(f)}
                className="text-[length:var(--sl-text-small)]"
              >
                <span aria-hidden="true">{MARK[f]} </span>
                {FAMILY_LABEL[f]}
              </ToggleButton>
            ))}
        </div>
      </div>

      <QueryState query={query} shape={mobile ? 'list' : 'table'} fallback={tr('L’agenda ne s’est pas chargé.')}>
        {() => (mobile ? <DayList days={r.days} groups={groups} today={today} /> : <Grid mode={mode} days={r.days} groups={groups} today={today} month={anchor.slice(0, 7)} />)}
      </QueryState>

      <CalendarSync open={syncOpen} onOpenChange={setSyncOpen} />
      <AwayDialog open={awayOpen} onOpenChange={setAwayOpen} />
    </div>
  )
}

/** Déclarer sa propre absence depuis l'Agenda (E8), sans passer par la fiche d'équipe. */
function AwayDialog({ open, onOpenChange }: { open: boolean; onOpenChange: (open: boolean) => void }) {
  const qc = useQueryClient()
  const empty = { start_date: '', end_date: '', half_day: false }
  const [form, setForm] = useState(empty)
  const save = async () => {
    await api.teams.addAbsence({ ...form, end_date: form.half_day ? form.start_date : form.end_date || form.start_date })
    setForm(empty)
    qc.invalidateQueries({ queryKey: ['agenda'] })
    qc.invalidateQueries({ queryKey: ['my-load'] })
    qc.invalidateQueries({ queryKey: ['team'] })
    toast.success(tr('Absence enregistrée'))
  }
  const check = (): Issue[] => {
    const issues: Issue[] = []
    if (!form.start_date) issues.push({ field: 'start_date', text: tr('Le premier jour d’absence est à renseigner') })
    else if (!form.half_day && form.end_date && form.end_date < form.start_date) issues.push({ field: 'end_date', text: tr('Le dernier jour ne peut pas précéder le premier') })
    return issues
  }
  const field = 'min-h-[var(--sl-control-h)] rounded-ui-sm border border-line bg-surface px-2 text-ink'
  return (
    <FormShell
      variant="center"
      open={open}
      onClose={() => onOpenChange(false)}
      title={tr('Déclarer une absence')}
      description={tr('Une absence ne porte aucun motif ; elle réduit votre capacité dans le plan de charge et dans Arbitrage.')}
      validate={check}
      onSubmit={save}
      submitLabel={tr('Déclarer l’absence')}
    >
      <Field name="start_date" label={tr('Du')} required>
        {(id, hint, invalid) => (
          <DayInput id={id} aria-describedby={hint} aria-invalid={invalid} className={field} value={form.start_date} onChange={(e) => setForm({ ...form, start_date: e.target.value })} />
        )}
      </Field>
      {!form.half_day && (
        <Field name="end_date" label={tr('Au')}>
          {(id, hint, invalid) => (
            <DayInput id={id} aria-describedby={hint} aria-invalid={invalid} className={field} min={form.start_date} value={form.end_date} onChange={(e) => setForm({ ...form, end_date: e.target.value })} />
          )}
        </Field>
      )}
      <Checkbox name="half_day" label={tr('Demi-journée')} checked={form.half_day} onChange={(half_day) => setForm({ ...form, half_day })} />
    </FormShell>
  )
}

function EventLink({ e, compact = false }: { e: AgendaEvent; compact?: boolean }) {
  const family = familyOf(e.kind)
  const time = timeOf(e)
  const ics = icsUrl(e)
  return (
    <div className={cn('group flex min-w-0 items-start gap-1 border-l-4 hover:bg-sunken', compact ? 'rounded-ui-sm bg-sunken/60' : 'border-b border-b-line', TONE[family], e.done && 'bg-sunken')}>
      <a href={e.link ?? '#/agenda'} className="flex min-w-0 flex-1 flex-col px-2 py-1 text-ink no-underline" title={[e.title, e.project, e.location].filter(Boolean).join(' · ')}>
        <span className={cn('flex min-w-0 items-center gap-1.5', compact && 'text-[length:var(--sl-text-min)]')}>
          {time && <span className="shrink-0 font-data text-muted">{time}</span>}
          <span className={cn('truncate font-medium', e.done && 'line-through decoration-muted')} title={e.title}><CodeMark code={e.code} />{e.title}</span>
          {e.done && <Badge className="shrink-0">{tr('Terminé')}</Badge>}
          {e.protected && !compact && <Badge tone="swell">{tr('Protégé')}</Badge>}
        </span>
        {!compact && (e.project || e.location) && (
          <span className="truncate text-[length:var(--sl-text-small)] text-muted">{[e.project && coded({ code: e.project_code, name: e.project }), e.location].filter(Boolean).join(' · ')}</span>
        )}
        {/* Dans la grille du mois aussi, le projet : « Début · Sprint 4 » et « Fin · Sprint 2 »
            peuvent être de projets différents (N23) */}
        {compact && e.project && <span className="truncate text-[length:var(--sl-text-min)] text-muted"><CodeMark code={e.project_code} />{e.project}</span>}
      </a>
      {ics && !compact && (
        <a href={ics} download className="shrink-0 self-center px-2 text-[length:var(--sl-text-min)] text-muted hover:text-ink" aria-label={tr('.ics : ajouter « {title} » à mon agenda', { title: e.title })} title={tr('Ajouter à mon agenda (.ics)')}>{tr('.ics')}</a>
      )}
    </div>
  )
}

function Grid({ mode, days, groups, today, month }: { mode: AgendaMode; days: string[]; groups: Map<string, AgendaEvent[]>; today: string; month: string }) {
  const MAX = mode === 'month' ? 3 : 50
  return (
    <Card className="overflow-hidden">
      <div className="grid grid-cols-7 border-b border-line text-[length:var(--sl-text-min)] text-muted" aria-hidden="true">
        {WEEKDAYS.map((w) => (
          <div key={w} className="px-2 py-1.5">
            {w}
          </div>
        ))}
      </div>
      <ol className="m-0 grid list-none grid-cols-7 p-0">
        {days.map((d) => {
          const list = groups.get(d) ?? []
          const outside = mode === 'month' && d.slice(0, 7) !== month
          return (
            <li key={d} aria-label={[tr('{dayTitle} : {length} événement{v}', { dayTitle: dayTitle(d), length: list.length, v: list.length > 1 ? 's' : '' }), holidayOf(d)].filter(Boolean).join(' · ')} className={cn('flex min-w-0 flex-col gap-1 border-r border-b border-line p-1.5 [&:nth-child(7n)]:border-r-0', mode === 'month' ? 'min-h-28' : 'min-h-72', (outside || holidayOf(d)) && 'bg-sunken/40')}>
              <span className="flex min-w-0 items-center gap-1">
                <span className={cn('shrink-0 rounded-full px-1.5 font-data text-[length:var(--sl-text-min)]', d === today ? 'bg-accent font-semibold text-accent-ink' : outside ? 'text-muted' : 'text-ink')}>{Number(d.slice(8))}</span>
                {/* Jour férié (N23) : la capacité le retire, l'Agenda le dit */}
                {holidayOf(d) && <span className="truncate text-[length:var(--sl-text-min)] text-muted" title={tr('Jour férié : {name}', { name: holidayOf(d) ?? '' })}>{holidayOf(d)}</span>}
              </span>
              {list.slice(0, MAX).map((e) => (
                <EventLink key={e.uid} e={e} compact={mode === 'month'} />
              ))}
              {list.length > MAX && <span className="px-1 text-[length:var(--sl-text-min)] text-muted">{tr('+ {v} autre{v2}', { v: list.length - MAX, v2: list.length - MAX > 1 ? 's' : '' })}</span>}
            </li>
          )
        })}
      </ol>
    </Card>
  )
}

function DayList({ days, groups, today }: { days: string[]; groups: Map<string, AgendaEvent[]>; today: string }) {
  // Un jour férié se montre même sans événement (N23)
  const filled = days.filter((d) => groups.has(d) || holidayOf(d))
  if (!filled.length) return <p className="m-0 text-muted">{tr('Rien sur cette période.')}</p>
  return (
    <ol className="m-0 flex list-none flex-col gap-4 p-0">
      {filled.map((d) => (
        <li key={d} className="flex flex-col gap-1.5">
          <h3 className={cn('m-0 text-[length:var(--sl-text)] font-semibold first-letter:uppercase', d === today ? 'text-accent' : 'text-ink')}>
            {dayTitle(d)}
            {d === today && <span className="font-normal text-muted">{tr('· aujourd’hui')}</span>}
            {holidayOf(d) && <span className="font-normal text-muted">{' '}{tr('· férié : {name}', { name: holidayOf(d) ?? '' })}</span>}
          </h3>
          {(groups.get(d) ?? []).map((e) => (
            <EventLink key={e.uid} e={e} />
          ))}
        </li>
      ))}
    </ol>
  )
}
