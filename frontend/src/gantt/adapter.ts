/**
 * Passage entre le planning de l'API (dates) et le Gantt (jours depuis une origine), et calcul
 * des changements à envoyer au serveur après une manipulation.
 */

import type { Plan, PlanChanges } from '../api'
import { FINISH_START, isAdvanced, linkOf, type Link, type Task } from './schedule'

const DAY = 86_400_000

const parse = (iso: string) => Date.parse(`${iso.slice(0, 10)}T00:00:00Z`)
const iso = (ms: number) => new Date(ms).toISOString().slice(0, 10)

/** Origine du calendrier : le lundi qui précède (ou est) le premier élément du planning. */
export function originOf(plan: Plan): number {
  // Les sprints passés d'un projet agile restent visibles dans la bande du planning
  const starts = [...plan.tasks.map((t) => t.start_date), ...(plan.sprints ?? []).map((s) => s.start_date)]
  const first = starts.length ? Math.min(...starts.map(parse)) : parse(plan.start_date ?? new Date().toISOString())
  const weekday = (new Date(first).getUTCDay() + 6) % 7 // lundi = 0
  return first - weekday * DAY
}

export const dayOf = (origin: number, date: string) => Math.round((parse(date) - origin) / DAY)
export const dateOf = (origin: number, day: number) => iso(origin + day * DAY)

export function toGantt(plan: Plan, origin: number): Task[] {
  const preds = new Map<string, string[]>()
  // Liens typés (0.4.0) : seuls ceux qui ne sont pas fin-début sans décalage sont portés
  const links = new Map<string, Record<string, Link>>()
  for (const d of plan.dependencies) {
    const link: Link = { type: d.link_type ?? 'FS', lag: d.lag_days ?? 0 }
    if (isAdvanced(link)) links.set(d.successor_id, { ...links.get(d.successor_id), [d.predecessor_id]: link })
  }
  const teams = new Map((plan.teams ?? []).map((t) => [t.id, t.name]))
  for (const d of plan.dependencies) preds.set(d.successor_id, [...(preds.get(d.successor_id) ?? []), d.predecessor_id])
  return plan.tasks.map((t) => {
    const start = dayOf(origin, t.start_date)
    const milestone = t.kind === 'milestone'
    return {
      id: t.id,
      name: t.name,
      ...(t.code ? { code: t.code } : {}),
      phaseId: t.parent_id ?? undefined,
      isPhase: t.kind === 'phase',
      start,
      duration: milestone ? 0 : dayOf(origin, t.end_date) - start + 1,
      deps: preds.get(t.id) ?? [],
      milestone,
      protected: t.protected,
      due: t.protected && t.due_date ? dayOf(origin, t.due_date) : undefined,
      vendor: t.vendor,
      ...(t.exceptional ? { exceptional: true } : {}),
      progress: t.progress,
      // Référence figée au lancement (N17) : la barre fantôme se dessine sous la barre réelle
      ...(t.ref_start && t.kind !== 'phase'
        ? { refStart: dayOf(origin, t.ref_start), refEnd: milestone ? dayOf(origin, t.ref_start) : dayOf(origin, t.ref_end ?? t.ref_start) + 1 }
        : {}),
      // 0.4.0 : liens typés, dates réelles, charge et équipe (colonnes au choix), seulement s'ils
      // existent : un planning simple garde la même forme qu'avant
      ...(links.has(t.id) ? { links: links.get(t.id) } : {}),
      ...(t.actual_start ? { actualStart: dayOf(origin, t.actual_start) } : {}),
      ...(t.actual_end ? { actualEnd: dayOf(origin, t.actual_end) } : {}),
      ...(t.effort ? { effort: t.effort } : {}),
      ...(t.team_id && teams.has(t.team_id) ? { team: teams.get(t.team_id) } : {}),
    }
  })
}

/** Index des liens existants, pour retrouver l'identifiant d'un lien à supprimer. */
export function dependencyIndex(plan: Plan): Map<string, string> {
  return new Map(plan.dependencies.map((d) => [`${d.predecessor_id}>${d.successor_id}`, d.id]))
}

/** Ce qui a changé entre deux états du Gantt, au format attendu par l'API. */
export function diffPlans(
  origin: number,
  before: Task[],
  after: Task[],
  depIds: Map<string, string>,
  label?: string,
): PlanChanges {
  const old = new Map(before.map((t) => [t.id, t]))
  const changes: PlanChanges = { updates: [], add_dependencies: [], remove_dependencies: [], label }

  for (const t of after) {
    const prev = old.get(t.id)
    if (!prev) continue
    const update: PlanChanges['updates'][number] = { id: t.id }
    if (t.name !== prev.name) update.name = t.name
    if (!t.isPhase) {
      if (t.start !== prev.start) update.start_date = dateOf(origin, t.start)
      if (!t.milestone && (t.start !== prev.start || t.duration !== prev.duration)) {
        update.end_date = dateOf(origin, t.start + t.duration - 1)
      }
      if ((t.progress ?? 0) !== (prev.progress ?? 0) && !t.milestone) update.progress = t.progress
    }
    // Dates réelles (0.4.0) : saisies, proposées par l'avancement, ou retirées (null)
    if (t.actualStart !== prev.actualStart) update.actual_start = t.actualStart === undefined ? null : dateOf(origin, t.actualStart)
    if (t.actualEnd !== prev.actualEnd) update.actual_end = t.actualEnd === undefined ? null : dateOf(origin, t.actualEnd)
    if (Object.keys(update).length > 1) changes.updates.push(update)

    const was = new Set(prev.deps)
    const now = new Set(t.deps)
    for (const p of now) {
      const link = linkOf(t, p)
      const old = was.has(p) ? linkOf(prev, p) : undefined
      // Un lien nouveau, ou dont le type ou le décalage change : le serveur le crée ou le modifie
      if (old && old.type === link.type && old.lag === link.lag) continue
      changes.add_dependencies.push(
        link === FINISH_START && !old
          ? { predecessor_id: p, successor_id: t.id }
          : { predecessor_id: p, successor_id: t.id, link_type: link.type, lag_days: link.lag },
      )
    }
    for (const p of was) {
      if (now.has(p)) continue
      const id = depIds.get(`${p}>${t.id}`)
      if (id) changes.remove_dependencies.push(id)
    }
  }
  return changes
}

export const isEmpty = (c: PlanChanges) =>
  !c.updates.length && !c.add_dependencies.length && !c.remove_dependencies.length

/**
 * Début d'une tâche ajoutée à une phase : aujourd'hui si la phase est en cours, sinon son début.
 * Partie du début d'une phase commencée il y a trois mois, la tâche à 0 % faisait chuter
 * l'avancement du projet (74 % → 49 %) dès qu'on posait sa fin (audit 0.1.18, chef de projet A1).
 */
export function newTaskDay(phase: { start: number; duration: number }, today: number): number {
  const last = phase.start + Math.max(phase.duration, 1) - 1
  // Cinq jours par défaut (serveur) : la tâche tient dans la phase sans en repousser la fin
  return today > phase.start && today <= last ? Math.max(phase.start, Math.min(today, last - 4)) : phase.start
}
