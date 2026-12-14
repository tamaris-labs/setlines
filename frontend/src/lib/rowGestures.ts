/**
 * Ce que font les gestes de balayage (lot DJ, mobile MG), sans interface : quel geste est permis
 * sur quelle ligne, et l'appel à l'API qu'il déclenche avec son appel inverse (« Annuler »). Les
 * appels sont injectés : ce sont ceux des boutons existants (case « Marquer faite », 100 % de la
 * fiche de tâche, échéance d'une action, « Marquer lu »).
 */
import type { WorkItem } from '../api'
import { addDays, nextMonday } from './format'
import { tr } from './i18n'

export interface WorkGestures {
  /** Balayer vers la droite : « Fait » (action) ou « 100 % » (tâche) */
  right: 'done' | 'complete' | null
  /** Balayer vers la gauche : « Reporter » (une action dont on peut changer l'échéance) */
  left: 'report' | null
}

/**
 * Gestes permis sur une ligne de Mon travail. Le porteur coche son action ; seul le responsable
 * du projet en change l'échéance (règle du serveur) : « Reporter » n'est proposé qu'à lui. Une
 * tâche se passe à 100 % si la personne peut donner son avancement ; son échéance est celle du
 * planning, qu'un geste ne déplace pas.
 */
export function workGestures(item: WorkItem, canReschedule: boolean): WorkGestures {
  if (item.kind === 'action') return { right: 'done', left: canReschedule ? 'report' : null }
  if (item.kind === 'task' && item.can_update && (item.progress ?? 0) < 100) return { right: 'complete', left: null }
  return { right: null, left: null }
}

export const gestureLabel = { done: tr('Fait'), complete: '100 %', report: tr('Reporter'), read: tr('Marquer lu'), reply: tr('Répondre') } as const

/** Dates proposées par « Reporter » : demain et le lundi qui suit (toujours après aujourd'hui). */
export function reportDates(today: string): { tomorrow: string; monday: string } {
  const tomorrow = addDays(today, 1)
  const monday = nextMonday(addDays(today, 1))
  return { tomorrow, monday: monday === tomorrow ? addDays(monday, 7) : monday }
}

export interface WorkApi {
  patchAction: (id: string, body: { done?: boolean; due_date?: string | null }) => Promise<unknown>
  setProgress: (projectId: string, taskId: string, progress: number) => Promise<unknown>
}

/** Exécute le geste ; la promesse rend l'appel inverse, que « Annuler » lance. */
export async function performWork(api: WorkApi, item: WorkItem, gesture: 'done' | 'complete'): Promise<() => Promise<unknown>> {
  if (gesture === 'done') {
    await api.patchAction(item.id, { done: true })
    return () => api.patchAction(item.id, { done: false })
  }
  const before = item.progress ?? 0
  await api.setProgress(item.project_id, item.id, 100)
  return () => api.setProgress(item.project_id, item.id, before)
}

export async function performReport(api: WorkApi, item: WorkItem, due: string): Promise<() => Promise<unknown>> {
  const before = item.due
  await api.patchAction(item.id, { due_date: due })
  return () => api.patchAction(item.id, { due_date: before })
}

/**
 * « Marquer lu » par balayage dans À traiter : l'API n'a pas de « marquer non lu » ; l'écriture
 * part donc à la fin du délai d'annulation, et « Annuler » la retire avant qu'elle parte. Fermer
 * l'application pendant ce délai laisse la notification non lue (le sens sans perte).
 */
export function deferredRead(
  id: string,
  deps: { commit: (ids: string[]) => void; schedule: (fn: () => void, ms: number) => unknown; cancel: (handle: unknown) => void },
  delay = 6000,
): { undo: () => boolean } {
  let done = false
  const handle = deps.schedule(() => {
    done = true
    deps.commit([id])
  }, delay)
  return {
    undo: () => {
      if (done) return false
      done = true
      deps.cancel(handle)
      return true
    },
  }
}
