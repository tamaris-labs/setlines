import type { ArbitrationItem, WeekOut, WorkItem } from '../../api'
import { cn } from '../../lib/cn'
import { tr } from '../../lib/i18n'
import { weekCards, type WeekCard } from '../../lib/mobileWeek'
import { Button } from '../../components/ui/Button'
import { CodeMark } from '../../components/ui/CodeMark'

const TONE = { rough: 'text-rough', swell: 'text-swell', calm: 'text-calm' } as const

/** Une carte : un chiffre, une phrase, trois lignes au plus, et un geste. */
function Card({ card, children }: { card: WeekCard; children?: React.ReactNode }) {
  return (
    <section aria-labelledby={`semaine-${card.key}`} className="flex flex-col gap-2 border-b border-line py-3 first:border-t">
      <div className="flex items-baseline justify-between gap-3">
        <h2 id={`semaine-${card.key}`} className="m-0 text-[length:var(--sl-card-title)] font-display-style">{card.title}</h2>
        <span className={cn('font-data text-[length:var(--sl-metric-value)] leading-none', card.count ? (card.tone ? TONE[card.tone] : 'text-ink') : 'text-muted')}>{card.count}</span>
      </div>
      <p className="m-0 text-muted">{card.summary}</p>
      {card.items.length > 0 && (
        <ul className="m-0 flex list-none flex-col p-0">
          {card.items.map((i) => {
            const body = (
              <>
                <span className={cn('font-semibold [overflow-wrap:anywhere]', i.tone && TONE[i.tone])}><CodeMark code={i.code} />{i.label}</span>
                {i.hint && <span className="text-[length:var(--sl-text-small)] text-muted">{i.hint}</span>}
              </>
            )
            return (
              <li key={i.key} className="border-t border-line first:border-t-0">
                {i.href ? (
                  <a href={i.href} className="flex min-h-[var(--sl-row-touch)] flex-col justify-center py-1.5 text-ink no-underline">{body}</a>
                ) : (
                  <div className="flex min-h-[var(--sl-row-touch)] flex-col justify-center py-1.5">{body}</div>
                )}
              </li>
            )
          })}
        </ul>
      )}
      {children}
    </section>
  )
}

/**
 * « Ma semaine » au téléphone, en trois gestes (0.3.1, C2) : voir ce qui a changé, décider, faire.
 * Trois cartes l'une sous l'autre, un seul bouton plein (« Décider ») ; le détail reste dessous,
 * replié, comme avant. Absent à l'ordinateur.
 */
export function MobileWeek({
  week,
  arbitrations,
  todo,
  onDecide,
}: {
  week: WeekOut | null | undefined
  arbitrations: ArbitrationItem[]
  todo: WorkItem[]
  onDecide: (item: ArbitrationItem) => void
}) {
  const [changed, decide, doing] = weekCards({ week, arbitrations, todo })
  return (
    <div aria-label={tr('Ma semaine')} role="region" className="flex flex-col lg:hidden">
      <Card card={changed}>
        {week && changed.count > 0 && <a href="#/perimetre" className="sl-link min-h-[var(--sl-target-min)] font-semibold">{tr('Voir mon périmètre')}</a>}
      </Card>
      <Card card={decide}>
        {arbitrations.length > 0 && (
          <Button className="h-12 w-full justify-center" onClick={() => onDecide(arbitrations[0])}>{tr('Décider de l’arbitrage')}</Button>
        )}
      </Card>
      <Card card={doing} />
    </div>
  )
}
