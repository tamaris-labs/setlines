import type { QueryClient } from '@tanstack/react-query'

import type { Plan } from '../api'

/**
 * Range le planning renvoyé par une écriture. Une relecture partie avant cette écriture est d'abord
 * annulée : en arrivant après, elle remettrait l'état d'avant et la carte créée disparaîtrait de
 * l'écran jusqu'à la relecture suivante (retour du 2 novembre).
 *
 * L'avancement du projet se recalcule à chaque écriture du planning : la synthèse du projet, la
 * liste et la carte sont relues aussitôt (#302, USA-18 : Lots disait 82 %, la synthèse 76 %).
 */
export async function storePlan(qc: QueryClient, projectId: string, plan: Plan) {
  await qc.cancelQueries({ queryKey: ['plan', projectId] })
  qc.setQueryData(['plan', projectId], plan)
  for (const queryKey of PROGRESS_READERS(projectId)) void qc.invalidateQueries({ queryKey })
}

/** Lectures qui affichent l'avancement d'un projet. */
const PROGRESS_READERS = (projectId: string) => [['project', projectId], ['projects'], ['summary'], ['map']]
