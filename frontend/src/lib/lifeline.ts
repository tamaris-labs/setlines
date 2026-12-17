/**
 * Frise de vie d'un projet (revue du design, 0.1.18, synthèse C) : du début à la fin, ce qui est
 * fait, aujourd'hui, les décisions, les arbitrages en attente, les jalons et la fin projetée.
 * Module pur : il place des repères et range leurs libellés, sans rien lire d'autre que ce que la
 * fiche et la projection ont déjà donné à la personne.
 */

const at = (iso: string) => Date.parse(`${iso.slice(0, 10)}T00:00:00Z`)

export type LifeTone = 'done' | 'ink' | 'swell' | 'rough'

export interface LifeEvent {
  key: string
  /** Jalon (losange, sous la ligne) ou décision et arbitrage (rond, au-dessus) */
  kind: 'milestone' | 'decision'
  /** Code de l'objet (« T-4 ») : infobulle et liste ; le libellé dessiné garde sa largeur */
  code?: string | null
  label: string
  date: string
  tone: LifeTone
  href?: string
  /** Texte complet, en infobulle (question d'un arbitrage, par exemple) */
  title?: string
}

export interface LifeMark extends LifeEvent {
  /** Position sur la ligne, de 0 à 1 */
  at: number
  /** Rang du libellé dans sa voie : 0 au plus près de la ligne ; null quand il n'a pas de place */
  row: number | null
  align: 'start' | 'center' | 'end'
}

export interface Life {
  start: string
  /** Fin de l'échelle : la fin prévue, ou plus loin si la fin projetée ou un repère la dépasse */
  scaleEnd: string
  /** Fin prévue, de 0 à 1 sur l'échelle */
  end: number
  /** Part de la ligne déjà faite : l'avancement rapporté à la durée prévue */
  done: number
  today: number | null
  /** Fin projetée quand elle dépasse la fin prévue */
  forecast: number | null
  marks: LifeMark[]
}

export interface LifeInput {
  start: string | null | undefined
  end: string | null | undefined
  today: string
  progress: number
  forecastEnd?: string | null
  events: LifeEvent[]
  /** Largeur disponible, en pixels : elle décide des libellés qui se chevauchent */
  width?: number
  /** Largeur moyenne d'un caractère de libellé, en pixels */
  charWidth?: number
  /** Rangs de libellés par voie */
  rows?: number
}

const clamp = (v: number) => Math.min(1, Math.max(0, v))

export function lifeline(input: LifeInput): Life | null {
  const { start, end } = input
  if (!start || !end) return null
  const from = at(start)
  const to = at(end)
  if (!(to > from)) return null
  const width = input.width ?? 900
  const charWidth = input.charWidth ?? 7.2
  const rows = input.rows ?? 2

  const dated = input.events.filter((e) => e.date && !Number.isNaN(at(e.date)))
  const forecastAt = input.forecastEnd ? at(input.forecastEnd) : null
  const last = Math.max(to, forecastAt ?? to, ...dated.map((e) => at(e.date)))
  const span = last - from
  const pos = (t: number) => clamp((t - from) / span)

  const endPos = pos(to)
  const marks: LifeMark[] = dated
    .map((e) => ({ ...e, at: pos(at(e.date)), row: null as number | null, align: 'center' as LifeMark['align'] }))
    .sort((a, b) => a.at - b.at || a.date.localeCompare(b.date))

  // Libellés : dans chaque voie, au rang le plus proche de la ligne où le texte ne recouvre pas
  // le précédent ; sans place, le repère reste, son libellé passe en infobulle
  for (const kind of ['milestone', 'decision'] as const) {
    const taken: number[] = Array.from({ length: rows }, () => -Infinity)
    for (const m of marks.filter((x) => x.kind === kind)) {
      const w = Math.min(width * 0.45, Math.max(m.label.length, 8) * charWidth + 12)
      const x = m.at * width
      let left = x - w / 2
      m.align = 'center'
      if (left < 0) {
        left = 0
        m.align = 'start'
      } else if (left + w > width) {
        left = width - w
        m.align = 'end'
      }
      const row = taken.findIndex((edge) => left >= edge)
      if (row === -1) continue
      m.row = row
      taken[row] = left + w
    }
  }

  const today = at(input.today)
  return {
    start,
    scaleEnd: new Date(last).toISOString().slice(0, 10),
    end: endPos,
    done: clamp(input.progress / 100) * endPos,
    today: today < from || today > last ? null : pos(today),
    forecast: forecastAt !== null && forecastAt > to ? pos(forecastAt) : null,
    marks,
  }
}
