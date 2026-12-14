/**
 * « Mon travail » en groupes (D-23, décision B du 11 novembre 2026, #305) :
 * - « À faire » : ce que la personne peut faire avancer (`can_update`, calculé par le serveur
 *   dans le contexte de droits) ;
 * - « À relancer » (N16) : les tâches en retard de ses projets, confiées à d'autres
 *   (`via` « votre projet ») : on les relance, on ne les fait pas ;
 * - « À suivre » : ce qui est confié à son équipe sans qu'elle puisse le modifier, en lecture.
 * Rien n'est caché, et aucun geste refusé n'est proposé.
 */
import type { WorkItem } from '../api'

/** Valeur de `via` que le serveur donne aux tâches en retard des projets que l'on dirige. */
export const CHASE_VIA = 'votre projet'
/** Même chose pour les actions en retard des projets que l'on dirige (0.6.1) */
const CHASE_ACTION_VIA = 'action de votre projet'
/** À relancer : tâche ou action en retard d'un projet que l'on dirige */
export const isChase = (i: { via?: string }): boolean => i.via === CHASE_VIA || i.via === CHASE_ACTION_VIA

export function splitWork<T extends Pick<WorkItem, 'can_update'> & { via?: string }>(items: T[]): { todo: T[]; chase: T[]; follow: T[] } {
  const chase = items.filter(isChase)
  const rest = items.filter((i) => !isChase(i))
  return { todo: rest.filter((i) => i.can_update), chase, follow: rest.filter((i) => !i.can_update) }
}
