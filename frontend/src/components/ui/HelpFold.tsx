import { useState, type ReactNode } from 'react'

import { tr } from '../../lib/i18n'
import { cn } from '../../lib/cn'

/** Clé de mémoire d'une aide déjà vue (une par écran), propre au navigateur. */
export const helpSeenKey = (id: string) => `sl-help-seen:${id}`

/** Ouverte à la première visite de l'écran, repliée ensuite ; sans stockage, repliée. */
export function firstVisit(id: string, storage: Pick<Storage, 'getItem' | 'setItem'> | null): boolean {
  try {
    if (!storage) return false
    const seen = storage.getItem(helpSeenKey(id))
    if (!seen) storage.setItem(helpSeenKey(id), '1')
    return !seen
  } catch {
    return false
  }
}

function localStore(): Storage | null {
  try {
    return window.localStorage
  } catch {
    return null
  }
}

/**
 * Mode d'emploi d'un écran, replié sous « Aide et légende » (audit DES-03) : ouvert la
 * première fois, puis replié. Texte au gris de l'aide, plus clair que la donnée (DES-08).
 */
export function HelpFold({ id, children, className }: { id: string; children: ReactNode; className?: string }) {
  const [open] = useState(() => firstVisit(id, localStore()))
  return (
    <details open={open} className={cn('sl-help text-[length:var(--sl-text-small)] text-hint', className)}>
      <summary className="w-fit cursor-pointer select-none hover:text-ink">{tr('Aide et légende')}</summary>
      <div className="mt-1 max-w-3xl leading-snug">{children}</div>
    </details>
  )
}
