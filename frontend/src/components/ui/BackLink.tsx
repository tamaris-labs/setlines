import { IconChevronLeft } from '@tabler/icons-react'
import type { MouseEvent } from 'react'

import { cn } from '../../lib/cn'
import { tr } from '../../lib/i18n'
import { parentOf, previousScreen, screenOf, useRoute, type Parent } from '../../lib/router'

/** Vers le parent : par l'historique quand on en vient (filtres et défilement retrouvés), sinon par le lien */
export function backToParent(e: MouseEvent, href: string) {
  const from = previousScreen()
  if (from !== null && screenOf(from) === screenOf(href)) {
    e.preventDefault()
    window.history.back()
  }
}

/**
 * Retour vers l'écran parent (0.7.2, lot 3), déduit de la route : « ‹ Demandes ». Venu de ce
 * parent, on y revient par l'historique (filtres et défilement retrouvés) ; arrivé par un lien
 * partagé ou un favori, le lien mène au parent sans sortir de l'application. Rien pour un écran
 * du menu, qui n'a pas de parent.
 */
export function BackLink({ className, parent: given }: { className?: string; parent?: Parent | null }) {
  const route = useRoute()
  const parent = given ?? parentOf(route)
  if (!parent) return null
  return (
    <a
      href={parent.href}
      aria-label={tr('Retour : {label}', { label: parent.label })}
      className={cn(
        'inline-flex min-h-[var(--sl-target-min)] min-w-0 items-center gap-0.5 rounded-ui-sm pr-1.5 font-semibold text-ink no-underline hover:bg-sunken',
        className,
      )}
      onClick={(e) => backToParent(e, parent.href)}
    >
      <IconChevronLeft size={18} stroke={2} aria-hidden="true" />
      <span className="truncate">{parent.label}</span>
    </a>
  )
}
