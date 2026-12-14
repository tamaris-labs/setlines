import type { QueryClient } from '@tanstack/react-query'

import { api } from '../api'

/**
 * Restaure un élément supprimé (notification « Supprimé : … » ou corbeille) et relit tout ce que
 * l'écran affiche. Les écrans qui gardent une copie locale (planning) la reprennent de cette
 * relecture (#484).
 */
export async function restoreDeleted(qc: QueryClient, trashId: string) {
  await api.trash.restore(trashId)
  await qc.invalidateQueries()
}
