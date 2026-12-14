import { toast } from 'sonner'
import { tr } from '../../lib/i18n'

/**
 * Notification après une action, avec « Annuler » : l'utilisateur ose manipuler parce que
 * tout se rattrape (expression de besoin, section 10).
 */
/** Durée pendant laquelle « Annuler » reste proposé. */
export const UNDO_MS = 6000

export function notifyWithUndo(message: string, undo: () => void, id?: string) {
  return toast(message, { id, action: { label: tr('Annuler'), onClick: undo }, duration: UNDO_MS })
}

export { announceAlert } from '../../lib/announce'
export { toast }
