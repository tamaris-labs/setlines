/** Frise d'un programme (0.1.16, #381) : une barre par sous-projet lisible, couleur de sa météo,
 * trait de sa référence figée, losanges de ses jalons protégés ; clic → son planning. */
import { useQuery } from '@tanstack/react-query'

import { api } from '../../api'
import { weatherLabel } from '../../components/WeatherIcon'
import { Card, CardHeader } from '../../components/ui/Card'
import { day, pct } from '../../lib/format'
import { monthsShort, tr } from '../../lib/i18n'
import { monthLabels, monthTicks, placeOn, timelineRange, type TimelineRow } from '../../lib/programmeTimeline'
import { planPath } from '../../lib/router'
import { CodeMark } from '../../components/ui/CodeMark'

const NAME_W = 'grid-cols-[minmax(8rem,14rem)_minmax(0,1fr)]'

function Bar({ row, range }: { row: TimelineRow; range: { start: string; end: string } }) {
  const from = row.start_date ? placeOn(range, row.start_date) : null
  const to = row.end_date ? placeOn(range, row.end_date, true) : null
  const refFrom = row.ref_start ? placeOn(range, row.ref_start) : null
  const refTo = row.ref_end ? placeOn(range, row.ref_end, true) : null
  const color = row.weather ? `var(--sl-${row.weather})` : 'var(--sl-line)'
  const title = `${row.name} : ${day(row.start_date)} → ${day(row.end_date)}${row.weather ? `, ${weatherLabel[row.weather]}` : ''}, ${pct(row.progress)}`
  return (
    <div className="relative h-8">
      {refFrom !== null && refTo !== null && (
        <span
          className="absolute top-[1.4rem] h-0 border-t-2 border-dashed border-muted"
          style={{ left: `${refFrom}%`, width: `${Math.max(refTo - refFrom, 0.5)}%` }}
          title={tr('Référence : {start} → {end}', { start: day(row.ref_start), end: day(row.ref_end) })}
        />
      )}
      {from !== null && to !== null && (
        <a
          href={planPath(row.id)}
          title={title}
          aria-label={title}
          className="absolute top-2 h-3 rounded-full opacity-85 hover:opacity-100"
          style={{ left: `${from}%`, width: `${Math.max(to - from, 0.5)}%`, background: color }}
        />
      )}
      {row.milestones.map((m) => {
        const tone = m.done ? 'bg-calm' : m.late ? 'bg-rough' : 'bg-ink'
        const label = `${m.name} : ${day(m.date)}${m.done ? tr(', atteint') : m.late ? tr(', menacé') : ''}`
        return (
          <span
            key={`${m.name}-${m.date}`}
            role="img"
            aria-label={label}
            title={label}
            className={`absolute top-1.5 h-3 w-3 -translate-x-1/2 rotate-45 border-2 border-surface ${tone}`}
            style={{ left: `${placeOn(range, m.date)}%` }}
          />
        )
      })}
    </div>
  )
}

export function ProgrammeTimeline({ id }: { id: string }) {
  const query = useQuery({ queryKey: ['programme-timeline', id], queryFn: () => api.project.timeline(id) })
  const data = query.data
  if (!data || (data.rows.length === 0 && data.hidden === 0)) return null
  const range = timelineRange(data.rows)
  const months = monthsShort()
  return (
    <Card className="overflow-hidden">
      <CardHeader
        title={tr('Sous-projets')}
        subtitle={tr('Une barre par sous-projet, couleur de sa météo ; pointillés : sa référence ; losanges : ses dates protégées (rouge : menacée).')}
      />
      {range && (
        <div role="region" tabIndex={0} aria-label={tr('Frise des sous-projets, défilante')} className="overflow-x-auto px-5 py-3">
          <div className="min-w-[640px]">
            <div className={`grid ${NAME_W} pb-1 text-[length:var(--sl-text-min)] text-muted`}>
              <span />
              <div className="relative h-5">
                {monthLabels(monthTicks(range)).map((t) => (
                  <span key={t.iso} className="absolute h-full border-l border-line pl-1 whitespace-nowrap" style={{ left: `${t.at}%` }}>
                    {t.month >= 0 && t.at < 92 && months.at(t.month)}
                    {t.month >= 0 && t.at < 92 && t.year !== null && ` ${t.year}`}
                  </span>
                ))}
              </div>
            </div>
            {data.rows.map((row) => (
              <div key={row.id} className={`grid ${NAME_W} items-center`}>
                <a href={planPath(row.id)} className="truncate pr-3 text-ink no-underline hover:text-accent">
                  <CodeMark code={row.code} />{row.name}
                </a>
                <Bar row={row} range={range} />
              </div>
            ))}
          </div>
        </div>
      )}
      {data.hidden > 0 && (
        <p className="m-0 border-t border-line px-5 py-2 text-muted">
          {data.hidden > 1 ? tr('{n} sous-projets confidentiels non affichés', { n: data.hidden }) : tr('1 sous-projet confidentiel non affiché')}
        </p>
      )}
    </Card>
  )
}
