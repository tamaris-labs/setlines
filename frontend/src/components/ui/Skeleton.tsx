import type { ReactNode } from 'react'

import { cn } from '../../lib/cn'
import { tr } from '../../lib/i18n'

export type SkeletonShape = 'list' | 'table' | 'metrics' | 'block'

/**
 * Chargement (cahier 0.7, § 7 ; décision 12 du 3 décembre : le squelette à toutes les tailles).
 * Il remplace le contenu sous l'en-tête, jamais l'en-tête : pas de barre de titre fantôme. Quatre
 * formes proches de l'écran attendu : une liste de cartes, un tableau (lignes à `--sl-row-h`, la
 * densité suit), des chiffres clés, un bloc simple (Gantt, Kanban, carte). Aplats aux jetons
 * (`--sl-sunken`, `--sl-line`), respiration lente arrêtée en mouvement réduit (`.sl-skeleton`).
 * Le texte « Chargement… » n'est plus affiché : il reste le nom accessible de la zone.
 */
export function Loading({
  text,
  lines = 5,
  shape = 'list',
  className,
}: {
  /** Nom accessible (texte simple), « Chargement » à défaut */
  text?: ReactNode
  lines?: number
  shape?: SkeletonShape
  className?: string
}) {
  const label = typeof text === 'string' && text ? text.replace(/…$/, '') : tr('Chargement')
  return (
    <div role="status" aria-label={label} aria-busy="true" data-skeleton={shape} className={cn('flex flex-col gap-3', className)}>
      {shape === 'metrics' && (
        <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
          {Array.from({ length: 4 }, (_, i) => (
            <span key={i} className="flex flex-col gap-2">
              <span className="sl-skeleton h-8 w-1/2 rounded-ui-sm" />
              <span className="sl-skeleton h-3 w-3/4 rounded-full" />
            </span>
          ))}
        </div>
      )}
      {shape === 'table' && (
        <div className="flex flex-col">
          <span className="flex h-8 items-center gap-6 border-b border-line">
            <span className="sl-skeleton h-3 w-1/4 rounded-full" />
            <span className="sl-skeleton h-3 w-1/6 rounded-full" />
            <span className="sl-skeleton ml-auto h-3 w-1/12 rounded-full" />
          </span>
          {Array.from({ length: lines }, (_, i) => (
            <span key={i} className="flex h-row items-center gap-6 border-b border-line">
              <span className="sl-skeleton h-3.5 w-1/3 rounded-full" />
              <span className="sl-skeleton h-3 w-1/6 rounded-full" />
              <span className="sl-skeleton ml-auto h-3 w-1/12 rounded-full" />
            </span>
          ))}
        </div>
      )}
      {shape === 'list' &&
        Array.from({ length: lines }, (_, i) => (
          <span key={i} className="flex h-row flex-col justify-center gap-2 border-b border-line">
            <span className="sl-skeleton h-3.5 w-3/4 rounded-full" />
            <span className="sl-skeleton h-3 w-1/3 rounded-full" />
          </span>
        ))}
      {shape === 'block' && <span className="sl-skeleton block h-64 w-full rounded-ui-sm" />}
    </div>
  )
}
