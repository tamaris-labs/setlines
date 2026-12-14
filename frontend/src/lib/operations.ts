import type { ControlInstance, OperationAction, PlatformOperations } from '../api'
import { tr } from './i18n'

/**
 * Exploitation depuis la console (rc.21.1, lot SD) : la console dépose une demande, le serveur
 * l'applique. Module pur : libellés, état des boutons et lecture du contrôle.
 */
export const OPERATION_LABEL: Record<OperationAction, string> = {
  sauvegarde: tr('Sauvegarde de l’essai'),
  'remise-demo': tr('Remise à zéro de la démonstration'),
  controle: tr('Contrôle de la plateforme'),
}

/** Une demande à la fois : tant qu'une est déposée ou en cours, les boutons attendent. */
export function busy(o: PlatformOperations | undefined): OperationAction | null {
  return o?.running ?? o?.pending ?? null
}

/** Ce qu'affiche la carte pendant une demande. */
export function progress(o: PlatformOperations): string | null {
  if (o.running) return tr('{label} en cours sur le serveur…', { label: OPERATION_LABEL[o.running] })
  if (o.pending && o.stuck) return tr('{label} demandée, mais le serveur ne l’a pas prise : le service setline-exploitation est-il installé ?', { label: OPERATION_LABEL[o.pending] })
  if (o.pending) return tr('{label} demandée : le serveur la prend dans quelques secondes.', { label: OPERATION_LABEL[o.pending] })
  return null
}

/** Les deux instances servent-elles la même version, le même build et le même schéma ? */
export function aligned(instances: ControlInstance[]): boolean {
  if (instances.length < 2) return true
  const [a, ...rest] = instances
  return rest.every((i) => i.version === a.version && i.build === a.build && i.schema === a.schema)
}

/** Lignes de verifier.sh : « ok », « KO », « -- » (information). */
export function lineTone(line: string): 'calm' | 'rough' | 'neutral' {
  return line.startsWith('KO') ? 'rough' : line.startsWith('ok') ? 'calm' : 'neutral'
}
