import type { QueryClient, QueryKey } from '@tanstack/react-query'

/**
 * Remplace les données d'une requête par la réponse d'une écriture (#160, rc.21.1). Une lecture
 * partie avant l'écriture (l'ouverture de l'écran) pouvait revenir après et rétablir l'ancienne
 * liste : on l'annule d'abord.
 */
export async function replaceQueryData<T>(qc: QueryClient, key: QueryKey, data: T): Promise<void> {
  await qc.cancelQueries({ queryKey: key })
  qc.setQueryData(key, data)
}
