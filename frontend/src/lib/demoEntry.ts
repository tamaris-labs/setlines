/**
 * Entrée de la démonstration (audit du 30 octobre, A07-A08). Module pur : il dit ce que la
 * page de connexion montre selon la réponse des profils, et lesquels mettre au premier plan.
 *
 * - Les profils ne répondent qu'en démonstration : ailleurs (404), la page reste la connexion par
 *   courriel, inchangée.
 * - En démonstration, l'entrée par profil passe en premier ; le courriel devient secondaire.
 */
import type { Persona } from '../api'

export type LoginMode = 'loading' | 'demo' | 'demo-error' | 'demo-invite' | 'standard'

/** Ce que montre la page, d'après l'état de la requête des profils */
export function loginMode(q: { isPending: boolean; error?: unknown; data?: Persona[] }): LoginMode {
  if (q.isPending) return 'loading'
  if (q.error) {
    const status = (q.error as { status?: number }).status
    // 404 : pas de démonstration sur ce serveur ; 403 : démonstration sur invitation (rc.14) ;
    // toute autre erreur : on propose de réessayer
    if (status === 403) return 'demo-invite'
    return status === 404 ? 'standard' : 'demo-error'
  }
  return (q.data?.length ?? 0) > 0 ? 'demo' : 'standard'
}

/** Profils recommandés (dans l'ordre du serveur), puis les organisations et tous leurs profils */
export function splitPersonas(list: Persona[]) {
  const organisations = [...new Set(list.map((p) => p.organisation ?? ''))]
  return {
    recommended: list.filter((p) => p.recommended),
    training: list.filter((p) => p.group === 'formation'),
    organisations: organisations.map((name) => ({ name, people: list.filter((p) => (p.organisation ?? '') === name) })),
  }
}

/**
 * Depuis la démonstration, un lien discret vers la demande d'essai (rc.26, reporté de la rc.25) :
 * le formulaire du site présélectionne l'objet « essai ». Il ne s'affiche qu'en démonstration.
 */
export const TRIAL_URL = 'https://setlines.fr/contact.html?objet=essai'
