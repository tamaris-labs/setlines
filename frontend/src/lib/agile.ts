/**
 * Agilité (lot L9) : regroupements du backlog et du sprint, tracés des graphiques, support de
 * review. Module pur : les écrans, le PDF et le PowerPoint s'appuient dessus.
 */
import type { AgileData, SprintItem, StoryItem, StoryKind, StoryStatus } from '../api'
import { frDate, type Slide } from './instances'
import { tr } from './i18n'

export const statusLabel: Record<StoryStatus, string> = { todo: tr('À faire'), doing: tr('En cours'), done: tr('Fini') }
export const kindLabel: Record<StoryKind, string> = { story: tr('Story'), bug: tr('Anomalie'), tech: tr('Tâche technique') }
export const retroLabel = { keep: tr('Garder'), stop: tr('Arrêter'), start: tr('Commencer'), action: tr('Actions') } as const

/** « 1 pt », « 3 pts » (audit du 16/11) */
export const pts = (n: number) => (n === 1 ? tr('1 pt') : tr('{n} pts', { n }))

/**
 * Applique un changement du backlog et du sprint puis rafraîchit l'écran. La promesse dit s'il a
 * réussi (l'échec est déjà notifié) : une fenêtre l'attend avant de se fermer (0.7.2).
 */
export type Run = (fn: () => Promise<AgileData>) => Promise<boolean>

/** Backlog : ce qui n'est dans aucun sprint et pas fini, par priorité. */
export function backlogOf(stories: StoryItem[]): StoryItem[] {
  return stories.filter((s) => !s.sprint_id && s.status !== 'done').sort((a, b) => a.rank - b.rank)
}

export function boardOf(stories: StoryItem[], sprintId: string | null): Record<StoryStatus, StoryItem[]> {
  const mine = stories.filter((s) => s.sprint_id === sprintId).sort((a, b) => a.rank - b.rank)
  return {
    todo: mine.filter((s) => s.status === 'todo'),
    doing: mine.filter((s) => s.status === 'doing'),
    done: mine.filter((s) => s.status === 'done'),
  }
}

export const pointsOf = (stories: StoryItem[]) => stories.reduce((s, x) => s + (x.points ?? 0), 0)

/** Déplace un élément d'une liste d'identifiants (↑ ↓ du backlog). */
/** Glisser-déposer (lot CF) : `id` placé juste avant `before` (ou à la fin). */
export function placeBefore(ids: string[], id: string, before: string | null): string[] {
  const rest = ids.filter((x) => x !== id)
  const i = before === null ? rest.length : rest.indexOf(before)
  return [...rest.slice(0, i < 0 ? rest.length : i), id, ...rest.slice(i < 0 ? rest.length : i)]
}

export function moveId(ids: string[], id: string, step: -1 | 1): string[] {
  const i = ids.indexOf(id)
  const j = i + step
  if (i < 0 || j < 0 || j >= ids.length) return ids
  const next = [...ids]
  ;[next[i], next[j]] = [next[j], next[i]]
  return next
}

// --- Graphiques ---

export interface Frame {
  width: number
  height: number
  pad: { top: number; right: number; bottom: number; left: number }
}

export function scale(domain: [number, number], range: [number, number]) {
  const [a, b] = domain
  const [c, d] = range
  return (v: number) => (b === a ? c : c + ((v - a) / (b - a)) * (d - c))
}

/** Tracé d'une série ; les valeurs vides interrompent la ligne (jours à venir). */
export function linePath(values: (number | null)[], frame: Frame, max: number): string {
  const { width, height, pad } = frame
  const x = scale([0, Math.max(values.length - 1, 1)], [pad.left, width - pad.right])
  const y = scale([0, max || 1], [height - pad.bottom, pad.top])
  let out = ''
  let pen = false
  values.forEach((v, i) => {
    if (v === null) {
      pen = false
      return
    }
    out += `${pen ? 'L' : 'M'}${x(i).toFixed(1)} ${y(v).toFixed(1)} `
    pen = true
  })
  return out.trim()
}

/** Aires empilées du flux cumulé (fini en bas, puis en cours, puis à faire). */
export function stackedAreas(rows: { todo: number; doing: number; done: number }[], frame: Frame): Record<StoryStatus, string> {
  const { width, height, pad } = frame
  const max = Math.max(1, ...rows.map((r) => r.todo + r.doing + r.done))
  const x = scale([0, Math.max(rows.length - 1, 1)], [pad.left, width - pad.right])
  const y = scale([0, max], [height - pad.bottom, pad.top])
  const layer = (low: (r: (typeof rows)[number]) => number, high: (r: (typeof rows)[number]) => number) => {
    if (!rows.length) return ''
    const top = rows.map((r, i) => `${i ? 'L' : 'M'}${x(i).toFixed(1)} ${y(high(r)).toFixed(1)}`).join(' ')
    const bottom = rows
      .map((r, i) => [x(i), y(low(r))] as const)
      .reverse()
      .map(([px, py]) => `L${px.toFixed(1)} ${py.toFixed(1)}`)
      .join(' ')
    return `${top} ${bottom} Z`
  }
  return {
    done: layer(() => 0, (r) => r.done),
    doing: layer((r) => r.done, (r) => r.done + r.doing),
    todo: layer((r) => r.done + r.doing, (r) => r.done + r.doing + r.todo),
  }
}

/** Graduations « jolies » pour un axe de 0 à max. */
export function ticks(max: number, count = 4): number[] {
  if (max <= 0) return [0]
  const raw = max / count
  const magnitude = 10 ** Math.floor(Math.log10(raw))
  const step = [1, 2, 5, 10].map((m) => m * magnitude).find((s) => s >= raw) ?? raw
  const out = []
  for (let v = 0; v <= max + 1e-9; v += step) out.push(Math.round(v * 100) / 100)
  return out
}

// --- Review ---

/** Support de review d'un sprint : objectif, fini, pas fini, chiffres. */
export function reviewSlides(sprint: SprintItem, stories: StoryItem[], project: string, velocity: number | null): Slide[] {
  // À la clôture, ce qui n'est pas fini retourne au backlog : il reste les stories finies
  const mine = stories.filter((s) => s.sprint_id === sprint.id)
  const done = mine.filter((s) => s.status === 'done')
  const open = mine.filter((s) => s.status !== 'done')
  const committed = sprint.committed_points ?? pointsOf(mine)
  const finished = sprint.done_points ?? pointsOf(done)
  return [
    {
      title: tr('Review · {name}', { name: sprint.name }),
      lines: [
        { text: project },
        { text: tr('Du {frDate} au {frDate2}', { frDate: frDate(sprint.start_date), frDate2: frDate(sprint.end_date) }), tone: 'muted' },
        ...(sprint.goal ? [{ text: tr('Objectif : {goal}', { goal: sprint.goal }) }] : []),
      ],
    },
    {
      title: tr('En chiffres'),
      lead: [
        { value: `${finished} / ${committed}`, label: tr('Points finis / engagés'), tone: finished >= committed ? 'calm' : finished >= committed * 0.8 ? 'swell' : 'rough' },
        { value: `${done.length}`, label: tr('Stories finies') },
        { value: velocity === null ? '—' : `${velocity}`, label: tr('Vélocité moyenne') },
      ],
      lines: [],
    },
    {
      title: tr('Ce qui est fini'),
      lines: done.map((s) => ({ text: s.title, aside: `${s.points ?? '?'} pts`, tone: 'calm' as const })),
      empty: tr('Rien de fini sur ce sprint.'),
    },
    {
      title: tr('Ce qui n’est pas fini'),
      lines: open.map((s) => ({ text: s.title, aside: tr('{v} pts · {toLowerCase}', { v: s.points ?? '?', toLowerCase: statusLabel[s.status].toLowerCase() }), tone: 'swell' as const })),
      empty: tr('Tout est fini.'),
    },
  ]
}

// --- Enchaîner les sprints et les Lull (cahier des charges 8 quater) ---

/** Durées proposées par défaut, en jours calendaires, fin incluse : modifiables à la création. */
export const DEFAULT_DAYS = { sprint: 14, lull: 5 } as const

const DAY = 86_400_000
const ms = (iso: string) => Date.parse(`${iso.slice(0, 10)}T00:00:00Z`)
export const addDays = (iso: string, days: number) => new Date(ms(iso) + days * DAY).toISOString().slice(0, 10)

/** Nombre de jours ouvrés (lundi à vendredi) entre deux dates incluses. */
export function workingDays(start: string, end: string): number {
  let n = 0
  for (let t = ms(start); t <= ms(end); t += DAY) {
    const d = new Date(t).getUTCDay()
    if (d !== 0 && d !== 6) n++
  }
  return n
}

/** Dernière période (sprint ou Lull), quel que soit l'ordre reçu. */
export function lastPeriod<T extends { end_date: string }>(periods: T[]): T | null {
  return periods.reduce<T | null>((last, p) => (!last || p.end_date > last.end_date ? p : last), null)
}

/** Période proposée : elle commence le lendemain de la dernière, ou aujourd'hui s'il n'y en a pas. */
export function nextPeriod(periods: { end_date: string }[], days: number, today: string): { start: string; end: string } {
  const last = lastPeriod(periods)
  const start = last ? addDays(last.end_date, 1) : today
  return { start, end: addDays(start, Math.max(days, 1) - 1) }
}

/** Période existante qui chevauche les dates proposées, s'il y en a une. */
export function overlapping<T extends { start_date: string; end_date: string }>(periods: T[], start: string, end: string): T | null {
  return periods.find((p) => p.start_date <= end && start <= p.end_date) ?? null
}

/** Une période pas encore démarrée se replanifie (nom, dates) ; démarrée, ses dates font foi. */
export const canReschedule = (p: { status: string }) => p.status === 'planned'

/**
 * Nouvelles dates d'une période existante : le message qui empêche de les enregistrer (fin
 * avant le début, chevauchement d'une autre période), ou null si elles conviennent. La période
 * elle-même ne compte pas comme chevauchement.
 */
export function rescheduleProblem<T extends { id: string; name: string; start_date: string; end_date: string }>(
  periods: T[],
  id: string,
  start: string,
  end: string,
): string | null {
  if (!start || !end) return tr('Indiquez le début et la fin.')
  if (end < start) return tr('La fin précède le début.')
  const clash = overlapping(
    periods.filter((p) => p.id !== id),
    start,
    end,
  )
  return clash ? tr('Ces dates chevauchent {name}.', { name: clash.name }) : null
}
