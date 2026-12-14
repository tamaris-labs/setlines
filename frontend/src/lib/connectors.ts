import { useQuery, useQueryClient } from '@tanstack/react-query'

import { ApiError } from '../api/client'
import { gestionOn, useHidden } from './modules'
import { useMe } from './session'

/**
 * Lien avec les outils de développement (dépôt de code, Jira) : une seule réponse pour toute la
 * session. La première fiche de tâche ouverte le demande ; si le lien est coupé ou la fonction
 * absente (404), les fiches suivantes ne le demandent plus, au lieu de remplir la console de 404 à
 * chaque ouverture. L'administration qui l'active le rouvre (`reopenConnectors`).
 */
export const CONNECTORS_CLOSED = ['connectors-closed'] as const

export function useConnectorsOpen(): { open: boolean; close: () => void } {
  const qc = useQueryClient()
  const closed = useQuery({ queryKey: CONNECTORS_CLOSED, queryFn: () => Promise.resolve(false), initialData: false, staleTime: Infinity, gcTime: Infinity })
  return { open: !closed.data, close: () => qc.setQueryData(CONNECTORS_CLOSED, true) }
}

/** La réponse dit-elle que le lien est coupé, ou que la fonction n'existe pas ici ? */
export const connectorClosed = (answer: { enabled: boolean } | undefined, error: unknown): boolean =>
  answer?.enabled === false || (error instanceof ApiError && error.status === 404)

/**
 * Montrer le dépôt de code et Jira sur une tâche ou un projet (#560) : seulement avec la gestion de
 * projets, une fois le profil lu (le mode choisi en démonstration en dépend). Le serveur applique
 * la même règle avec la licence et l'interrupteur de l'administration.
 */
export function useDevLinksShown(): boolean {
  const me = useMe()
  const hidden = useHidden(me.data)
  return !me.isPending && gestionOn(hidden)
}
