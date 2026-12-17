import { WeatherIcon } from '../../components/WeatherIcon'
import { CodeMark } from '../../components/ui/CodeMark'
import { tr } from '../../lib/i18n'
import { approxDate, confidenceLabel, sectionLabel, shortAmount, type Section } from '../../lib/plan'
import { yearBlocks } from '../../lib/planYears'

/**
 * Plan pluriannuel au téléphone (0.3.1, lot 3) : un bloc par exercice, une ligne par projet
 * (nom, dates à l'approximation du plan, montant, confiance). La frise reste à l'ordinateur.
 */
export function PlanYears({ list, today, sector }: { list: Section[]; today: string; sector: 'public' | 'private' }) {
  const blocks = yearBlocks(list)
  if (!blocks.length) return null
  return (
    <div className="flex flex-col gap-4 sm:hidden">
      {blocks.map((b) => (
        <section key={b.year ?? 'sans-date'} aria-labelledby={`exercice-${b.year ?? 'sans-date'}`} className="flex flex-col">
          <h2 id={`exercice-${b.year ?? 'sans-date'}`} className="m-0 border-t-2 border-line-strong pt-2 pb-1 text-[length:var(--sl-group-title)] font-display-style">
            {b.year ?? tr('Dates à fixer')}
          </h2>
          <ul className="m-0 flex list-none flex-col p-0">
            {b.rows.map(({ row, section }) => {
              const body = (
                <>
                  {row.weather ? <WeatherIcon weather={row.weather} size={18} /> : <span aria-hidden="true" className="w-[18px]" />}
                  <span className="flex min-w-0 flex-1 flex-col">
                    <span className="font-semibold [overflow-wrap:anywhere]"><CodeMark code={row.code} />{row.name}</span>
                    <span className="text-[length:var(--sl-text-small)] text-muted">
                      {[
                        row.start && row.end ? `${approxDate(row.start, today)} → ${approxDate(row.end, today)}` : tr('dates à fixer'),
                        confidenceLabel[row.confidence],
                        sectionLabel(section, sector),
                      ].join(' · ')}
                    </span>
                  </span>
                  {row.total !== null && row.total !== undefined && row.total > 0 && <span className="shrink-0 font-data">{shortAmount(row.total)}</span>}
                </>
              )
              return (
                <li key={row.id} className="border-t border-line">
                  {row.href ? (
                    <a href={row.href} className="flex min-h-[var(--sl-row-touch)] items-center gap-3 py-1.5 text-ink no-underline">{body}</a>
                  ) : (
                    <div className="flex min-h-[var(--sl-row-touch)] items-center gap-3 py-1.5 text-muted">{body}</div>
                  )}
                </li>
              )
            })}
          </ul>
        </section>
      ))}
    </div>
  )
}
