/**
 * Arbre testé : complet (dépôt privé) ou socle publié (dépôt public tamaris-labs/setlines, sans la
 * console ni la version Pro, 1.1.2). Les listes gelées des tests de l'interface citent des
 * fichiers et des appels de ces deux parties : dans le socle, elles ignorent ce qui n'y est pas, et
 * les contrôles « la liste ne fait que baisser » ne se jouent que sur l'arbre complet.
 */
import { pro } from '../lib/extensions'

const consoleFiles = import.meta.glob(['../console/**/*.ts', '../console/**/*.tsx'])

const consolePresente = Object.keys(consoleFiles).length > 0
/** La Pro passe par son registre, seul à la charger (`scripts/structure.py`, socle et Pro) */
export const proPresente = Object.keys(pro).length > 0
/** Console et version Pro présentes : le dépôt privé */
export const arbreComplet = consolePresente && proPresente

/** Vrai si le fichier (chemin relatif à `src/`) est dans une partie présente de cet arbre */
export function dansCetArbre(chemin: string): boolean {
  if (chemin.startsWith('console/')) return consolePresente
  if (chemin.startsWith('pro/')) return proPresente
  return true
}
