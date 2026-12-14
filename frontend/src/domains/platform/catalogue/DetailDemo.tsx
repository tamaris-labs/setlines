import { Detail } from '../../../components/ui/Detail'
import { tr } from '../../../lib/i18n'

/** Plis (0.7.3) : ouvert par défaut, ou fermé ; le libellé dit ce qui est replié. */
export function DetailDemo() {
  return (
    <div className="flex flex-col gap-4">
      <Detail label={tr('Détail de la projection')}>
        <p className="m-0 text-muted">{tr('Indice de délai, indice de coût, coût projeté.')}</p>
      </Detail>
      <Detail label={tr('Réglages avancés')} defaultOpen={false}>
        <p className="m-0 text-muted">{tr('Ce pli est fermé au départ.')}</p>
      </Detail>
    </div>
  )
}
