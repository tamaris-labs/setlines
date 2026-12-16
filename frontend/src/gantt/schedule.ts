import { tr } from '../lib/i18n'
import { currentCalendar, lastDay, nextWorking, shiftWorking, workingLength, type WorkCalendar } from './workCalendar'
/**
 * Logique de planification du Gantt, sans interface : testable à part.
 *
 * Les dates sont des jours entiers comptés depuis le début du projet. Un lien est fin-début par
 * défaut ; il peut être début-début, fin-fin ou début-fin, avec un décalage en jours ouvrés,
 * négatif pour une avance (0.4.0). Jumeau de `backend/app/planning/schedule.py`, qui fait foi.
 */

/** Types de lien de MS Project ; l'écran les écrit FD, DD, FF, DF. */
export type LinkType = 'FS' | 'SS' | 'FF' | 'SF'
export interface Link {
  type: LinkType
  lag: number
}
export const FINISH_START: Link = { type: 'FS', lag: 0 }

export interface Task {
  id: string
  name: string
  /** Code lisible (0.8.4), seulement s'il existe */
  code?: string
  /** Phase parente ; une phase n'a pas de parent et sa durée se déduit de ses tâches. */
  phaseId?: string
  isPhase?: boolean
  start: number
  duration: number
  /** Prédécesseurs. */
  deps: string[]
  /** Type et décalage du lien de chaque prédécesseur ; absent : fin-début sans décalage. */
  links?: Record<string, Link>
  /** Début et fin réels (0.4.0), premier et dernier jour ; absents tant que non saisis. */
  actualStart?: number
  actualEnd?: number
  /** Charge prévue (j/h) et équipe : colonnes au choix du tableur (0.4.0), en lecture */
  effort?: number
  team?: string
  milestone?: boolean
  /** Jalon contractuel ou réglementaire : date protégée. */
  protected?: boolean
  /** Date due d'un jalon protégé ; le dépasser déclenche une alerte. */
  due?: number
  vendor?: boolean
  /** Intervention exceptionnelle (1.1.8) : jours calendaires, même un week-end */
  exceptional?: boolean
  progress?: number
  /** Référence figée au lancement (N17) : premier jour et lendemain du dernier (jalon : égaux) */
  refStart?: number
  refEnd?: number
}

export const end = (t: Task) => t.start + t.duration

/** Lien de `pred` vers `t` : fin-début sans décalage tant qu'on n'a rien précisé. */
export const linkOf = (t: Task, pred: string): Link => t.links?.[pred] ?? FINISH_START

/** Un lien autre que fin-début sans décalage : le planning sort du cas simple (plan § 9). */
export const isAdvanced = (l: Link) => l.type !== 'FS' || l.lag !== 0

/**
 * Premier début permis par les liens (0.4.0), jumeau de `earliest_start` du serveur. Sans
 * calendrier, en jours calendaires : fin-début `début ≥ fin(préd.) + décalage`, début-début
 * `début ≥ début(préd.) + décalage`, fin-fin `fin ≥ fin(préd.) + décalage`, début-fin
 * `fin ≥ début(préd.) + décalage` (fins exclusives). Avec le calendrier (tâche seulement), le
 * décalage se compte en jours ouvrés et la tâche garde `length` jours ouvrés.
 */
function earliestStart(
  task: Task,
  preds: readonly (readonly [Task, Link])[],
  calendar: WorkCalendar | null,
  length = 1,
): number {
  const worked = task.milestone || task.exceptional ? null : calendar
  let best: number | undefined
  for (const [pred, link] of preds) {
    const anchor = link.type[0] === 'S' ? pred.start : end(pred)
    const bound = calendar ? shiftWorking(calendar, anchor, link.lag) : anchor + link.lag
    let start: number
    if (link.type[1] === 'S') start = worked ? nextWorking(worked, bound) : bound
    else if (worked) start = shiftWorking(worked, bound, -length)
    else start = bound - task.duration
    if (best === undefined || start > best) best = start
  }
  return best ?? task.start
}

export class CycleError extends Error {
  constructor(public taskId: string) {
    super(tr('Dépendance circulaire autour de {taskId}', { taskId }))
  }
}

/** Ordre topologique des tâches (prédécesseurs d'abord) ; lève CycleError en cas de boucle. */
function topoOrder(tasks: Task[]): Task[] {
  const byId = new Map(tasks.map((t) => [t.id, t]))
  const state = new Map<string, 'visiting' | 'done'>()
  const out: Task[] = []
  const visit = (t: Task) => {
    const s = state.get(t.id)
    if (s === 'done') return
    if (s === 'visiting') throw new CycleError(t.id)
    state.set(t.id, 'visiting')
    for (const d of t.deps) {
      const pred = byId.get(d)
      if (pred) visit(pred)
    }
    state.set(t.id, 'done')
    out.push(t)
  }
  tasks.forEach(visit)
  return out
}

/**
 * Recalcule les phases : elles couvrent exactement leurs tâches. `only` (0.4.1) : les seules
 * phases à recalculer ; les enfants sont regroupés en un passage (1 000 tâches, 20 phases).
 */
function recomputePhases(tasks: Task[], only?: ReadonlySet<string>): Task[] {
  const byPhase = new Map<string, Task[]>()
  for (const c of tasks) {
    if (!c.phaseId) continue
    const list = byPhase.get(c.phaseId)
    if (list) list.push(c)
    else byPhase.set(c.phaseId, [c])
  }
  return tasks.map((t) => {
    if (!t.isPhase || (only && !only.has(t.id))) return t
    const children = byPhase.get(t.id) ?? []
    if (!children.length) return t
    const start = Math.min(...children.map((c) => c.start))
    const finish = Math.max(...children.map(end))
    const weight = children.reduce((s, c) => s + c.duration, 0) || 1
    const progress = Math.round(
      children.reduce((s, c) => s + (c.progress ?? 0) * c.duration, 0) / weight,
    )
    return { ...t, start, duration: finish - start, progress }
  })
}

/**
 * Pousse les successeurs pour respecter les dépendances. Ne tire jamais une tâche vers l'arrière :
 * avancer une tâche ne déplace pas ce qui la suit, la retarder repousse la suite.
 */
export function propagate(
  tasks: Task[],
  calendar: WorkCalendar | null = currentCalendar(),
  moved?: ReadonlySet<string>,
): Task[] {
  const next = new Map(tasks.map((t) => [t.id, { ...t }]))
  // Saisie par fenêtre (0.4.1) : seuls ce qui bouge et ses successeurs se recalculent ; le reste
  // d'un planning déjà recalé respecte ses liens. Sans `moved` : tout le planning.
  const scope = moved ? successorsOf(tasks, moved) : null
  for (const t of topoOrder(tasks.filter((x) => !x.isPhase && (!scope || scope.has(x.id))))) {
    const current = next.get(t.id)!
    const preds = current.deps.flatMap((d) => {
      const p = next.get(d)
      return p ? [[p, linkOf(current, d)] as const] : []
    })
    if (!preds.length) continue
    // Calendrier ouvré (P15) : une tâche poussée démarre un jour ouvré et garde sa durée en jours ouvrés
    // Une intervention exceptionnelle (1.1.8) se décale en jours calendaires
    const worked = current.milestone || current.exceptional ? null : calendar
    const length = worked ? workingLength(worked, current.start, current.start + current.duration - 1) : 1
    const earliest = earliestStart(current, preds, calendar, length)
    if (current.start < earliest) {
      if (worked) {
        current.start = earliest
        current.duration = lastDay(worked, earliest, length) - earliest + 1
      } else {
        current.start = earliest
      }
    }
  }
  const out = tasks.map((t) => next.get(t.id)!)
  if (!scope) return recomputePhases(out)
  const phases = new Set<string>()
  for (const id of scope) {
    const phase = next.get(id)?.phaseId
    if (phase) phases.add(phase)
  }
  return recomputePhases(out, phases)
}

/**
 * Éléments à recalculer quand `moved` bouge (0.4.1, saisie par fenêtre) : eux et tout ce qui en
 * dépend, de proche en proche. Jumeau de `successors_of` (`planning/schedule.py`).
 */
export function successorsOf(tasks: readonly Task[], moved: ReadonlySet<string>): Set<string> {
  const after = new Map<string, string[]>()
  for (const t of tasks) {
    for (const d of t.deps) {
      const list = after.get(d)
      if (list) list.push(t.id)
      else after.set(d, [t.id])
    }
  }
  const out = new Set(moved)
  const stack = [...moved]
  while (stack.length) {
    for (const s of after.get(stack.pop()!) ?? []) {
      if (!out.has(s)) {
        out.add(s)
        stack.push(s)
      }
    }
  }
  return out
}

export function moveTask(tasks: Task[], id: string, start: number): Task[] {
  const moved = tasks.map((t) => (t.id === id && !t.isPhase ? { ...t, start: Math.max(0, start) } : t))
  return propagate(moved, currentCalendar(), new Set([id]))
}

/**
 * Déplacement groupé (0.4.0) : les tâches et jalons choisis glissent ensemble du même nombre de
 * jours, puis un seul calcul recale la suite ; un seul enregistrement, un seul retour arrière.
 */
export function moveTasks(tasks: Task[], ids: ReadonlySet<string>, delta: number): Task[] {
  const chosen = tasks.filter((t) => ids.has(t.id) && !t.isPhase)
  if (!chosen.length || !delta) return tasks
  const shift = Math.max(delta, -Math.min(...chosen.map((c) => c.start)))
  const moved = tasks.map((t) => (ids.has(t.id) && !t.isPhase ? { ...t, start: t.start + shift } : t))
  return propagate(moved, currentCalendar(), new Set(chosen.map((c) => c.id)))
}

/**
 * Avancement saisi (0.4.0), jumeau de la règle du serveur (`planning/plan.py`) : avec une référence
 * figée, quitter 0 % propose le début réel (aujourd'hui), atteindre 100 % la fin réelle (et le
 * début, s'il manque). Une date déjà saisie n'est jamais remplacée ; toutes restent modifiables.
 */
export function withProgress(task: Task, progress: number, today: number): Task {
  const next: Task = { ...task, progress }
  if (task.refStart === undefined || task.isPhase || task.milestone) return next
  if (progress === 100 && (task.progress ?? 0) < 100 && next.actualEnd === undefined) {
    next.actualEnd = today
    if (next.actualStart === undefined) next.actualStart = Math.min(task.start, today)
  }
  if ((task.progress ?? 0) === 0 && progress > 0 && next.actualStart === undefined) next.actualStart = today
  return next
}

export function resizeTask(tasks: Task[], id: string, duration: number): Task[] {
  const resized = tasks.map((t) => (t.id === id && !t.isPhase && !t.milestone ? { ...t, duration: Math.max(1, duration) } : t))
  return propagate(resized, currentCalendar(), new Set([id]))
}

/** Déplace une phase entière : toutes ses tâches glissent du même nombre de jours. */
export function movePhase(tasks: Task[], phaseId: string, delta: number): Task[] {
  const children = tasks.filter((t) => t.phaseId === phaseId)
  const shift = Math.max(delta, -Math.min(...children.map((c) => c.start)))
  const moved = tasks.map((t) => (t.phaseId === phaseId ? { ...t, start: t.start + shift } : t))
  return propagate(moved, currentCalendar(), new Set(children.map((c) => c.id)))
}

export function addDependency(tasks: Task[], from: string, to: string): Task[] {
  if (from === to) return tasks
  const candidate = tasks.map((t) => (t.id === to && !t.deps.includes(from) ? { ...t, deps: [...t.deps, from] } : t))
  topoOrder(candidate) // lève CycleError si le lien crée une boucle
  return propagate(candidate)
}

/**
 * Prédécesseurs saisis dans le tableur (N17) : remplace la liste de l'élément, refuse une boucle
 * (CycleError) et repousse la suite comme un lien tiré à la souris.
 */
export function setPredecessors(
  tasks: Task[],
  id: string,
  preds: string[],
  links: Record<string, Link> = {},
): Task[] {
  const wanted = [...new Set(preds.filter((p) => p !== id))]
  // Seuls les liens avancés se gardent : un fin-début sans décalage est le cas par défaut
  const kept = Object.fromEntries(wanted.filter((p) => links[p] && isAdvanced(links[p])).map((p) => [p, links[p]]))
  const candidate = tasks.map((t) => {
    if (t.id !== id) return t
    const rest: Task = { ...t, deps: wanted }
    delete rest.links
    return Object.keys(kept).length ? { ...rest, links: kept } : rest
  })
  topoOrder(candidate)
  return propagate(candidate)
}

/** Écart de fin à la référence, en jours (positif : en retard) ; undefined sans référence. */
export function referenceGap(t: Task): number | undefined {
  if (t.refEnd === undefined || t.isPhase) return undefined
  return end(t) - t.refEnd
}

/**
 * Tâches sans marge : tout retard sur elles retarde la fin du projet. Les quatre types de lien et
 * leur décalage comptent (0.4.0), en jours calendaires : le chemin se lit, il ne recale rien.
 */
export function criticalPath(tasks: Task[]): Set<string> {
  const work = tasks.filter((t) => !t.isPhase)
  if (!work.length) return new Set()
  const order = topoOrder(work)
  const finish = Math.max(...work.map(end))
  const successors = new Map<string, Task[]>()
  for (const t of work) for (const d of t.deps) successors.set(d, [...(successors.get(d) ?? []), t])
  const lateStart = new Map<string, number>()
  for (const t of [...order].reverse()) {
    const succ = successors.get(t.id) ?? []
    // Fin au plus tard de `t` que permet chaque successeur, selon le type du lien
    const bounds = succ.map((s) => {
      const { type, lag } = linkOf(s, t.id)
      const ls = lateStart.get(s.id)!
      const point = type[1] === 'S' ? ls : ls + s.duration
      return point - lag + (type[0] === 'S' ? t.duration : 0)
    })
    const lateFinish = bounds.length ? Math.min(finish, ...bounds) : finish
    lateStart.set(t.id, lateFinish - t.duration)
  }
  return new Set(work.filter((t) => lateStart.get(t.id) === t.start).map((t) => t.id))
}

/** Jalons protégés dont la date prévue dépasse la date due. */
export function brokenMilestones(tasks: Task[]): Task[] {
  return tasks.filter((t) => t.protected && t.due !== undefined && t.start > t.due)
}

/** Historique pour Ctrl+Z / Ctrl+Maj+Z. */
export interface History<T> {
  past: T[]
  present: T
  future: T[]
}

export const history = {
  init<T>(present: T): History<T> {
    return { past: [], present, future: [] }
  },
  push<T>(h: History<T>, next: T, limit = 100): History<T> {
    if (next === h.present) return h
    return { past: [...h.past, h.present].slice(-limit), present: next, future: [] }
  },
  undo<T>(h: History<T>): History<T> {
    if (!h.past.length) return h
    return { past: h.past.slice(0, -1), present: h.past[h.past.length - 1], future: [h.present, ...h.future] }
  },
  redo<T>(h: History<T>): History<T> {
    if (!h.future.length) return h
    return { past: [...h.past, h.present], present: h.future[0], future: h.future.slice(1) }
  },
}
