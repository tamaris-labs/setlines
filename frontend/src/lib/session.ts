import { useQuery, type QueryClient } from '@tanstack/react-query'

import { api, ApiError, type Me } from '../api'
import { setCurrency } from './format'
import { followAccountLang, followSector } from './i18n'
import { clearRecents, setRecentsOwner } from './places'

/** La personne connectée ; `null` si aucune session (la page de connexion s'affiche). */
export function useMe() {
  return useQuery({
    queryKey: ['me'],
    queryFn: async () => {
      try {
        const me = await api.auth.me()
        setCurrency(me.currency)
        followAccountLang(me.language)
        followSector(me.sector)
        setRecentsOwner(ownerOf(me))
        return me
      } catch (error) {
        if (error instanceof ApiError && error.status === 401) {
          setRecentsOwner(null)
          return null
        }
        throw error
      }
    },
    staleTime: 60_000,
    retry: false,
  })
}

/** Clé des récents d'une personne : son organisation et son identifiant */
const ownerOf = (me: Me) => `${me.tenant}:${me.user.id}`

/** Date au format ISO, dans `months` mois : fin d'accès proposée aux extérieurs. */
export function inMonths(months: number, from = new Date()): string {
  const d = new Date(Date.UTC(from.getFullYear(), from.getMonth() + months, from.getDate()))
  return d.toISOString().slice(0, 10)
}

/** Seule la requête `['me']` survit : `['me', 'actions']`, `['me', 'work']`… sont personnelles. */
const keptAcrossSessions = (key: readonly unknown[]) => key.length === 1 && key[0] === 'me'

/**
 * Changement de personne (connexion, déconnexion, autre profil) : on oublie toutes les données
 * de la précédente, sauf la requête « me » que l'application observe. Les requêtes encore en
 * vol sont annulées : une réponse tardive ne doit pas remplir le cache de la personne suivante.
 * (Audit du 28 octobre, VAL-003 : une action de Thomas vue une fois chez Karim, parce que
 * « Mes actions » — clé ['me', 'actions'] — survivait au changement de profil.)
 */
export function switchSession(qc: QueryClient, me: Me | null) {
  // Les récents appartiennent à la session quittée : ceux de toutes les personnes de ce
  // navigateur sont oubliés, puis rangés sous la clé de la nouvelle (fuite du 13/12, 1.0.9)
  clearRecents()
  setRecentsOwner(me ? ownerOf(me) : null)
  void qc.cancelQueries({ predicate: (q) => !keptAcrossSessions(q.queryKey) })
  qc.removeQueries({ predicate: (q) => !keptAcrossSessions(q.queryKey) })
  qc.setQueryData(['me'], me)
}
