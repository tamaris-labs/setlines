import { IconScale, IconSend } from '@tabler/icons-react'
import type { ReactNode } from 'react'

import type { ArbitrationItem } from '../../api'
import { decideLabels, defaultAction } from '../../lib/defaultAction'
import { tr } from '../../lib/i18n'
import type { PageAction } from '../../lib/pageActions'
import { useSendWeek } from './MyWeek'

/**
 * Action pleine du tableau de bord (0.8.3, règle des actions par défaut) : « Décider · n » quand
 * des arbitrages attendent la personne (tous, même la carte retirée), puis « Envoyer ma semaine »
 * quand un projet attend la semaine en cours ou la précédente (temps validés, 0.4.3) ; sinon rien,
 * et le « + » de saisie rapide en tient lieu. La semaine, quand « Décider » passe devant, reste
 * visible juste après (`waiting`), en bouton secondaire à l'ordinateur, dans « … » au téléphone.
 */
export function useDashboardAction(
  toDecide: ArbitrationItem[] | undefined,
  sendStart: string | null,
  answer: (r: ArbitrationItem) => void,
): { primary?: PageAction; primaryIcon?: ReactNode; waiting: PageAction[] } {
  const sendWeek = useSendWeek()
  const send: PageAction | undefined = sendStart ? { label: tr('Envoyer ma semaine'), onSelect: () => sendWeek.mutate(sendStart), disabled: sendWeek.isPending } : undefined
  if (defaultAction({ decide: toDecide?.length, sendWeek: Boolean(send) }) === 'decide' && toDecide) {
    // La plus en retard d'abord : la liste du serveur est classée par échéance
    const decide = { ...decideLabels(toDecide.length), onSelect: () => answer(toDecide[0]) }
    return { primary: decide, primaryIcon: <IconScale size={20} aria-hidden="true" />, waiting: send ? [send] : [] }
  }
  return { primary: send, primaryIcon: send ? <IconSend size={20} aria-hidden="true" /> : undefined, waiting: [] }
}
