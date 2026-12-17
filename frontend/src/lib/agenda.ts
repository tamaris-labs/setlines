/**
 * Agenda (lot DL) : calcul de la période affichée, regroupement par jour, filtres. Module pur.
 *
 * Les événements viennent du serveur déjà filtrés selon les droits (`/api/me/agenda`) ; l'écran
 * ne fait que les ranger. Une journée entière (jalon, échéance, sprint) se lit telle quelle ; une
 * séance (date et heure UTC) se range au jour local du navigateur.
 */
import { addDays } from './format'
import { monthsLong, monthsShort, tr, weekdaysLong, weekdaysShort } from './i18n'

export type AgendaKind = 'milestone' | 'meeting' | 'task' | 'action' | 'sprint_start' | 'sprint_end' | 'plan' | 'absence' | 'committee'
export type AgendaScope = 'mine' | 'projects' | 'all'
export type AgendaMode = 'week' | 'month'

export interface AgendaEvent {
  uid: string
  kind: AgendaKind
  title: string
  start: string
  end: string | null
  all_day: boolean
  project_id: string | null
  project: string | null
  location: string | null
  link: string | null
  protected: boolean
  mine: boolean
  done: boolean
  item_id?: string | null
  /** Codes de l'objet (T-4, SE-2…) et de son projet (1.2.1) */
  code?: string | null
  project_code?: string | null
}

/** Familles du filtre « type d'événement » (début et fin de sprint vont ensemble). */
export type AgendaFamily = 'milestone' | 'meeting' | 'deadline' | 'sprint' | 'plan' | 'absence'

export const FAMILY_LABEL: Record<AgendaFamily, string> = {
  milestone: tr('Jalons'),
  meeting: tr('Séances'),
  deadline: tr('Échéances'),
  sprint: tr('Sprints'),
  plan: tr('Plan pluriannuel'),
  absence: tr('Absences'),
}

export const SCOPE_LABEL: Record<AgendaScope, string> = {
  mine: tr('Mes échéances'),
  projects: tr('Mes projets'),
  all: tr('Tout'),
}

export function familyOf(kind: AgendaKind): AgendaFamily {
  if (kind === 'task' || kind === 'action') return 'deadline'
  if (kind === 'sprint_start' || kind === 'sprint_end') return 'sprint'
  // Comité de portefeuille (N32) : une instance, rangée avec les séances
  if (kind === 'committee') return 'meeting'
  return kind
}

const pad = (n: number) => String(n).padStart(2, '0')

/** Date locale « AAAA-MM-JJ » d'un instant. */
export function localDay(d: Date): string {
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`
}

/** Jour où se range l'événement. */
export function dayOf(e: Pick<AgendaEvent, 'start' | 'all_day'>): string {
  return e.all_day || e.start.length <= 10 ? e.start.slice(0, 10) : localDay(new Date(e.start))
}

/** Heure locale d'une séance (« 14:00 »), vide pour une journée entière. */
export function timeOf(e: Pick<AgendaEvent, 'start' | 'all_day'>): string {
  if (e.all_day || e.start.length <= 10) return ''
  const t = new Date(e.start)
  return `${pad(t.getHours())}:${pad(t.getMinutes())}`
}

/** Lundi de la semaine d'une date ISO. */
export function mondayOf(iso: string): string {
  const [y, m, d] = iso.slice(0, 10).split('-').map(Number)
  const weekday = new Date(Date.UTC(y, m - 1, d)).getUTCDay() // 0 = dimanche
  return addDays(iso, -((weekday + 6) % 7))
}

/** Période affichée : la semaine (lundi → dimanche) ou le mois en semaines entières. */
export function range(mode: AgendaMode, anchor: string): { start: string; end: string; days: string[] } {
  let start: string
  let end: string
  if (mode === 'week') {
    start = mondayOf(anchor)
    end = addDays(start, 6)
  } else {
    const first = `${anchor.slice(0, 7)}-01`
    const [y, m] = first.split('-').map(Number)
    const last = new Date(Date.UTC(y, m, 0)).toISOString().slice(0, 10)
    start = mondayOf(first)
    end = addDays(mondayOf(last), 6)
  }
  const days: string[] = []
  for (let d = start; d <= end; d = addDays(d, 1)) days.push(d)
  return { start, end, days }
}

/** Période suivante (+1) ou précédente (−1). */
export function shift(mode: AgendaMode, anchor: string, step: number): string {
  if (mode === 'week') return addDays(mondayOf(anchor), 7 * step)
  const [y, m] = anchor.slice(0, 7).split('-').map(Number)
  const d = new Date(Date.UTC(y, m - 1 + step, 1))
  return d.toISOString().slice(0, 10)
}

const MONTHS = monthsLong()
const SHORT = monthsShort()
export const WEEKDAYS = weekdaysShort()
const WEEKDAY_LONG = weekdaysLong()

/** Titre de la période : « novembre 2026 » ou « 2 – 8 nov. 2026 ». */
export function rangeTitle(mode: AgendaMode, anchor: string): string {
  const [y, m] = anchor.split('-').map(Number)
  if (mode === 'month') return `${MONTHS[m - 1]} ${y}`
  const { start, end } = range('week', anchor)
  const [sy, sm, sd] = start.split('-').map(Number)
  const [ey, em, ed] = end.split('-').map(Number)
  if (sm === em) return `${sd} – ${ed} ${SHORT[em - 1]} ${ey}`
  if (sy === ey) return `${sd} ${SHORT[sm - 1]} – ${ed} ${SHORT[em - 1]} ${ey}`
  return `${sd} ${SHORT[sm - 1]} ${sy} – ${ed} ${SHORT[em - 1]} ${ey}`
}

/** « lundi 2 novembre » */
export function dayTitle(iso: string): string {
  const [y, m, d] = iso.split('-').map(Number)
  const weekday = (new Date(Date.UTC(y, m - 1, d)).getUTCDay() + 6) % 7
  return `${WEEKDAY_LONG[weekday]} ${d} ${MONTHS[m - 1]}`
}

export function filterEvents(events: AgendaEvent[], families: Set<AgendaFamily>): AgendaEvent[] {
  return families.size === 0 ? events : events.filter((e) => families.has(familyOf(e.kind)))
}

/** Événements rangés par jour, journées entières d'abord puis par heure. */
export function byDay(events: AgendaEvent[]): Map<string, AgendaEvent[]> {
  const out = new Map<string, AgendaEvent[]>()
  for (const e of events) {
    // Une journée entière sur plusieurs jours (absence, E8) se lit chaque jour qu'elle couvre
    const first = dayOf(e)
    const last = e.all_day && e.end && e.end.length <= 10 && e.end > first ? e.end : first
    for (let key = first, n = 0; key <= last && n < 62; key = addDays(key, 1), n++) {
      const list = out.get(key) ?? []
      list.push(e)
      out.set(key, list)
    }
  }
  for (const list of out.values())
    list.sort((a, b) => Number(!a.all_day) - Number(!b.all_day) || timeOf(a).localeCompare(timeOf(b)) || a.title.localeCompare(b.title, 'fr'))
  return out
}

/** Téléchargement « Ajouter à mon agenda » d'une séance ou d'un jalon (null pour le reste). */
export function icsUrl(e: Pick<AgendaEvent, 'kind' | 'item_id'>): string | null {
  if (!e.item_id) return null
  if (e.kind === 'meeting') return `/api/meetings/${e.item_id}/ics`
  if (e.kind === 'milestone') return `/api/milestones/${e.item_id}/ics`
  if (e.kind === 'committee') return `/api/committees/${e.item_id}/ics`
  return null
}

/** Mode d'emploi de l'abonnement, par agenda. */
export const HOW_TO: { app: string; steps: string }[] = [
  { app: 'Outlook', steps: tr('Agenda › « Ajouter un calendrier » › « S’abonner à partir du web », collez le lien, puis « Importer ».') },
  { app: tr('Google Agenda'), steps: tr('Sur ordinateur : « Autres agendas » › « + » › « À partir de l’URL », collez le lien, puis « Ajouter l’agenda ».') },
  { app: tr('Apple Calendrier'), steps: tr('Mac : Fichier › « Nouvel abonnement à un calendrier ». iPhone : Réglages › Calendrier › Comptes › Ajouter un compte › Autre › « Ajouter un calendrier avec abonnement ».') },
]
