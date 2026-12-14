import { cn } from '../../lib/cn'
import { tr } from '../../lib/i18n'
import { Button } from './Button'
import { toast } from './toast'

/**
 * Code lisible d'un objet (0.8.4) : « P-12 », « T-4 ». Texte secondaire en chiffres de données,
 * qui ne rétrécit pas : au téléphone, c'est le titre voisin qui se tronque. Rien sans code
 * (objet masqué, ou réponse d'avant les codes).
 */
export function CodeMark({ code, className }: { code?: string | null; className?: string }) {
  if (!code) return null
  // L'espace qui suit sépare le code du nom pour les lecteurs d'écran (« P-22 Cuisine centrale »,
  // et non « P-22Cuisine… ») ; dans un conteneur flex, elle ne change rien à l'affichage
  return (
    <>
      <span className={cn('shrink-0 font-data font-normal whitespace-nowrap text-muted tabular-nums', className)}>{code}</span>{' '}
    </>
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
