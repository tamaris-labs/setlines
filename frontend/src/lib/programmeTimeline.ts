/** Frise d'un programme (0.1.16, #381) : bornes de la frise et position des dates, sans écran. */

export interface TimelineMilestone {
  name: string
  date: string
  done: boolean
  late: boolean
}

export interface TimelineRow {
  id: string
  code?: string | null
  name: string
  kind: string
  status: string
  weather: 'calm' | 'swell' | 'rough' | null
  progress: number
  start_date: string | null
  end_date: string | null
  ref_start: string | null
  ref_end: string | null
  milestones: TimelineMilestone[]
}

export interface ProgrammeTimeline {
  rows: TimelineRow[]
  hidden: number
}

const DAY = 86_400_000
const toDay = (iso: string) => Math.floor(Date.parse(iso.slice(0, 10)) / DAY)
const isoOf = (d: number) => new Date(d * DAY).toISOString().slice(0, 10)

/** Du premier du mois de la date la plus ancienne au dernier jour du mois de la plus tardive. */
export function timelineRange(rows: TimelineRow[]): { start: string; end: string } | null {
  const days = rows
    .flatMap((r) => [r.start_date, r.end_date, r.ref_start, r.ref_end, ...r.milestones.map((m) => m.date)])
    .filter((d): d is string => Boolean(d))
    .map(toDay)
  if (!days.length) return null
  const first = new Date(Math.min(...days) * DAY)
  const last = new Date(Math.max(...days) * DAY)
  const start = Date.UTC(first.getUTCFullYear(), first.getUTCMonth(), 1) / DAY
  const end = Date.UTC(last.getUTCFullYear(), last.getUTCMonth() + 1, 0) / DAY
  return { start: isoOf(start), end: isoOf(end) }
}

/** Position d'une date sur la frise, en % (début du jour) ; `endOfDay` : fin du jour. */
export function placeOn(range: { start: string; end: string }, iso: string, endOfDay = false): number {
  const from = toDay(range.start)
  const span = toDay(range.end) + 1 - from
  const at = toDay(iso) + (endOfDay ? 1 : 0) - from
  return Math.min(100, Math.max(0, (at / span) * 100))
}

/** Premier jour de chaque mois de la frise, avec sa position (%). */
export function monthTicks(range: { start: string; end: string }): { iso: string; at: number }[] {
  const out: { iso: string; at: number }[] = []
  const end = toDay(range.end)
  const d = new Date(Date.parse(range.start))
  while (Math.floor(d.getTime() / DAY) <= end) {
    const iso = d.toISOString().slice(0, 10)
    out.push({ iso, at: placeOn(range, iso) })
    d.setUTCMonth(d.getUTCMonth() + 1)
  }
  return out
}

/** Libellés des mois sans chevauchement (0.1.16) : un mois sur `step` au-delà de sept, l'année
 *  sur le premier libellé et sur le premier libellé de chaque nouvelle année. Le trait de chaque
 *  mois reste. */
export function monthLabels(
  ticks: { iso: string; at: number }[],
  most = 7,
): { iso: string; at: number; month: number; year: number | null }[] {
  const step = Math.max(1, Math.ceil(ticks.length / most))
  let shown: number | null = null
  return ticks.map((t, i) => {
    const [y, m] = t.iso.split('-').map(Number)
    if (i % step !== 0) return { ...t, month: -1, year: null }
    const year = shown === y ? null : y
    shown = y
    return { ...t, month: m - 1, year }
  })
}
