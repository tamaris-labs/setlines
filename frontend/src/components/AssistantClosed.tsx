import type { AiStatus } from '../api'
import { tr } from '../lib/i18n'

/**
 * Assistant fermé en démonstration (rc.25, B-13) : le message dit pourquoi. Lien personnel dont
 * l'assistant est coupé depuis la console, ou démonstration ouverte sans lien personnel.
 */
export function AssistantClosed({ cause }: { cause?: AiStatus['reserved_cause'] }) {
  if (cause === 'link_closed')
    return (
      <div className="flex flex-col gap-3 p-4">
        <p className="m-0">{tr('L’assistant est fermé pour ce lien de démonstration.')}</p>
        <p className="m-0 text-muted">{tr('Tout le reste de la démonstration reste disponible.')}</p>
      </div>
    )
  if (cause === 'no_link')
    return (
      <div className="flex flex-col gap-3 p-4">
        <p className="m-0">{tr('Démonstration ouverte sans lien personnel : l’assistant n’est pas disponible.')}</p>
        <p className="m-0 text-muted">{tr('Ouvrez le lien d’invitation que vous avez reçu, puis revenez ici. Tout le reste de la démonstration reste disponible.')}</p>
      </div>
    )
  return (
    <div className="flex flex-col gap-3 p-4">
      <p className="m-0">{tr('L’assistant de cette démonstration est réservé aux testeurs invités.')}</p>
      <p className="m-0 text-muted">{tr('Ouvrez le lien d’invitation que vous avez reçu, puis revenez ici. Tout le reste de la démonstration reste disponible.')}</p>
    </div>
  )
}
