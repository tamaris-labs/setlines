import type { ReactNode } from 'react'
import { IconChevronDown } from '@tabler/icons-react'

import { cn } from '../../lib/cn'
import { tr } from '../../lib/i18n'
import { useScrollHiddenBars } from '../../lib/scrollBars'

/**
 * Sélecteur de section au téléphone (0.3.2, PR 4, proposition de l'ergonome et du directeur
 * artistique validée par le propriétaire) : sous le titre, une ligne de 44 px, fond doux, l'icône
 * de la section, « Section › vue », une flèche bien visible ; il ouvre la feuille « Aller à ». Il
 * reste visible en défilant : collé sous la barre du haut, il remonte avec elle quand elle s'efface.
 */
export function SectionSelect({
  icon,
  section,
  view,
  mark,
  markLabel,
  open,
  onOpen,
  className,
}: {
  icon?: ReactNode
  section: string
  view?: string
  /** Pastille après le libellé (messages non lus…), déjà nommée pour les lecteurs d'écran */
  mark?: ReactNode
  /** Ce que dit la pastille, ajouté au nom du bouton */
  markLabel?: string
  open: boolean
  onOpen: () => void
  className?: string
}) {
  const away = useScrollHiddenBars(true)
  const where = view ? `${section} › ${view}` : section
  return (
    <div className={cn('sl-section-select sticky top-bar-phone z-30 bg-bg/95 py-2 backdrop-blur transition-transform duration-200 ease-out motion-reduce:transition-none lg:hidden print:hidden', away && !open && '-translate-y-bar-phone', className)}>
      <button
        type="button"
        data-section-select
        aria-haspopup="dialog"
        aria-expanded={open}
        aria-label={`${tr('Section : {where}. Changer de section', { where })}${markLabel ? ` ${markLabel}.` : ''}`}
        onClick={onOpen}
        className="flex min-h-[var(--sl-target-min)] w-full min-w-0 items-center gap-2 rounded-ui border border-line bg-sunken px-3 text-left text-ink"
      >
        {icon && <span className="flex shrink-0 text-muted">{icon}</span>}
        <span className="min-w-0 flex-1 truncate">
          <span className="font-semibold">{section}</span>
          {view && <span className="text-muted"> › {view}</span>}
        </span>
        {mark}
        <IconChevronDown size={20} stroke={2} aria-hidden="true" className="shrink-0 text-ink" />
      </button>
    </div>
  )
}
