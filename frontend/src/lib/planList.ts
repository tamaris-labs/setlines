/**
 * Planning en lecture au téléphone (lot DC, mobile, P2.3) : sous 640 px, le Gantt laisse la place
 * à la liste des phases et des jalons, dans l'ordre du temps, avec leur état et, pour un jalon
 * protégé, la marge avant sa date due. Module pur : le Gantt reste accessible (« Voir le Gantt »).
 */
import { end, type Task } from '../gantt/schedule'

export type OutlineState = 'done' | 'late' | 'current' | 'future'

export interface OutlineRow {
  id: string
  /** Code de la tâche (règle des codes courts, 1.2.1) */
  code?: string
  name: string
  kind: 'phase' | 'milestone' | 'task'
  /** Jours depuis l'origine du planning */
  start: number
  end: number
  progress: number
  state: OutlineState
  protected: boolean
  /** Jalon protégé : jours entre la date prévue et la date due (négatif : dépassée) */
  margin: number | null
}

/** `done` : éléments marqués atteints dans le planning (un jalon n'a pas d'avancement). */
export function planOutline(tasks: Task[], today: number, done: Set<string> = new Set()): OutlineRow[] {
  return tasks
    .filter((t) => t.isPhase || t.milestone)
    .map((t): OutlineRow => {
      const finish = t.milestone ? t.start : end(t)
      const progress = t.progress ?? 0
      const reached = progress >= 100 || done.has(t.id)
      const state: OutlineState = reached ? 'done' : finish < today ? 'late' : t.start <= today ? 'current' : 'future'
      return {
        id: t.id,
        code: t.code,
        name: t.name,
        kind: t.isPhase ? 'phase' : 'milestone',
        start: t.start,
        end: finish,
        progress,
        state,
        protected: Boolean(t.protected),
        margin: t.milestone && t.protected && t.due !== undefined ? t.due - t.start : null,
      }
    })
    .sort((a, b) => a.start - b.start || (a.kind === b.kind ? 0 : a.kind === 'phase' ? -1 : 1))
}

/** Prochain jalon non atteint (le premier dans le temps), pour l'en-tête de la liste. */
export function nextMilestone(rows: OutlineRow[]): OutlineRow | undefined {
  return rows.find((r) => r.kind === 'milestone' && r.state !== 'done')
}

/**
 * Tâches d'une phase, dans l'ordre du temps (étude gestion de projet, G1) : au téléphone, une
 * phase se déplie sur ses tâches, et une tâche ouvre sa fiche (avancement, échanges).
 */
export function phaseTasks(tasks: Task[], phaseId: string, today: number, done: Set<string> = new Set()): OutlineRow[] {
  return tasks
    .filter((t) => t.phaseId === phaseId && !t.isPhase && !t.milestone)
    .map((t): OutlineRow => {
      const finish = end(t)
      const progress = t.progress ?? 0
      const reached = progress >= 100 || done.has(t.id)
      const state: OutlineState = reached ? 'done' : finish < today ? 'late' : t.start <= today ? 'current' : 'future'
      return { id: t.id, code: t.code, name: t.name, kind: 'task', start: t.start, end: finish, progress, state, protected: false, margin: null }
    })
    .sort((a, b) => a.start - b.start || a.name.localeCompare(b.name))
}
