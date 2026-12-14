import { MyExchanges } from './MyExchanges'
import { ScreenHeader } from '../../components/ui/ScreenHeader'
import { useMe } from '../../lib/session'
import { tr } from '../../lib/i18n'

/**
 * Mes échanges (lot DK) : les fils d'échanges de la personne, réunis. Pas de chat interne
 * (décision du 31 octobre) : selon le réglage de l'organisation, « Discuter » ouvre aussi Teams
 * ou l'outil de discussion choisi.
 */
export function ExchangesPage() {
  const me = useMe().data
  const delegated = me?.discussion_mode === 'delegated'
  return (
    <div className="flex flex-col gap-4">
      <ScreenHeader
        title={tr('Mes échanges')}
        note={<>{tr('Les fils où vous avez écrit, où l’on vous a mentionné·e, ou que vous suivez, du plus récent au plus ancien.')}{delegated && tr(' Pour une conversation hors d’un élément, « Discuter » ouvre l’outil de votre organisation.')}</>}
      />
      <MyExchanges />
    </div>
  )
}
