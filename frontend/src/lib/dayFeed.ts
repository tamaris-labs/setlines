/**
 * « Le point du jour » (revue du design, 0.1.18, tableau de bord C) : une seule file, classée par
 * urgence, de ce qui attend la personne : arbitrages à rendre, alertes de ses projets, tâches,
 * séances, jalons. Module pur : il ne trie que ce que le tableau de bord a déjà reçu du serveur,
 * dans les droits de la personne ; une source masquée (carte retirée) n'y entre pas.
 */
import type { ArbitrationItem, Dashboard, MeetingRow, Weather, WorkItem } from '../api'
import { plainText } from './richText'
import { tr } from './i18n'
import { isChase } from './workSplit'
import { isQuiet } from './weather'
import { coded } from './codes'

const DAY = 86_400_000
const at = (iso: string) => Date.parse(`${iso.slice(0, 10)}T00:00:00Z`)
const daysTo = (today: string, iso: string) => Math.round((at(iso) - at(today)) / DAY)

export type FeedKind = 'arbitration' | 'alert' | 'task' | 'meeting' | 'milestone'
export type FeedAction = 'decide' | 'prepare' | 'open' | 'chase' | 'portfolio' | 'news'

export interface FeedItem {
  key: string
  kind: FeedKind
  title: string
  /** Code de l'objet cité (règle des codes courts, 1.2.1) : arbitrage, projet, tâche, jalon */
  code?: string | null
  sub: string
  /** Date ISO de l'échéance ; vide pour une alerte */
  when: string | null
  /** Heure d'une séance (« 10:00 ») */
  time?: string
  late: boolean
  action: FeedAction
  href?: string
  /** Élément d'origine, pour l'action sur place (répondre à un arbitrage, ouvrir une tâche) */
  arbitration?: ArbitrationItem
  work?: WorkItem
  /** Projet sans nouvelles : « Rien à signaler » redonne sa météo */
  project?: { id: string; weather: Weather }
}

/**
 * Raison d'un projet « À surveiller », dans la langue de la personne : le serveur l'envoie en
 * français (`indicators.py`), un texte inconnu passe tel quel.
 */
export function watchReason(text: string): string {
  const slipped = /^fin reculée de (\d+) sem\. depuis le lancement$/.exec(text)
  if (slipped) return tr('fin reculée de {n} sem. depuis le lancement', { n: slipped[1] })
  switch (text) {
    case 'grosse mer':
      return tr('grosse mer')
    case 'houle':
      return tr('houle')
    case 'date protégée menacée':
      return tr('date protégée menacée')
    case 'pas de mise à jour depuis 30 jours':
      return tr('pas de mise à jour depuis 30 jours')
    default:
      return text
  }
}

export interface FeedInput {
  today: string
  /** Jours regardés devant soi */
  horizon?: number
  arbitrations?: ArbitrationItem[]
  watch?: Dashboard['watch']
  work?: WorkItem[]
  meetings?: MeetingRow[]
  deadlines?: Dashboard['deadlines']
  /** Mes projets : ceux dont je donne la météo et qui sont sans nouvelles (0.3.0) */
  myProjects?: Dashboard['my_projects']
  /** Lien d'un projet, d'une séance : donnés par l'écran, le module reste sans routeur */
  projectHref: (id: string) => string
  meetingHref: (id: string) => string
}

const RANK: Record<FeedKind, number> = { arbitration: 0, alert: 1, task: 2, meeting: 3, milestone: 4 }

export function dayFeed(i: FeedInput): FeedItem[] {
  const horizon = i.horizon ?? 14
  const soon = (iso: string | null | undefined) => Boolean(iso) && daysTo(i.today, iso as string) <= horizon
  const items: FeedItem[] = []

  for (const r of i.arbitrations ?? [])
    items.push({
      key: `q${r.id}`,
      kind: 'arbitration',
      title: plainText(r.question),
      code: r.code,
      sub: tr('{project} · demandé par {requester}', { project: coded({ code: r.project_code, name: r.project }), requester: r.requester }),
      when: r.due_date,
      late: r.late,
      action: 'decide',
      arbitration: r,
    })

  // Alertes : les projets en grosse mer de « À surveiller » ; les autres restent dans le portefeuille.
  // Au-delà de deux, une seule ligne les annonce et mène au portefeuille : la file reste lisible
  const rough = (i.watch ?? []).filter((x) => x.weather === 'rough')
  if (rough.length > 2) {
    const names = rough.slice(0, 3).map((w) => w.name).join(', ')
    items.push({
      key: 'alerts',
      kind: 'alert',
      title: tr('{n} projets en grosse mer', { n: rough.length }),
      sub: rough.length > 3 ? tr('{names} et {n} autres', { names, n: rough.length - 3 }) : names,
      when: null,
      late: false,
      action: 'portfolio',
    })
  } else {
    for (const w of rough) items.push({ key: `w${w.id}`, kind: 'alert', title: w.name, code: w.code, sub: w.reasons.map(watchReason).join(' · '), when: null, late: false, action: 'open', href: i.projectHref(w.id) })
  }

  // Sans nouvelles depuis une semaine (choix du 24/11) : « Rien à signaler » en un geste daté,
  // pour qui peut déjà déclarer la météo du projet
  for (const p of i.myProjects ?? []) {
    if (!p.can_declare || !isQuiet(p.quiet_days)) continue
    const sub = p.quiet_days === null ? tr('aucune météo déclarée') : tr('sans nouvelles depuis {n} jours', { n: p.quiet_days })
    items.push({ key: `n${p.id}`, kind: 'alert', title: p.name, code: p.code, sub, when: null, late: false, action: 'news', href: i.projectHref(p.id), project: { id: p.id, weather: p.weather } })
  }

  for (const t of i.work ?? []) {
    const chase = isChase(t)
    if (!chase && !t.can_update) continue
    if (!t.late && !soon(t.due)) continue
    items.push({
      key: `t${t.kind}${t.id}`,
      kind: 'task',
      title: t.title,
      code: t.code,
      sub: chase && t.owner ? tr('{project} · confiée à {owner}', { project: coded({ code: t.project_code, name: t.project }), owner: t.owner }) : coded({ code: t.project_code, name: t.project }),
      when: t.due,
      late: t.late,
      action: chase ? 'chase' : 'open',
      href: t.link,
      work: t,
    })
  }

  for (const m of i.meetings ?? []) {
    const date = m.scheduled_at.slice(0, 10)
    if (daysTo(i.today, date) < 0 || !soon(date)) continue
    items.push({ key: `s${m.id}`, kind: 'meeting', title: m.title, sub: m.title.includes(m.project) ? tr('séance') : m.project, when: date, time: m.scheduled_at.slice(11, 16), late: false, action: 'prepare', href: i.meetingHref(m.id) })
  }

  const taskLinks = new Set(items.filter((x) => x.kind === 'task').map((x) => x.href))
  ;(i.deadlines ?? []).forEach((e, n) => {
    if (daysTo(i.today, e.date) < 0 || !soon(e.date)) return
    if (e.kind === 'task' && e.link && taskLinks.has(e.link)) return
    items.push({ key: `e${e.project_id}${n}`, kind: e.kind === 'task' ? 'task' : 'milestone', title: e.name, code: e.code, sub: coded({ code: e.project_code, name: e.project }), when: e.date, late: false, action: 'open', href: e.link ?? i.projectHref(e.project_id) })
  })

  // Le retard d'abord (le plus ancien en tête), puis les alertes, puis par date ; à date égale,
  // ce qui se décide avant ce qui se suit
  const band = (x: FeedItem) => (x.late ? 0 : x.kind === 'alert' ? 1 : 2)
  return items.sort((a, b) => band(a) - band(b) || (a.when ?? '').localeCompare(b.when ?? '') || RANK[a.kind] - RANK[b.kind] || a.title.localeCompare(b.title))
}

/** Compte par type, dans l'ordre des filtres ; seuls les types présents. */
export function feedCounts(items: FeedItem[]): { kind: FeedKind; count: number }[] {
  return (Object.keys(RANK) as FeedKind[]).map((kind) => ({ kind, count: items.filter((x) => x.kind === kind).length })).filter((c) => c.count > 0)
}

// --- Les six prochaines semaines ---

export interface WeekMark {
  key: string
  kind: 'arbitration' | 'meeting' | 'milestone'
  /** Position dans les six semaines, de 0 à 1 */
  at: number
  tone: 'ink' | 'swell' | 'rough' | 'accent'
  /** Code de l'objet (« DC-3 », « S-2 », « T-45 »), dit devant le titre dans l'infobulle */
  code?: string | null
  title: string
  date: string
}

export interface SixWeeks {
  /** Premier jour de chaque semaine glissante, à partir d'aujourd'hui */
  weeks: string[]
  marks: WeekMark[]
}

const iso = (t: number) => new Date(t).toISOString().slice(0, 10)

/** Ce qui tombe dans les six semaines : un arbitrage en retard reste à gauche, au jour d'aujourd'hui. */
export function sixWeeks(today: string, events: { key: string; kind: WeekMark['kind']; date: string; code?: string | null; title: string; late?: boolean; protected?: boolean }[]): SixWeeks {
  const start = at(today)
  const span = 42 * DAY
  const marks = events
    .filter((e) => e.date && (e.late || (at(e.date) >= start && at(e.date) < start + span)))
    .map<WeekMark>((e) => ({
      key: e.key,
      kind: e.kind,
      at: Math.min(1, Math.max(0, (at(e.date) - start) / span)),
      tone: e.late ? 'rough' : e.kind === 'meeting' ? 'accent' : e.kind === 'arbitration' || e.protected ? 'swell' : 'ink',
      code: e.code,
      title: e.title,
      date: e.date,
    }))
    .sort((a, b) => a.at - b.at)
  return { weeks: Array.from({ length: 6 }, (_, k) => iso(start + k * 7 * DAY)), marks }
}
