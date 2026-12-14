import { linkButton } from '../../components/ui/Button'
import { workshopHref, type DecisionContext } from '../../lib/decisionContext'
import { homeBlocks, useHidden } from '../../lib/modules'
import { useMe } from '../../lib/session'
import { tr } from '../../lib/i18n'

/**
 * Entrée de l'atelier de décision depuis une alerte « dates protégées menacées » (ambition de
 * design, étape 3) : seulement pour qui peut arbitrer, et si Peak est affiché dans l'organisation.
 * Le lien porte le contexte d'origine (audit PC du 30 octobre, A02) : des identifiants seulement,
 * relus par le serveur avec les droits de qui l'ouvre ; il ne crée aucun droit.
 */
export function WorkshopLink({ context, label = tr('Ouvrir l’atelier de décision') }: { context: DecisionContext; label?: string }) {
  const me = useMe().data
  const hidden = useHidden(me)
  if (!homeBlocks(me, hidden).workshop) return null
  return (
    <a className={linkButton('secondary', 'sm')} href={workshopHref(context)}>
      {label}
    </a>
  )
}
