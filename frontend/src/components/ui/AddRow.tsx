import { IconPlus } from '@tabler/icons-react'

import { cn } from '../../lib/cn'
import { Button, linkButton } from './Button'

/**
 * Ligne « Ajouter… » en fin de liste (0.8.3, étude design-0.8 § 5, emprunt de la direction B) :
 * la création située, à côté du bouton plein de l'écran, qui reste l'action par défaut. Un seul
 * gabarit, discret : sans fond ni accent, un « + », un filet pointillé au-dessus (`.sl-add-row`) ;
 * la cible vaut `--sl-target-min` (44 px au doigt). L'écran ne la pose qu'avec le droit de créer,
 * sous une liste qui a des lignes (vide, son état vide garde sa propre action). Elle ouvre la même
 * saisie que le bouton de l'écran : un lien quand celui-ci en est un (`href`), sinon un bouton.
 */
export function AddRow({ label, onSelect, href }: { label: string } & ({ onSelect: () => void; href?: never } | { href: string; onSelect?: never })) {
  const plus = <IconPlus size={16} stroke={2} aria-hidden="true" />
  return (
    <div className="sl-add-row">
      {href ? (
        <a href={href} className={cn(linkButton('ghost', 'sm'), 'gap-1.5')}>
          {plus}
          {label}
        </a>
      ) : (
        <Button variant="ghost" size="sm" onClick={onSelect}>
          {plus}
          {label}
        </Button>
      )}
    </div>
  )
}
