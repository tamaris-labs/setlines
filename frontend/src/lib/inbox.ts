/**
 * « À traiter » au téléphone (lot DC, mobile, P3.1 ; lot DI, rc.10 ; rc.18, choix 4) : les
 * notifications en boîte de réception, groupées par projet. Chaque groupe a un en-tête repliable
 * avec le nom du projet et le nombre de notifications ; les notifications sans projet vont à part,
 * en dernier. Dans un groupe, les non lues d'abord, puis la plus récente. Module pur.
 *
 * Le nom du projet vient de l'API, qui ne le donne que si la personne peut le lire au moment de
 * la lecture : une notification d'un projet devenu invisible va avec celles sans projet, sans
 * rien révéler de lui.
 */
import type { NotificationItem } from '../api'
import { monthsLong, tr } from './i18n'

export interface InboxGroup {
  /** Identifiant du projet, ou « none » */
  key: string
  label: string
  /** Code du projet, en gris devant son nom (règle des codes courts, 1.2.1) */
  code?: string | null
  items: NotificationItem[]
  unread: number
  /** Ouvert d'emblée : le groupe a au moins une notification non lue */
  open: boolean
}

export const NO_PROJECT = tr('Sans projet')
export const NO_PROJECT_KEY = 'none'

const MONTHS = monthsLong()

/** Jour civil local d'un horodatage ISO (« 2026-10-31 »). */
export function localDay(iso: string): string {
  const d = new Date(iso)
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`
}

export function dayLabel(day: string, today: string): string {
  const diff = Math.round((Date.parse(today) - Date.parse(day)) / 86_400_000)
  if (diff === 0) return tr('Aujourd\'hui')
  if (diff === 1) return tr('Hier')
  const [y, m, d] = day.split('-').map(Number)
  return `${d} ${MONTHS[m - 1]}${y === Number(today.slice(0, 4)) ? '' : ` ${y}`}`
}

/** Non lues d'abord, puis la plus récente. */
const byUrgency = (a: NotificationItem, b: NotificationItem) => Number(a.read) - Number(b.read) || b.created_at.localeCompare(a.created_at)

/**
 * Groupes par projet : d'abord ceux qui ont des non lues (le plus de non lues, puis la plus
 * récente), puis les autres (la plus récente d'abord) ; « Sans projet » toujours en dernier.
 */
export function inboxByProject(items: readonly NotificationItem[]): InboxGroup[] {
  const groups = new Map<string, NotificationItem[]>()
  const none: NotificationItem[] = []
  for (const item of items) {
    if (!item.project_id || !item.project_name) none.push(item)
    else groups.set(item.project_id, [...(groups.get(item.project_id) ?? []), item])
  }
  const make = (key: string, label: string, list: NotificationItem[], code?: string | null): InboxGroup => {
    const sorted = [...list].sort(byUrgency)
    const unread = sorted.filter((i) => !i.read).length
    return { key, label, code, items: sorted, unread, open: unread > 0 }
  }
  const projects = [...groups.entries()]
    .map(([key, list]) => make(key, list[0].project_name as string, list, list[0].project_code))
    .sort((a, b) => b.unread - a.unread || b.items[0].created_at.localeCompare(a.items[0].created_at) || a.label.localeCompare(b.label, 'fr'))
  return none.length ? [...projects, make(NO_PROJECT_KEY, NO_PROJECT, none)] : projects
}

/** Ouvert ou replié : le choix de la personne, sinon l'ouverture d'emblée du groupe. */
export function isOpen(group: Pick<InboxGroup, 'key' | 'open'>, toggled: ReadonlyMap<string, boolean>): boolean {
  return toggled.get(group.key) ?? group.open
}

/** Nombre affiché dans l'en-tête : « 3 », ou « 2 non lues sur 5 ». */
export function groupCount(group: Pick<InboxGroup, 'items' | 'unread'>): string {
  const total = group.items.length
  if (!group.unread || group.unread === total) return String(total)
  return tr('{unread} non lue{v} sur {total}', { unread: group.unread, v: group.unread > 1 ? 's' : '', total })
}
