import type { ReactNode } from 'react'

import { cn } from '../../lib/cn'

/** Pictogramme d'état vide : une houle calme, au trait, couleur d'accent */
function SwellIcon() {
  return (
    <svg aria-hidden="true" viewBox="0 0 48 48" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round">
      <path d="M4 18c4.5 0 4.5-4 10-4s5.5 4 10 4 4.5-4 10-4 5.5 4 10 4" />
      <path d="M4 28c4.5 0 4.5-4 10-4s5.5 4 10 4 4.5-4 10-4 5.5 4 10 4" />
      <path d="M4 38c4.5 0 4.5-4 10-4s5.5 4 10 4 4.5-4 10-4 5.5 4 10 4" />
    </svg>
  )
}

/**
 * État vide (0.3.1, lot 4 ; deux tailles en 0.7.2, cahier § 7). La phrase dit pourquoi c'est vide
 * et quoi faire ; après un filtre, l'action est « Effacer les filtres », pas « Créer ».
 * - `screen` (défaut) : l'écran entier est vide ; pictogramme qui se pose en 180 ms, phrase, action.
 * - `block` : une carte ou un tableau sans ligne ; une ligne discrète à la hauteur d'une rangée,
 *   sans pictogramme, l'action en lien à côté.
 */
export function EmptyState({
  children,
  action,
  size = 'screen',
  className,
}: {
  children: ReactNode
  action?: ReactNode
  size?: 'screen' | 'block'
  className?: string
}) {
  if (size === 'block')
    return (
      <div className={cn('sl-empty-block flex min-h-row flex-wrap items-center gap-x-3 gap-y-1 text-[length:var(--sl-text-small)] text-muted', className)}>
        <p className="m-0">{children}</p>
        {action}
      </div>
    )
  return (
    <div className={cn('sl-empty', className)}>
      <span className="sl-empty-icon">
        <SwellIcon />
      </span>
      <p className="m-0 max-w-3xl text-muted">{children}</p>
      {action}
    </div>
  )
}
