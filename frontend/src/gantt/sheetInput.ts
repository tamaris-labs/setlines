import { lang, tr } from '../lib/i18n'
import { isAdvanced, type Link, type LinkType } from './schedule'

/**
 * Saisies du Gantt « tableur » (E1), sans interface : une valeur n'est enregistrée qu'une fois
 * complète et plausible, sinon un message dit pourquoi (audit 0.1.10, A1 et A6).
 *
 * Les jours sont comptés depuis l'origine du calendrier (le lundi qui précède le premier élément).
 */

const MIN_YEAR = 2000
const MAX_YEAR = 2100
/** Durée maximale d'une tâche, en jours : celle de la colonne Durée. */
const MAX_DURATION = 3650

export type Parsed = { ok: true; value: number } | { ok: false; error: string }

const DAY_MS = 86_400_000
const ISO = /^(\d{4})-(\d{2})-(\d{2})$/

const fail = (error: string): Parsed => ({ ok: false, error })

/** Date du champ (aaaa-mm-jj) en jour depuis l'origine, si elle est complète et dans les bornes. */
function dayOf(iso: string, origin: number): Parsed {
  const m = ISO.exec(iso.trim())
  if (!m) return fail(tr('Date incomplète : saisissez le jour, le mois et l’année'))
  const year = Number(m[1])
  if (year < MIN_YEAR || year > MAX_YEAR) {
    return fail(tr('Date hors des bornes : l’année doit être comprise entre {min} et {max}', { min: MIN_YEAR, max: MAX_YEAR }))
  }
  const ms = Date.parse(`${iso.trim()}T00:00:00Z`)
  if (!Number.isFinite(ms)) return fail(tr('Date invalide'))
  return { ok: true, value: Math.round((ms - origin) / DAY_MS) }
}

/** Début saisi : jamais avant l'origine du planning (la tâche y serait plaquée sans rien dire). */
export function parseStart(iso: string, origin: number, shown: (day: number) => string): Parsed {
  const d = dayOf(iso, origin)
  if (!d.ok) return d
  if (d.value < 0) return fail(tr('Date antérieure au début du planning ({fmt}) : non enregistrée', { fmt: shown(0) }))
  return d
}

/** Fin saisie : renvoie la durée (jours, fin comprise), au moins 1 et au plus MAX_DURATION. */
export function parseEnd(iso: string, origin: number, start: number, shown: (day: number) => string): Parsed {
  const d = dayOf(iso, origin)
  if (!d.ok) return d
  const duration = d.value - start + 1
  if (duration < 1) return fail(tr('La fin ne peut pas précéder le début ({fmt})', { fmt: shown(start) }))
  if (duration > MAX_DURATION) return fail(tr('Durée limitée à {max} jours : fin non enregistrée', { max: MAX_DURATION }))
  return { ok: true, value: duration }
}

/** Durée saisie : un nombre entier de jours, de 1 à MAX_DURATION (une tâche ; un jalon n'en a pas). */
export function parseDuration(raw: string): Parsed {
  const text = raw.trim()
  if (!/^\d+$/.test(text)) return fail(tr('Durée : un nombre entier de jours, au moins 1'))
  const n = Number(text)
  if (n < 1) return fail(tr('Durée : un nombre entier de jours, au moins 1'))
  if (n > MAX_DURATION) return fail(tr('Durée limitée à {max} jours', { max: MAX_DURATION }))
  return { ok: true, value: n }
}

export type ParsedLinks = { ok: true; ids: string[]; links: Record<string, Link> } | { ok: false; error: string }

/** Notation française des liens à l'écran (FD, DD, FF, DF) ↔ codes de MS Project (FS, SS, FF, SF). */
const FRENCH: Record<LinkType, string> = { FS: 'FD', SS: 'DD', FF: 'FF', SF: 'DF' }
const CODES: Record<string, LinkType> = { FD: 'FS', DD: 'SS', FF: 'FF', DF: 'SF', FS: 'FS', SS: 'SS', SF: 'SF' }
const LINK = /^(\d+)(FD|DD|FF|DF|FS|SS|SF)?(?:([+-])(\d+)(?:J|JO|JOURS?|D|DAYS?)?)?$/

/**
 * Prédécesseurs saisis comme dans MS Project (N17) : les numéros des lignes, séparés par des
 * virgules ou des points-virgules ; vide pour aucun. Un lien peut porter son type et un décalage en
 * jours ouvrés (0.4.0) : « 3DD+2j » (début-début, deux jours après), « 5FF », « 4-1j » (avance).
 * `numbered` donne l'élément de chaque numéro (1 pour la première ligne). Une phase, la ligne
 * elle-même ou un numéro inconnu sont refusés avec un message.
 */
export function parsePredecessors(
  raw: string,
  self: string,
  numbered: readonly { id: string; isPhase?: boolean }[],
): ParsedLinks {
  // Les espaces autour d'un type ou d'un décalage (« 3 DD + 2 j ») ne séparent pas deux liens
  const parts = raw
    .toUpperCase()
    .replace(/\s*([+-])\s*/g, '$1')
    .replace(/(\d)\s+(?=[A-Z])/g, '$1')
    .split(/[\s,;]+/)
    .filter(Boolean)
  const ids: string[] = []
  const links: Record<string, Link> = {}
  for (const part of parts) {
    const m = LINK.exec(part)
    if (!m) return { ok: false, error: tr('Prédécesseurs : des numéros de ligne séparés par des virgules (ex. 2, 5 ou 3DD+2j)') }
    const row = numbered[Number(m[1]) - 1]
    if (!row) return { ok: false, error: tr('Prédécesseurs : pas de ligne {n}', { n: m[1] }) }
    if (row.id === self) return { ok: false, error: tr('Une ligne ne peut pas se précéder elle-même') }
    if (row.isPhase) return { ok: false, error: tr('La ligne {n} est une phase : un lien relie deux tâches ou jalons', { n: m[1] }) }
    const lag = m[4] ? Number(m[4]) * (m[3] === '-' ? -1 : 1) : 0
    if (Math.abs(lag) > 365) return { ok: false, error: tr('Décalage limité à 365 jours') }
    if (!ids.includes(row.id)) ids.push(row.id)
    links[row.id] = { type: CODES[m[2] ?? 'FD'], lag }
  }
  return { ok: true, ids, links }
}

/** Un lien à l'écran : rien pour fin-début sans décalage, sinon « DD+2j », « FF », « FD-1j ». */
export function linkText(link: Link): string {
  if (!isAdvanced(link)) return ''
  const lag = link.lag ? `${link.lag > 0 ? '+' : ''}${link.lag}${tr('j')}` : ''
  // En anglais, la notation de MS Project (SS, FF, SF) ; en français FD, DD, FF, DF
  return `${lang() === 'en' ? link.type : FRENCH[link.type]}${lag}`
}

/** Prédécesseurs d'un élément, pour la cellule du tableur (« 2, 3DD+2j, 5 »). */
export function predecessorText(
  deps: readonly string[],
  numberOf: ReadonlyMap<string, number>,
  links: Readonly<Record<string, Link>> = {},
): string {
  return deps
    .filter((d) => numberOf.has(d))
    .sort((a, b) => numberOf.get(a)! - numberOf.get(b)!)
    .map((d) => `${numberOf.get(d)}${links[d] ? linkText(links[d]) : ''}`)
    .join(', ')
}

/** Libellé d'un changement de durée, au singulier pour un jour. */
export const durationLabel = (name: string, n: number) =>
  n === 1 ? tr('« {name} » : 1 jour', { name }) : tr('« {name} » : {duration} jours', { name, duration: n })

/** Date réelle saisie (0.4.0) : vide la retire, sinon une date complète dans les bornes. */
export function parseActual(iso: string, origin: number): { ok: true; value: number | undefined } | { ok: false; error: string } {
  return iso.trim() === '' ? { ok: true, value: undefined } : dayOf(iso, origin)
}

/** Avancement saisi dans la colonne « % ach. » : un entier de 0 à 100, « % » toléré. */
export function parseProgress(raw: string): Parsed {
  const text = raw.trim().replace(/\s*%$/, '')
  const n = Number(text)
  if (!/^\d+$/.test(text) || n > 100) return fail(tr('Avancement : un nombre entier de 0 à 100'))
  return { ok: true, value: n }
}
