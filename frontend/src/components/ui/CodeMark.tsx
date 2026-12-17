import type { ReactNode } from 'react'
import { cn } from '../../lib/cn'

/**
 * Code lisible d'un objet (0.8.4) : « P-12 », « T-4 ». Texte secondaire en chiffres de données,
 * qui ne rétrécit pas : au téléphone, c'est le titre voisin qui se tronque. Rien sans code
 * (objet masqué, ou réponse d'avant les codes).
 */
export function CodeMark({ code, className, fixed = false }: { code?: string | null; className?: string; fixed?: boolean }) {
  if (!code) return null
  // L'espace qui suit sépare le code du nom pour les lecteurs d'écran (« P-22 Cuisine centrale »,
  // et non « P-22Cuisine… ») ; dans un conteneur flex, elle ne change rien à l'affichage.
  // `fixed` (listes, 1.2.0) : colonne alignée, à la largeur du plus long code de la liste (1.2.1)
  return (
    <>
      <span ref={fixed ? codeRef() : undefined} data-code-fixed={fixed ? '' : undefined} className={cn('shrink-0 font-data font-normal whitespace-nowrap text-muted tabular-nums', fixed && 'inline-block min-w-[var(--sl-code-width)]', className)}>{code}</span>{' '}
    </>
  )
}

/** Le code se branche : sa liste est recalculée ; il se débranche (liste filtrée) : la même,
 * retenue au branchement, l'est aussi, et la colonne peut rétrécir (relecture de la 1.2.1). */
function codeRef() {
  let list: HTMLElement | null = null
  return (el: HTMLElement | null) => {
    if (el) list = el.closest<HTMLElement>(LISTS)
    if (list) alignList(list)
  }
}

const LISTS = 'ul, ol, tbody, [role="list"], [role="rowgroup"]'

/** Listes dont la colonne des codes est à recalculer, une fois par rendu */
const pending = new Set<HTMLElement>()

/**
 * Colonne des codes à la largeur du plus long code **de la liste affichée** (étude
 * `codes-longs.md`, option A ; propriétaire, 17/12 : « Oui colonne ajustée en 1.2.1 ») : étroite
 * pour des projets (P-12), un signe de plus pour des tâches passées à T-10000, et les noms restent
 * alignés. La liste est la plus proche `ul`, `ol`, `tbody` ou `[role=list]` ; hors liste, la
 * largeur par défaut du jeton. Calculée au branchement de chaque code, avant l'affichage.
 */
export function alignCodes(el: HTMLElement | null) {
  const list = el?.closest<HTMLElement>(LISTS)
  if (list) alignList(list)
}

function alignList(list: HTMLElement) {
  if (pending.has(list)) return
  pending.add(list)
  queueMicrotask(() => {
    pending.delete(list)
    const longest = Math.max(0, ...[...list.querySelectorAll('[data-code-fixed]')].map((c) => (c.textContent ?? '').length))
    if (longest) list.style.setProperty('--sl-code-width', `${longest}ch`)
  })
}

/**
 * Code et nom d'un objet cité (règle des codes courts, 1.2.0) : le code en gris devant le nom en
 * encre, le code ne se coupe jamais, c'est le nom qui se tronque. `fixed` : ligne de liste (code
 * en colonne fixe) ; `lines` : 1 (tronqué, par défaut) ou 2 (titre d'une fiche au téléphone).
 */
export function CodedName({
  code,
  name,
  fixed = false,
  lines = 1,
  className,
  codeClassName,
}: {
  code?: string | null
  name: ReactNode
  fixed?: boolean
  lines?: 1 | 2
  className?: string
  codeClassName?: string
}) {
  return (
    <span className={cn('inline-flex min-w-0 max-w-full items-baseline gap-1.5', className)}>
      <CodeMark code={code} fixed={fixed} className={codeClassName} />
      {/* Nom tronqué : lu en entier au survol (relecture ergonomique de la 1.2.1) */}
      <span data-coded-name="" title={typeof name === 'string' ? name : undefined} className={cn('min-w-0', lines === 2 ? 'line-clamp-2 break-words' : 'truncate')}>{name}</span>
    </span>
  )
}
