import type { ReactNode } from 'react'

import type { ComplianceHealth } from '../api'
import { cn } from '../lib/cn'
import { tr } from '../lib/i18n'

/**
 * État de conformité d'un projet (0.5.3). Jamais les teintes de la météo (relecture de la direction
 * artistique) : un manque est neutre et marqué ▲, un blocage en rouge d'alerte et marqué ■.
 */
export function CompliancePill({ health, children, className }: { health: ComplianceHealth; children?: ReactNode; className?: string }) {
  const text = children ?? (health === 'blocked' ? tr('bloqué') : health === 'missing' ? tr('manquants') : tr('à jour'))
  return (
    <span
      className={cn(
        'inline-flex items-center whitespace-nowrap rounded-ui-sm px-2 text-[length:var(--sl-text-min)]',
        health === 'ok' && 'bg-sunken text-muted',
        health === 'missing' && 'border border-line-strong bg-sunken text-ink',
        health === 'blocked' && 'bg-danger-soft font-semibold text-danger',
        className,
      )}
    >
      {health === 'missing' && <span aria-hidden="true">▲&nbsp;</span>}
      {health === 'blocked' && <span aria-hidden="true">■&nbsp;</span>}
      {text}
    </span>
  )
}
