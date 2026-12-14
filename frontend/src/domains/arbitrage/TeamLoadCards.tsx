import type { PeakView } from '../../api'
import { cn } from '../../lib/cn'
import { loadTone } from '../../lib/peak'
import { percentText, tr } from '../../lib/i18n'

/** Mois montrés au téléphone : six, de quoi lire le semestre sans défiler. */
const CARD_MONTHS = 6

/** Une équipe sur ses six premiers mois : pourcentages de la capacité nette, ton de la mer. */
function teamMonths(team: PeakView['teams'][number], months: string[], count = CARD_MONTHS) {
  return months.slice(0, count).map((month, i) => {
    const load = team.load[i] ?? 0
    const capacity = team.months_capacity?.[i] ?? team.capacity
    return { month, load, capacity, percent: Math.round((load / (capacity || 1)) * 100), tone: loadTone(load, capacity) }
  })
}

/**
 * Charge après arbitrage au téléphone (0.3.1, lot 3) : une carte par équipe, six mois en grille de
 * trois, plutôt qu'un tableau de 12 colonnes qui défile. Les mêmes tons que la carte de l'ordinateur.
 */
export function TeamLoadCards({
  teams,
  months,
  label,
  conflicts,
  teamHref,
  onAdjust,
}: {
  teams: PeakView['teams']
  months: string[]
  label: (month: string) => string
  /** Cases équipe × mois en conflit sur une date protégée (« équipe|aaaa-mm ») */
  conflicts: Set<string>
  teamHref?: (team: PeakView['teams'][number]) => string | null
  /** Ajuster la capacité d'un mois (pilotes) ; absent : lecture seule */
  onAdjust?: (team: PeakView['teams'][number], month: string, index: number) => void
}) {
  return (
    <ul className="m-0 flex list-none flex-col gap-3 p-4 lg:hidden">
      {teams.map((t) => {
        const href = !t.aggregate ? teamHref?.(t) : null
        const name = t.aggregate ? tr('Autres équipes') : t.name
        return (
          <li key={t.id} className="flex flex-col gap-2 rounded-ui border border-line p-3">
            <div className="flex items-baseline justify-between gap-2">
              {href ? <a href={href} className="font-semibold text-ink">{name}</a> : <span className="font-semibold">{name}</span>}
              <span className="text-[length:var(--sl-text-small)] text-muted">{tr('{round} jours par mois', { round: Math.round(t.capacity) })}</span>
            </div>
            <ul className="m-0 grid list-none grid-cols-3 gap-1.5 p-0">
              {teamMonths(t, months).map((c, i) => {
                const clash = conflicts.has(`${t.name}|${c.month.slice(0, 7)}`)
                const Cell = onAdjust ? 'button' : 'div'
                return (
                  <li key={c.month}>
                    <Cell
                      {...(onAdjust ? { type: 'button' as const, onClick: () => onAdjust(t, c.month, i) } : {})}
                      aria-label={tr('{name}, {month} : {percent}', { name, month: label(c.month), percent: percentText(c.percent) })}
                      className={cn(
                        'flex min-h-11 w-full flex-col items-center justify-center rounded-ui-sm font-data',
                        c.tone === 'empty' && 'bg-sunken/40 text-muted/60',
                        c.tone === 'calm' && 'bg-calm/15 text-ink',
                        c.tone === 'swell' && 'bg-swell/20 text-ink',
                        c.tone === 'rough' && 'bg-rough/25 font-semibold text-ink',
                        clash && 'ring-2 ring-inset ring-rough',
                      )}
                    >
                      {/* Mois en encre sur les teintes houle et grosse mer : le gris y tombait sous 4,5:1 (RGAA 3.2, 0.9.1) */}
                      <span className={cn('text-[length:var(--sl-text-min)]', c.tone === 'swell' || c.tone === 'rough' ? 'text-ink' : 'text-muted')}>{label(c.month)}</span>
                      <span>{c.tone === 'empty' ? '·' : percentText(c.percent)}</span>
                    </Cell>
                  </li>
                )
              })}
            </ul>
          </li>
        )
      })}
    </ul>
  )
}
