import type { Weather, WeekOut, WeekProject } from '../api'
import { day, daysBetween } from './format'
import { tr } from './i18n'
import type { LeadPart } from './projectLead'

/**
 * « Depuis la semaine dernière » (passe de design 0.3.0, § 4) : phrases de la vue du périmètre
 * d'un décideur (A1) et du premier écran de la direction générale (B2). Pures : elles ne disent
 * que ce que la route `/portfolio/week` a déjà filtré par les droits de la personne.
 *
 * Vocabulaire (étude, § 4) : public « délégation », « collectivité » ; entreprise « périmètre »,
 * « organisation ».
 */

export type Sector = 'public' | 'private'

const n = (count: number, one: string, many: string, extra: Record<string, string | number> = {}) =>
  count > 1 ? tr(many, { n: count, ...extra }) : tr(one, extra)

/** L'ensemble entier : « la collectivité » (public), « l'organisation » (entreprise). */
const wholeName = (sector: Sector) => (sector === 'private' ? tr('l’organisation') : tr('la collectivité'))

/** « Voir toute la collectivité » : le retour au portefeuille entier. */
export const seeWhole = (sector: Sector) => (sector === 'private' ? tr('Voir toute l’organisation') : tr('Voir toute la collectivité'))

/** Ce que la personne suit : « délégation » (élu) ou « périmètre ». */
const isDelegation = (w: Pick<WeekOut, 'kind'>) => w.kind === 'delegation'

/** Titre de la vue A1 : « Délégation Éducation, jeunesse » (public) ; « Mon périmètre » (entreprise, ou sans nom). */
export function perimeterTitle(w: Pick<WeekOut, 'kind' | 'names'>): string {
  if (isDelegation(w)) return w.names.length ? tr('Délégation {names}', { names: w.names.join(', ') }) : tr('Ma délégation')
  return tr('Mon périmètre')
}

/** Sous-titre : les directions et portefeuilles qui le nomment, si le titre ne les dit pas. */
export function perimeterSubtitle(w: Pick<WeekOut, 'kind' | 'names'>): string | null {
  if (isDelegation(w) || !w.names.length) return null
  return w.names.join(' · ')
}

/** Lien de l'accueil et du portefeuille vers la vue A1 : « Voir ma délégation » ou « Voir mon périmètre ». */
export const perimeterLink = (w: Pick<WeekOut, 'kind'>) => (isDelegation(w) ? tr('Voir ma délégation') : tr('Voir mon périmètre'))

/** « de votre délégation », « de votre périmètre », « de la collectivité ». */
function ofScope(w: Pick<WeekOut, 'kind'>, sector: Sector): string {
  if (w.kind === 'organisation') return wholeName(sector)
  return isDelegation(w) ? tr('votre délégation') : tr('votre périmètre')
}

/** Phrase d'état : « 1 en grosse mer et 1 en houle sur les 4 de votre délégation ; 2 décisions vous attendent. » */
export function weekLead(w: WeekOut, sector: Sector): LeadPart[] {
  const total = w.projects.length
  const where = ofScope(w, sector)
  if (total === 0) return [{ text: w.kind === 'organisation' ? tr('Aucun projet en cours.') : tr('Aucun projet en cours dans {where}.', { where }) }]
  const parts: LeadPart[] = []
  const { rough, swell } = w.weather
  // « sur les 1 » ne se dit pas (passe de design, § 3.3) : un seul projet se nomme autrement
  const of = total === 1 ? tr('sur le seul projet de {where}', { where }) : tr('sur les {n} de {where}', { n: total, where })
  if (rough === 0 && swell === 0) parts.push({ text: tr('Tout est calme') + ' ' + of, tone: 'calm' })
  else {
    if (rough) parts.push({ text: tr('{n} en grosse mer', { n: rough }), tone: 'rough' })
    if (rough && swell) parts.push({ text: tr('et') })
    if (swell) parts.push({ text: tr('{n} en houle', { n: swell }), tone: 'swell' })
    parts.push({ text: of })
  }
  const pending = w.decisions_pending
  if (pending) {
    parts[parts.length - 1].text += tr(' ;') // espace insécable avant « ; » en français seulement
    const wait = n(pending, '1 décision attend', '{n} décisions attendent')
    parts.push({ text: w.decisions_late ? wait + ',' : wait + '.' })
    if (w.decisions_late) {
      const late = w.decisions_late === pending ? (pending > 1 ? tr('toutes en retard.') : tr('en retard.')) : n(w.decisions_late, 'dont 1 en retard.', 'dont {n} en retard.')
      parts.push({ text: late, tone: 'rough' })
    }
  } else parts[parts.length - 1].text += '.'
  return parts
}

/** « Depuis la semaine dernière : 1 passé en grosse mer, 1 revenu au calme, 2 décisions prises. » */
export function sinceLastWeek(w: WeekOut): string {
  const bits: string[] = []
  const rough = w.projects.filter((p) => p.change === 'worse' && p.weather === 'rough').length
  const swell = w.projects.filter((p) => p.change === 'worse' && p.weather === 'swell').length
  const calm = w.projects.filter((p) => p.change === 'better' && p.weather === 'calm').length
  const eased = w.projects.filter((p) => p.change === 'better' && p.weather === 'swell').length
  if (rough) bits.push(n(rough, '1 passé en grosse mer', '{n} passés en grosse mer'))
  if (swell) bits.push(n(swell, '1 passé en houle', '{n} passés en houle'))
  if (eased) bits.push(n(eased, '1 revenu en houle', '{n} revenus en houle'))
  if (calm) bits.push(n(calm, '1 revenu au calme', '{n} revenus au calme'))
  if (w.decisions_taken) bits.push(n(w.decisions_taken, '1 décision prise', '{n} décisions prises'))
  return bits.length ? tr('Depuis la semaine dernière : {list}.', { list: bits.join(', ') }) : tr('Depuis la semaine dernière : rien n’a changé.')
}

/** Colonne « Depuis la semaine dernière » d'une ligne : « Inchangé », ou la météo d'avant lundi. */
export function changeText(p: Pick<WeekProject, 'change' | 'before'>): string {
  if (p.change === 'same' || !p.before) return tr('Inchangé')
  const was: Record<Weather, string> = { calm: tr('Était calme'), swell: tr('Était en houle'), rough: tr('Était en grosse mer') }
  return was[p.before]
}

/** Ancienneté de la grosse mer : « depuis 3 semaines », « depuis 5 jours », « depuis aujourd'hui ». */
export function roughAge(since: string | null | undefined, today: string): string | null {
  if (!since) return null
  const days = daysBetween(since, today)
  if (days <= 0) return tr('depuis aujourd’hui')
  if (days < 14) return n(days, 'depuis 1 jour', 'depuis {n} jours')
  if (days < 63) return tr('depuis {n} semaines', { n: Math.floor(days / 7) })
  return tr('depuis le {date}', { date: day(since) })
}

/**
 * « Pourquoi ces N ? » : d'où vient chaque projet, puis ce qui n'est pas compté. Corrige les
 * dénominateurs non expliqués (passe de design, § 3.3).
 */
export function whyThese(w: WeekOut, sector: Sector): { title: string; lines: string[] } {
  const total = w.projects.length
  const title = total === 1 ? tr('Pourquoi ce projet ?') : tr('Pourquoi ces {n} ?', { n: total })
  const lines: string[] = []
  if (w.kind === 'organisation') lines.push(tr('Les projets en cours que vous lisez dans {whole}.', { whole: wholeName(sector) }))
  else {
    for (const r of w.reasons) lines.push(`${r.label} : ${r.count}`)
    lines.push(tr('Un projet y entre par un rôle sur sa direction, son portefeuille ou lui-même, ou parce que vous en êtes commanditaire.'))
  }
  const left: string[] = []
  if (w.preparing) left.push(n(w.preparing, '1 en préparation', '{n} en préparation'))
  if (w.closed) left.push(n(w.closed, '1 terminé ou arrêté', '{n} terminés ou arrêtés'))
  if (w.masked) left.push(n(w.masked, '1 confidentiel', '{n} confidentiels'))
  if (w.hidden) left.push(n(w.hidden, '1 que vous ne lisez pas', '{n} que vous ne lisez pas'))
  if (left.length) lines.push(tr('Non comptés : {list}.', { list: left.join(', ') }))
  return { title, lines }
}

/** Les projets en grosse mer, les plus anciens d'abord (B2). */
export function roughest(w: WeekOut): WeekProject[] {
  return w.projects
    .filter((p) => p.weather === 'rough')
    .sort((a, b) => (a.rough_since ?? '9999').localeCompare(b.rough_since ?? '9999') || a.name.localeCompare(b.name))
}
