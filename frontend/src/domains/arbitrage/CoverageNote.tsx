import type { PeakCoverage } from '../../api'
import { cn } from '../../lib/cn'
import { coverageRows, partialText } from '../../lib/coverage'
import { euros } from '../../lib/format'
import { tr } from '../../lib/i18n'

/**
 * « Sur quoi reposent ces chiffres » (0.5.2, lot 2) : une ligne, ouverte au clic ; sous le seuil,
 * l'option est marquée « Chiffres partiels » et dit ce qui manque.
 */
export function CoverageNote({ coverage: c }: { coverage: PeakCoverage | undefined }) {
  if (!c) return null
  const partial = partialText(c)
  const extras = c.extras ?? []
  return (
    <div className="flex flex-col gap-2">
      {partial && (
        <p className="m-0 rounded-ui-sm bg-swell/10 px-3 py-2">
          <strong className="block">{tr('Chiffres partiels')}</strong>
          {partial}
        </p>
      )}
      <details className="[&[open]>summary]:mb-1">
        <summary className="cursor-pointer text-[length:var(--sl-text-small)] text-accent">{tr('Sur quoi reposent ces chiffres')}</summary>
        <dl className="m-0 grid grid-cols-[1fr_auto] gap-x-4 gap-y-1 text-[length:var(--sl-text-small)]">
          {coverageRows(c).map((r) => (
            <div key={r.label} className="contents">
              <dt className="text-muted">{r.label}</dt>
              <dd className={cn('m-0 text-right font-data', r.low && 'text-swell')}>{r.value}</dd>
            </div>
          ))}
          {extras.map((e) => (
            <div key={e.name} className="contents">
              <dt className="text-muted">{tr('Demande simulée « {name} »', { name: e.name })}</dt>
              <dd className="m-0 text-right">{e.budgeted ? (e.budget !== null ? tr('budget estimé, {amount}', { amount: euros(e.budget) }) : tr('budget estimé')) : tr('sans montant')}</dd>
            </div>
          ))}
        </dl>
      </details>
    </div>
  )
}
