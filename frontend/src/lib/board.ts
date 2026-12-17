/**
 * Kanban (écran E4) : les mêmes tâches que le Gantt, rangées par colonne. Même règle que le
 * serveur (app/agile/board.py) : une tâche sans colonne choisie se range selon son avancement, et
 * changer d'étape ajuste l'avancement. Module pur.
 */
import type { BoardColumn, BoardStage, Plan, PlanTask } from '../api'
import { tr } from './i18n'

export const DEFAULT_COLUMNS: BoardColumn[] = [
  { key: 'todo', label: tr('À faire'), stage: 'todo' },
  { key: 'doing', label: tr('En cours'), stage: 'doing' },
  { key: 'done', label: tr('Terminé'), stage: 'done' },
]

export const stageLabel: Record<BoardStage, string> = { todo: tr('À faire'), doing: tr('En cours'), done: tr('Terminé') }

const stageOf = (progress: number): BoardStage => (progress <= 0 ? 'todo' : progress >= 100 ? 'done' : 'doing')

export function columnOf(task: Pick<PlanTask, 'board_column' | 'progress'>, columns: BoardColumn[]): string {
  const stage = stageOf(task.progress)
  const chosen = columns.find((c) => c.key === task.board_column)
  if (chosen && chosen.stage === stage) return chosen.key
  return (columns.find((c) => c.stage === stage) ?? columns[0]).key
}

export function progressFor(stage: BoardStage, progress: number): number {
  if (stage === 'todo') return 0
  if (stage === 'done') return 100
  if (progress <= 0) return 10
  if (progress >= 100) return 90
  return progress
}

export interface Card {
  task: PlanTask
  phase: string | null
  /** Code de la phase (« T-3 »), en gris devant son nom */
  phaseCode?: string | null
  team: string | null
  company: string | null
  /** Personne affectée (compte) */
  person: string | null
  /** Échéance dépassée et tâche non terminée */
  late: boolean
}

export interface Lane {
  column: BoardColumn
  cards: Card[]
}

/** Colonnes et cartes, triées par échéance ; filtre facultatif par phase. */
export function lanes(plan: Plan, today: string, phaseId: string | null = null): Lane[] {
  const columns = plan.board_columns.length ? plan.board_columns : DEFAULT_COLUMNS
  const names = new Map([...plan.teams, ...plan.companies].map((x) => [x.id, x.name]))
  const phases = new Map(plan.tasks.filter((t) => t.kind === 'phase').map((t) => [t.id, t]))
  const people = new Map((plan.people ?? []).map((x) => [x.id, x.name]))
  const cards = plan.tasks
    .filter((t) => t.kind === 'task' && (!phaseId || t.parent_id === phaseId))
    .map<Card>((t) => ({
      task: t,
      phase: t.parent_id ? (phases.get(t.parent_id)?.name ?? null) : null,
      phaseCode: t.parent_id ? phases.get(t.parent_id)?.code : null,
      team: t.team_id ? (names.get(t.team_id) ?? null) : null,
      company: t.company_id ? (names.get(t.company_id) ?? null) : t.vendor ? tr('Prestataire') : null,
      person: t.assignee_id ? (people.get(t.assignee_id) ?? null) : null,
      late: t.progress < 100 && t.end_date < today,
    }))
    .sort((a, b) => a.task.end_date.localeCompare(b.task.end_date) || a.task.sort_order - b.task.sort_order)
  return columns.map((column) => ({ column, cards: cards.filter((c) => columnOf(c.task, columns) === column.key) }))
}

/** La tâche que `after` a en plus de `before` : la carte qu'on vient de créer. */
export const addedTask = (before: Pick<Plan, 'tasks'>, after: Pick<Plan, 'tasks'>) => after.tasks.find((t) => !before.tasks.some((x) => x.id === t.id))

/** Colonne voisine (flèches du clavier) ; null en bout de tableau. */
export function neighbour(columns: BoardColumn[], key: string, step: -1 | 1): BoardColumn | null {
  const i = columns.findIndex((c) => c.key === key)
  return columns[i + step] ?? null
}

/** Clé lisible et unique pour une colonne ajoutée : « en-recette », « en-recette-2 »… */
export function keyFor(label: string, taken: string[]): string {
  const base =
    label
      .normalize('NFD')
      .replace(/[̀-ͯ]/g, '')
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, '-')
      .replace(/^-|-$/g, '')
      .slice(0, 30) || 'colonne'
  let key = base
  for (let i = 2; taken.includes(key); i++) key = `${base}-${i}`
  return key
}

/** Même contrôle que le serveur : 2 à 8 colonnes, les trois étapes présentes. */
export function columnsError(columns: BoardColumn[]): string | null {
  if (columns.length < 2 || columns.length > 8) return tr('Entre 2 et 8 colonnes')
  if (columns.some((c) => !c.label.trim())) return tr('Chaque colonne a un nom')
  const stages = new Set(columns.map((c) => c.stage))
  if (!(['todo', 'doing', 'done'] as const).every((s) => stages.has(s)))
    return tr('Il faut au moins une colonne « à faire », une « en cours » et une « terminé »')
  return null
}

/** Limite d'en-cours atteinte : la colonne n'accepte plus de carte (Kanban, lot BE). */
export const full = (lane: Lane) => Boolean(lane.column.limit && lane.cards.length >= lane.column.limit)

/**
 * Tirer : la prochaine carte est la première de la première colonne « à faire » ; elle va dans
 * la première colonne « en cours » qui a de la place. Null s'il n'y a rien à tirer ou plus de
 * place. Avec `me` (0.2.1, F2) : seulement une carte libre ou la sienne, jamais celle d'un autre ;
 * `take` dit qu'elle est libre et que la tirer la prend.
 */
export function nextPull(board: Lane[], me?: string | null): { card: Card; to: BoardColumn; take: boolean } | null {
  const mine = (c: Card) => me === undefined || !c.task.assignee_id || c.task.assignee_id === me
  const card = board.filter((l) => l.column.stage === 'todo').flatMap((l) => l.cards).find(mine)
  const to = board.find((l) => l.column.stage === 'doing' && !full(l))
  return card && to ? { card, to: to.column, take: Boolean(me && !card.task.assignee_id) } : null
}

/**
 * Mesures du flux, lues sur le planning (sans historique des déplacements) : cartes en cours,
 * cartes finies dont la fin tombe dans les 30 derniers jours, âge moyen des cartes en cours
 * depuis leur début.
 */
export function flow(board: Lane[], today: string): { wip: number; limit: number | null; done30: number; age: number | null } {
  const doing = board.filter((l) => l.column.stage === 'doing')
  const cards = doing.flatMap((l) => l.cards)
  const limits = doing.map((l) => l.column.limit ?? null)
  const limit = limits.every((x) => x) ? limits.reduce<number>((s, x) => s + (x ?? 0), 0) : null
  const since = new Date(new Date(today).getTime() - 30 * 86_400_000).toISOString().slice(0, 10)
  const done30 = board
    .filter((l) => l.column.stage === 'done')
    .flatMap((l) => l.cards)
    .filter((c) => c.task.end_date >= since && c.task.end_date <= today).length
  const days = cards.map((c) => Math.max(0, Math.round((new Date(today).getTime() - new Date(c.task.start_date).getTime()) / 86_400_000)))
  return { wip: cards.length, limit, done30, age: days.length ? Math.round(days.reduce((s, d) => s + d, 0) / days.length) : null }
}
