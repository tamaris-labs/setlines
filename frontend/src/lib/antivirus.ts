import type { AntivirusServer, AntivirusServerState } from '../api'
import { bytes } from './machine'
import { tr } from './i18n'

export const ANTIVIRUS_LABEL: Record<AntivirusServerState, string> = {
  marche: tr('En marche'),
  arret: tr('Arrêté'),
  demarrage: tr('Démarrage…'),
  arret_en_cours: tr('Arrêt…'),
  erreur: tr('En erreur'),
  inconnu: tr('État inconnu'),
}

/** Ce que le bouton propose : démarrer quand il est arrêté (ou en erreur), arrêter sinon. */
export function nextAction(a: AntivirusServer): 'marche' | 'arret' {
  return a.state === 'marche' || a.state === 'demarrage' ? 'arret' : 'marche'
}

/** Confirmation nécessaire avant d'envoyer la demande (null : aucune). */
export function confirmation(a: AntivirusServer, action: 'marche' | 'arret'): { title: string; text: string } | null {
  if (action === 'arret' && a.organisations_enabled > 0) {
    const n = a.organisations_enabled
    return {
      title: tr('Arrêter l’antivirus ?'),
      text: tr('{n} organisation{v} : tant qu’il est arrêté, {v2} dépôts de fichiers seront refusés. L’arrêt est noté dans {v3} journal.', { n, v: n > 1 ? tr('s l’utilisent') : tr(' l’utilise'), v2: n > 1 ? 'leurs' : 'ses', v3: n > 1 ? 'leur' : 'son' }),
    }
  }
  if (action === 'marche' && a.low_memory) {
    return {
      title: tr('Mémoire trop basse'),
      text: tr('Il reste {bytes} disponibles ; l’antivirus en prend environ {bytes2}. Le démarrer peut ralentir ou faire tomber les instances.', { bytes: bytes(a.mem_available), bytes2: bytes(a.mem_needed) }),
    }
  }
  return null
}
