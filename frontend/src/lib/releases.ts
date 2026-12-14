/**
 * Prévision des livraisons d'un projet Scrum (lot CD), module pur : pour chaque jalon de
 * livraison, les points restants des épics qui le visent, et le sprint où ils seraient finis au
 * rythme de la vélocité moyenne. Les livraisons se suivent : les points des livraisons
 * précédentes passent avant (`ahead`), sinon chacune paraît finie au prochain sprint (audit Scrum
 * du 12 novembre).
 */
export type ForecastStory = { epic_id?: string | null; points: number | null; status: 'todo' | 'doing' | 'done' }
export type ForecastSprint = { start_date: string; end_date: string; kind: string; status: string }

export interface ReleaseForecast {
  epics: number
  epicsDone: number
  remaining: number
  /** Date de fin du sprint où le reste serait fini ; null sans vélocité */
  reach: string | null
  /** Semaines d'avance (négatif) ou de retard (positif) sur la date du jalon */
  lateWeeks: number | null
}

const DAY = 86_400_000
const iso = (t: number) => new Date(t).toISOString().slice(0, 10)

/** Prévisions de livraisons datées, dans l'ordre : chacune après le reste des précédentes. */
export function forecastAll(
  releases: { id: string; date: string; epicIds: string[] }[],
  stories: ForecastStory[],
  sprints: ForecastSprint[],
  velocity: number | null,
  today: string,
): Map<string, ReleaseForecast> {
  const out = new Map<string, ReleaseForecast>()
  let ahead = 0
  for (const r of [...releases].sort((a, b) => a.date.localeCompare(b.date))) {
    const f = forecast(r.date, r.epicIds, stories, sprints, velocity, today, ahead)
    out.set(r.id, f)
    ahead += f.remaining
  }
  return out
}

export function forecast(
  releaseDate: string,
  epicIds: string[],
  stories: ForecastStory[],
  sprints: ForecastSprint[],
  velocity: number | null,
  today: string,
  ahead = 0,
): ReleaseForecast {
  const mine = stories.filter((s) => s.epic_id && epicIds.includes(s.epic_id))
  const remaining = mine.filter((s) => s.status !== 'done').reduce((n, s) => n + (s.points ?? 0), 0)
  const epicsDone = epicIds.filter((id) => {
    const of = mine.filter((s) => s.epic_id === id)
    return of.length > 0 && of.every((s) => s.status === 'done')
  }).length
  const base = { epics: epicIds.length, epicsDone, remaining }
  if (remaining === 0) return { ...base, reach: today, lateWeeks: null }
  if (!velocity) return { ...base, reach: null, lateWeeks: null }
  const real = sprints.filter((s) => s.kind === 'sprint').sort((a, b) => a.start_date.localeCompare(b.start_date))
  const current = real.find((s) => s.start_date <= today && today <= s.end_date) ?? real.filter((s) => s.end_date < today).pop()
  const length = current ? Date.parse(current.end_date) - Date.parse(current.start_date) + DAY : 14 * DAY
  const from = current ? Date.parse(current.end_date) : Date.parse(today)
  const sprintsNeeded = Math.ceil((ahead + remaining) / velocity)
  const reach = iso(from + (sprintsNeeded - 1) * length)
  const lateWeeks = Math.round((Date.parse(reach) - Date.parse(releaseDate)) / (7 * DAY))
  return { ...base, reach, lateWeeks }
}
