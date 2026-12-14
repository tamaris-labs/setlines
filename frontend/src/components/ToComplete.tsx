import { cn } from '../lib/cn'
import { tr } from '../lib/i18n'

/**
 * Pastille « à compléter » (P2, 0.6.5, § 12.35) : neutre, elle nomme les champs manquants au
 * survol comme au lecteur d'écran. Elle ne prend la teinte d'alerte que si un passage est
 * bloqué (une demande qu'on veut instruire). Rien à compléter : rien d'affiché.
 */
export function ToComplete({ missing, blocked = false, className }: { missing?: readonly string[] | null; blocked?: boolean; className?: string }) {
  if (!missing?.length) return null
  const list = missing.map((m) => tr(m)).join(', ')
  return (
    // Fond et couleur choisis ici, sans surcharger ceux du Badge neutre (relecture du design)
    <span className={cn('sl-badge inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-[length:var(--sl-text-small)] font-medium', blocked ? 'bg-danger-soft text-danger' : 'bg-sunken text-muted', className)}>
      <span title={tr('Manque : {list}', { list })}>{tr('à compléter')}</span>
      <span className="sr-only">{tr(' : manque {list}', { list })}</span>
    </span>
  )
}
