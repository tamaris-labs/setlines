/**
 * Gantt multi-projets (0.4.1, plan § 4, lot 3), en lecture : plusieurs projets sur un seul
 * planning, avec les liens fin → début entre projets. Le serveur ne renvoie que ce que la personne
 * lit, dans une fenêtre de dates : phases et jalons de tous, tâches des seuls projets dépliés.
 * Défilement virtualisé : seules les lignes visibles sont rendues. Un appui ouvre le Gantt du
 * projet, où l'on modifie. Au téléphone : une liste par projet puis par phase.
 */
import { useQuery } from '@tanstack/react-query'
import { useMemo, useState } from 'react'
import { IconChevronDown, IconChevronRight } from '@tabler/icons-react'

import { api, ApiError } from '../../api'
import { planningApi, type MultiPlan } from '../../api/planning'
import { WeatherIcon, weatherLabel } from '../../components/WeatherIcon'
import { Button } from '../../components/ui/Button'
import { CodedName } from '../../components/ui/CodeMark'
import { Combobox } from '../../components/ui/Combobox'
import { useMobile } from '../../lib/breakpoint'
import { cn } from '../../lib/cn'
import { day, localToday, pct } from '../../lib/format'
import { monthsShort, tr } from '../../lib/i18n'
import { linkPaths, multiRows, scopeOptions, scopeParams, visibleSlice, waitsFor, windowAround, type MultiRow } from '../../lib/multiPlan'
import { monthLabels, monthTicks, placeOn } from '../../lib/programmeTimeline'
import { planPath } from '../../lib/router'
import { cardBox } from '../../components/ui/Card'

const ROW = 36
const VIEWPORT = 540
const NAME_W = 'grid-cols-[minmax(10rem,18rem)_minmax(0,1fr)]'

export function useMultiPlan(steps: number, open: string[], enabled = true, scope = '') {
  const range = windowAround(localToday(), steps)
  return useQuery({
    queryKey: ['planning-multi', range.start, open, scope],
    queryFn: () => planningApi.multi({ ...range, ...scopeParams(scope), open }),
    enabled,
    placeholderData: (previous) => previous,
  })
}

function Bar({ row, range }: { row: MultiRow; range: { start: string; end: string } }) {
  const from = row.start ? placeOn(range, row.start) : null
  const to = row.end ? placeOn(range, row.end, true) : null
  const weather = row.project?.weather
  const color = row.kind === 'project' && weather ? `var(--sl-${weather})` : row.kind === 'phase' ? 'var(--sl-muted)' : 'var(--sl-accent)'
  const title = `${row.name} : ${day(row.start)} → ${day(row.end)}${weather && row.kind === 'project' ? `, ${weatherLabel[weather]}` : ''}, ${pct(row.progress)}`
  return (
    <div className="relative h-full">
      {row.kind !== 'milestone' && from !== null && to !== null && (
        <span
          role="img"
          aria-label={title}
          title={title}
          className={cn('absolute top-1/2 -translate-y-1/2 rounded-full opacity-85', row.kind === 'project' ? 'h-3' : 'h-2')}
          style={{ left: `${from}%`, width: `${Math.max(to - from, 0.4)}%`, background: color }}
        />
      )}
      {row.milestones.map((m) => {
        const label = `${m.name} : ${day(m.start_date)}${m.done ? tr(', atteint') : ''}`
        return (
          <span
            key={m.id}
            role="img"
            aria-label={label}
            title={label}
            className={cn('absolute top-1/2 h-3 w-3 -translate-x-1/2 -translate-y-1/2 rotate-45 border-2', m.done ? 'border-surface bg-accent' : 'border-ink bg-surface')}
            style={{ left: `${placeOn(range, m.start_date)}%` }}
          />
        )
      })}
    </div>
  )
}

function Desktop({ data, expanded, toggle }: { data: MultiPlan; expanded: Set<string>; toggle: (id: string) => void }) {
  const rows = useMemo(() => multiRows(data, expanded), [data, expanded])
  const range = { start: data.start, end: data.end }
  const [top, setTop] = useState(0)
  const [first, last] = visibleSlice(rows.length, top, VIEWPORT, ROW)
  const paths = linkPaths(rows, data.links, (iso, end) => placeOn(range, iso, end))
  const months = monthsShort()
  const height = Math.min(VIEWPORT, rows.length * ROW)
  return (
    <div role="region" tabIndex={0} aria-label={tr('Gantt multi-projets, défilant')} className={`overflow-x-auto ${cardBox}`}>
      <div className="min-w-[760px]">
        <div className={`grid ${NAME_W} border-b border-line px-3 py-1 [scrollbar-gutter:stable] overflow-hidden text-[length:var(--sl-text-min)] text-muted`}>
          <span>{tr('{n} projets', { n: data.projects.length })}</span>
          <div className="relative h-5">
            {monthLabels(monthTicks(range)).map((t) => (
              <span key={t.iso} className="absolute h-full border-l border-line pl-1 whitespace-nowrap" style={{ left: `${t.at}%` }}>
                {t.month >= 0 && t.at < 94 && months.at(t.month)}
                {t.month >= 0 && t.at < 94 && t.year !== null && ` ${t.year}`}
              </span>
            ))}
          </div>
        </div>
        <div className="relative overflow-y-auto [scrollbar-gutter:stable]" style={{ height }} onScroll={(e) => setTop(e.currentTarget.scrollTop)}>
          <ul aria-label={tr('Projets et phases')} className="relative m-0 list-none p-0" style={{ height: rows.length * ROW }}>
            {rows.slice(first, last).map((row, k) => {
              const i = first + k
              return (
                <li key={row.key} className={`absolute inset-x-0 grid ${NAME_W} items-center border-b border-line px-3`} style={{ top: i * ROW, height: ROW }}>
                  <span className="flex min-w-0 items-center gap-1" style={{ paddingLeft: `${row.depth * 0.9}rem` }}>
                    {row.kind === 'project' && row.project?.has_plan ? (
                      <button
                        type="button"
                        aria-expanded={expanded.has(row.id)}
                        aria-label={expanded.has(row.id) ? tr('Replier {name}', { name: row.name }) : tr('Déplier {name}', { name: row.name })}
                        className="flex h-7 w-7 shrink-0 items-center justify-center rounded-ui-sm border-0 bg-transparent text-muted hover:bg-sunken"
                        onClick={() => toggle(row.id)}
                      >
                        {expanded.has(row.id) ? <IconChevronDown size={16} aria-hidden="true" /> : <IconChevronRight size={16} aria-hidden="true" />}
                      </button>
                    ) : (
                      <span className="w-7 shrink-0" />
                    )}
                    {row.kind === 'project' ? (
                      <a href={planPath(row.id)} className="min-w-0 truncate font-medium text-ink no-underline hover:text-accent" title={tr('Ouvrir le planning de {name}', { name: row.name })}>
                        <CodedName code={row.code} name={row.name} fixed />
                        {/* Les liens ne sont qu'un tracé : leur texte pour les lecteurs d'écran */}
                        {waitsFor(data, row.id).length > 0 && <span className="sr-only">{`, ${tr('Attend la fin de : {names}', { names: waitsFor(data, row.id).join(', ') })}`}</span>}
                      </a>
                    ) : (
                      <a href={`${planPath(row.projectId)}?tache=${row.id}`} className={cn('min-w-0 truncate no-underline hover:text-accent', row.kind === 'phase' ? 'text-ink' : 'text-muted')}>
                        <CodedName code={row.code} name={row.name} fixed />
                      </a>
                    )}
                  </span>
                  <Bar row={row} range={range} />
                </li>
              )
            })}
          </ul>
          {paths.length > 0 && (
            // Même grille que les lignes : le tracé occupe exactement la colonne du temps
            <div aria-hidden="true" className={`pointer-events-none absolute inset-x-0 top-0 grid ${NAME_W} px-3`} style={{ height: rows.length * ROW }}>
              <span />
              <svg className="w-full overflow-visible" style={{ height: rows.length * ROW }} viewBox={`0 0 100 ${rows.length * ROW}`} preserveAspectRatio="none">
              {paths.map((p) => {
                const y1 = p.fromRow * ROW + ROW / 2
                const y2 = p.toRow * ROW + ROW / 2
                const mid = Math.max(p.fromAt, Math.min(p.toAt, p.fromAt + 1))
                return <path key={p.key} d={`M ${p.fromAt} ${y1} H ${mid} V ${y2} H ${p.toAt}`} fill="none" stroke="var(--sl-muted)" strokeWidth={1.5} strokeDasharray="4 3" vectorEffect="non-scaling-stroke" />
              })}
              </svg>
            </div>
          )}
        </div>
      </div>
    </div>
  )
}

/** Téléphone : une liste par projet puis par phase, en lecture ; un appui ouvre le planning. */
function Phone({ data }: { data: MultiPlan }) {
  const rows = useMemo(() => multiRows(data, new Set(data.projects.map((p) => p.id))), [data])
  const waits = (id: string) => waitsFor(data, id)
  return (
    <ul className="m-0 flex list-none flex-col gap-3 p-0">
      {rows
        .filter((r) => r.kind === 'project')
        .map((p) => (
          <li key={p.key} className={cardBox}>
            <a href={planPath(p.id)} className="flex min-h-[var(--sl-target-min)] flex-col justify-center px-4 py-2 text-ink no-underline">
              <span className="flex min-w-0 items-center gap-2 font-medium">
                {p.project?.weather && <WeatherIcon weather={p.project.weather} size={18} />}
                <CodedName code={p.code} name={p.name} lines={2} />
              </span>
              <span className="text-[length:var(--sl-text-small)] text-muted">
                {day(p.start)} → {day(p.end)} · {pct(p.progress)}
                {p.project?.weather ? ` · ${weatherLabel[p.project.weather]}` : ''}
              </span>
              {waits(p.id).length > 0 && <span className="text-[length:var(--sl-text-small)] text-muted">{tr('Attend la fin de : {names}', { names: waits(p.id).join(', ') })}</span>}
            </a>
            <ul className="m-0 list-none border-t border-line p-0">
              {rows
                .filter((r) => r.projectId === p.id && r.kind === 'phase')
                .map((ph) => (
                  <li key={ph.key} className="border-b border-line last:border-b-0">
                    <a href={`${planPath(p.id)}?tache=${ph.id}`} className="flex min-h-[var(--sl-target-min)] items-center justify-between gap-2 px-4 py-1 text-ink no-underline">
                      <CodedName code={ph.code} name={ph.name} lines={2} />
                      <span className="shrink-0 text-[length:var(--sl-text-small)] text-muted">
                        {day(ph.start)} → {day(ph.end)}
                      </span>
                    </a>
                  </li>
                ))}
            </ul>
          </li>
        ))}
    </ul>
  )
}

/** La vue entière : périmètre (programme, portefeuille), fenêtre de dates, projets repliés ou dépliés. */
export function MultiPlanning({ initialScope = '' }: { initialScope?: string }) {
  const mobile = useMobile()
  const [steps, setSteps] = useState(0)
  const [scope, setScope] = useState(initialScope)
  const projects = useQuery({ queryKey: ['projects'], queryFn: api.projects })
  const scopes = useMemo(() => scopeOptions(projects.data ?? []), [projects.data])
  const [expanded, setExpanded] = useState<Set<string>>(new Set())
  // Au téléphone, les phases de chaque projet suffisent : aucune tâche n'est lue
  const query = useMultiPlan(steps, mobile ? [] : [...expanded].sort(), true, scope)
  const toggle = (id: string) =>
    setExpanded((was) => {
      const next = new Set(was)
      if (next.has(id)) next.delete(id)
      else next.add(id)
      return next
    })
  const data = query.data
  return (
    <div className="flex min-w-0 flex-col gap-3">
      {scopes.length > 1 && (
        <div className="flex min-w-0 max-w-full flex-wrap items-center gap-2">
          <span className="text-muted">{tr('Projets montrés')}</span>
          <span className="w-full min-w-0 sm:w-80">
            <Combobox aria-label={tr('Projets montrés')} value={scope} onChange={setScope} options={scopes} recentKey="multi-scope" />
          </span>
        </div>
      )}
      <div role="group" aria-label={tr('Période affichée')} className="flex flex-wrap items-center gap-2">
        <Button size="sm" variant="secondary" onClick={() => setSteps((s) => s - 1)}>{tr('Six mois plus tôt')}</Button>
        <Button size="sm" variant="secondary" disabled={steps === 0} onClick={() => setSteps(0)}>{tr('Aujourd’hui')}</Button>
        <Button size="sm" variant="secondary" onClick={() => setSteps((s) => s + 1)}>{tr('Six mois plus tard')}</Button>
        {data && (
          <span className="text-[length:var(--sl-text-small)] text-muted">
            {tr('Du {start} au {end}, en lecture : un appui ouvre le planning du projet.', { start: day(data.start), end: day(data.end) })}
          </span>
        )}
      </div>
      {query.isPending && <p className="m-0 text-muted">{tr('Chargement…')}</p>}
      {/* Un programme invisible répond comme un identifiant inconnu : « Programme introuvable » (0.5.0) */}
      {query.isError && query.error instanceof ApiError && query.error.status === 404 && <p className="m-0 text-muted">{tr('Programme introuvable.')}</p>}
      {query.isError && !(query.error instanceof ApiError && query.error.status === 404) && (
        <p className="m-0 flex flex-wrap items-center gap-2 text-rough">
          {(query.error as Error).message}
          <Button size="sm" variant="secondary" onClick={() => void query.refetch()}>{tr('Réessayer')}</Button>
        </p>
      )}
      {data && data.projects.length === 0 && (
        <p className="m-0 flex flex-wrap items-center gap-2 text-muted">
          {tr('Aucun projet dans cette période.')}
          {steps !== 0 && <Button size="sm" variant="secondary" onClick={() => setSteps(0)}>{tr('Revenir à aujourd’hui')}</Button>}
        </p>
      )}
      {data && data.projects.length > 0 && (mobile ? <Phone data={data} /> : <Desktop data={data} expanded={expanded} toggle={toggle} />)}
    </div>
  )
}
