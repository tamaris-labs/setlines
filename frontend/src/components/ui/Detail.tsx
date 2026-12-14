import { useId, type ReactNode } from 'react'

import { cn } from '../../lib/cn'
import { tr } from '../../lib/i18n'

/**
 * « Détailler » (règle des panneaux, 0.6.5) : les champs secondaires d'un panneau, repliables d'un
 * geste, sur le motif `<details>` de l'aide repliée (`HelpFold`). Ouvert par défaut ; fermé avec
 * `defaultOpen={false}` (réglages repliés, détail de la projection, 0.7.3). Un champ qui refuse sa
 * valeur l'ouvre (`invalid`), comme la coque des fenêtres à son premier champ en erreur.
 * Sans contenu, rien ne s'affiche : une liste vide reste cachée.
 */
export function Detail({
  children,
  label,
  className,
  defaultOpen = true,
  id: anchor,
  bare = false,
}: {
  children: ReactNode
  /** Dire ce qui est replié (« Détail de la projection ») plutôt que « Détailler » seul */
  label?: string
  className?: string
  defaultOpen?: boolean
  /** Ancre du pli : une adresse ou la palette l'ouvre (`revealId`, réglages repliés) */
  id?: string
  /** Sans filet ni marge du haut : un pli dans une ligne de liste (options d'une fonction) */
  bare?: boolean
}) {
  const id = useId()
  if (children == null || children === false || (Array.isArray(children) && children.every((c) => c == null || c === false))) return null
  return (
    <details
      id={anchor}
      open={defaultOpen || undefined}
      onInvalidCapture={(e) => {
        e.currentTarget.open = true
      }}
      className={cn('sl-detail', !bare && 'border-t border-line pt-2', className)}
    >
      <summary aria-controls={id} className="flex min-h-[var(--sl-target-min)] w-fit cursor-pointer list-none select-none items-center font-medium text-[length:var(--sl-panel-title)] hover:text-accent">
        {label ?? tr('Détailler')}
      </summary>
      <div id={id} className="mt-3 flex flex-col gap-4">
        {children}
      </div>
    </details>
  )
}

/** Astérisque d'un champ obligatoire, dit « obligatoire » au lecteur d'écran (§ 12.35). */
export function Required() {
  return (
    <>
      <span aria-hidden="true" className="text-danger"> *</span>
      <span className="sr-only"> {tr('(obligatoire)')}</span>
    </>
  )
}
