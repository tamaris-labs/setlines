import type { Me } from '../api'
import { hashParam } from './router'

/**
 * Choix de l'organisation à l'arrivée (0.1.0) : le lien de connexion, ou le code du second
 * facteur, mène à « #/?choix » quand la personne appartient à plusieurs organisations. L'écran
 * de choix prend alors la place de l'application, qui ne charge rien d'aucune organisation.
 * Avec une seule organisation, rien ne change.
 */
export function needsOrganisationChoice(me: Pick<Me, 'organisations'>, hash = window.location.hash): boolean {
  return hashParam('choix', hash) !== null && (me.organisations?.length ?? 0) > 1
}

/** Adresse d'arrivée après une connexion : le choix s'il y a plusieurs organisations. */
export function landingAfterLogin(me: Pick<Me, 'organisations'>): string {
  return (me.organisations?.length ?? 0) > 1 ? '#/?choix' : '#/?accueil'
}
