import { Badge } from '../../../components/ui/Badge'
import { tr } from '../../../lib/i18n'

/**
 * Pastilles (0.7.3, variantes fermées) : cinq tons et un contour ; le mot reste toujours écrit. En
 * Registre, un signe précède le mot des trois tons de gravité (● calme, ▲ houle, ■ grosse mer),
 * qu'il s'agisse de la météo, d'une urgence ou d'un retard : la même échelle, lisible sans couleur.
 */
export function BadgeDemo() {
  return (
    <div className="flex flex-col gap-2">
    <p className="m-0 text-[length:var(--sl-text-small)] text-muted">
      {tr('En Registre, un signe précède le mot des tons de gravité (● calme, ▲ houle, ■ grosse mer) : la même échelle pour la météo, l’urgence ou un retard, lisible sans la couleur.')}
    </p>
    <div className="flex flex-wrap items-center gap-2">
      <Badge>{tr('Brouillon')}</Badge>
      <Badge tone="accent">{tr('En cours')}</Badge>
      <Badge tone="calm">{tr('Calme')}</Badge>
      <Badge tone="swell">{tr('Houle')}</Badge>
      <Badge tone="rough">{tr('Grosse mer')}</Badge>
      <Badge tone="outline">{tr('Archivé')}</Badge>
    </div>
    </div>
  )
}
