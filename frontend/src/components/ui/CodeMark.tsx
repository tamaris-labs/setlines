import type { ReactNode } from 'react'
import { cn } from '../../lib/cn'
import { tr } from '../../lib/i18n'
import { Button } from './Button'
import { toast } from './toast'

/**
 * Code lisible d'un objet (0.8.4) : « P-12 », « T-4 ». Texte secondaire en chiffres de données,
 * qui ne rétrécit pas : au téléphone, c'est le titre voisin qui se tronque. Rien sans code
 * (objet masqué, ou réponse d'avant les codes).
 */
export function CodeMark({ code, className, fixed = false }: { code?: string | null; className?: string; fixed?: boolean }) {
  if (!code) return null
  // L'espace qui suit sépare le code du nom pour les lecteurs d'écran (« P-22 Cuisine centrale »,
  // et non « P-22Cuisine… ») ; dans un conteneur flex, elle ne change rien à l'affichage.
  // `fixed` (listes, 1.2.0) : colonne de largeur fixe, pour que les noms s'alignent
  return (
    <>
      <span className={cn('shrink-0 font-data font-normal whitespace-nowrap text-muted tabular-nums', fixed && 'inline-block min-w-[var(--sl-code-width)]', className)}>{code}</span>{' '}
    </>
  )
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
      <span data-coded-name="" className={cn('min-w-0', lines === 2 ? 'line-clamp-2 break-words' : 'truncate')}>{name}</span>
    </span>
  )
}

/**
 * Copier le code d'une fiche : libellé « Copier » et notification « Copié » déjà en place (aucun
 * libellé neuf, plafonds de l'interface) ; le nom accessible porte le code.
 */
export function CopyCode({ code }: { code?: string | null }) {
  if (!code) return null
  const copy = () =>
    navigator.clipboard?.writeText(code).then(
      () => toast.success(tr('Copié')),
      () => toast.error(tr('Copie impossible : le navigateur l’a refusée')),
    )
  return (
    <Button size="sm" variant="ghost" aria-label={tr('Copier le code {code}', { code })} onClick={copy}>
      {tr('Copier')}
    </Button>
  )
}
