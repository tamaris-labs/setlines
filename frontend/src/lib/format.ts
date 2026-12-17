/**
 * Devise des montants (lot PB, rc.20) : celle de l'organisation, posée à la connexion
 * (`setCurrency`). Affichage seulement : aucune conversion.
 */
import { lang, locale, monthsShort, tr } from './i18n'

const SYMBOLS: Record<string, string> = { EUR: '€', USD: '$', GBP: '£', CHF: 'CHF', CAD: tr('$ CA') }
let currency = 'EUR'

export function setCurrency(code: string | null | undefined) {
  currency = code && SYMBOLS[code] ? code : 'EUR'
}
export const currencySymbol = () => SYMBOLS[currency]

/** Montant lisible ; « — » quand la personne connectée n'a pas à le voir. */
export const euros = (value: number | null | undefined) => {
  if (value == null) return '—'
  const sym = SYMBOLS[currency]
  const sep = sym.length > 1 ? '\u00a0' : ''
  const abs = Math.abs(value)
  const big = abs >= 1_000_000
  const n = big ? (value / 1_000_000).toLocaleString(locale(), { maximumFractionDigits: 2 }) : Math.round(value / 1000).toLocaleString(locale())
  // En anglais, le symbole d'abord : « €1.91M », « −€380k » (audit privé, C31)
  if (locale().startsWith('en')) return `${n.startsWith('-') ? '−' : ''}${sym}${sep}${n.replace(/^-/, '')}${big ? 'M' : 'k'}`
  return big ? `${n} M${sep}${sym}` : `${n} k${sep}${sym}`
}

export const dateTime = (iso: string) =>
  new Date(iso).toLocaleString(locale(), { dateStyle: 'medium', timeStyle: 'short' })


/** « 2027-03-12 » → « 12 mars 2027 » ; le texte est découpé, sans fuseau horaire. */
export function day(iso: string | null | undefined, withYear = true): string {
  if (!iso) return '—'
  const [y, m, d] = iso.slice(0, 10).split('-').map(Number)
  // « 1er juil. » en français, comme les instances (audit pilote 0.1.10, M8)
  return `${d === 1 && lang() !== 'en' ? '1er' : d} ${monthsShort().at(m - 1)}${withYear ? ` ${y}` : ''}`
}

/** Une date d'une autre année que `today` doit dire son année (audit DSI 0.1.18, A7 : « 28 juin » pour 2029). */
export const otherYear = (iso: string, today: string) => iso.slice(0, 4) !== today.slice(0, 4)

/** Écart en jours entre deux dates ISO (b − a). */
export function daysBetween(a: string, b: string): number {
  return Math.round((Date.parse(b.slice(0, 10)) - Date.parse(a.slice(0, 10))) / 86_400_000)
}

/** Date ISO décalée de `days` jours (calcul en UTC, sans effet de fuseau ni d'heure d'été). */
export function addDays(iso: string, days: number): string {
  const [y, m, d] = iso.slice(0, 10).split('-').map(Number)
  return new Date(Date.UTC(y, m - 1, d + days)).toISOString().slice(0, 10)
}

/** Le lundi qui suit (ou le jour même si c'est un lundi) : début proposé d'un projet. */
export function nextMonday(iso: string): string {
  const [y, m, d] = iso.slice(0, 10).split('-').map(Number)
  const weekday = new Date(Date.UTC(y, m - 1, d)).getUTCDay() // 0 = dimanche
  return addDays(iso, (8 - weekday) % 7)
}

/** Montant exact, pour les commandes et factures : « 180 000,00 € ». */
export const eurosExact = (value: number | null | undefined) =>
  value == null ? '—' : value.toLocaleString(locale(), { style: 'currency', currency, minimumFractionDigits: 2 })

/**
 * Le jour du calendrier où l'on est, dans le fuseau du navigateur (audit rc.17, U01) : `toISOString`
 * donnerait le jour UTC, la veille entre minuit et une ou deux heures du matin en France.
 */
export function localToday(now = new Date()): string {
  return localDay(now)
}

/** Jour local d'un instant (« 2026-11-02T23:47:00Z » → « 2026-11-03 » à Paris). */
export function localDay(instant: Date | string): string {
  const d = typeof instant === 'string' ? new Date(instant) : instant
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`
}

/** Pourcentage écrit selon la langue (P28, 0.1.20) : « 55 % » en français, « 55% » en anglais. */
/** Nombre décimal à la langue de l'écran : « 32,2 » en français, « 32.2 » en anglais (1.2.0) */
export const decimal = (value: number, digits = 1) => value.toLocaleString(locale(), { maximumFractionDigits: digits })

export const pct = (value: number | string) => (lang() === 'en' ? `${value}%` : `${value} %`)

/** Langue du sélecteur de date natif : celle de l'application, pas du navigateur (0.3.1) ; « 03/12 » se lit alors comme à l'écran */
export const dateLang = () => (lang() === 'en' ? 'en-GB' : 'fr-FR')

/**
 * Phrase faite de morceaux séparés par un point médian : le point reste collé au morceau qui le
 * suit (espace insécable), donc il n'est jamais seul en fin de ligne.
 */
export const dotted = (parts: (string | null | undefined | false)[]) => parts.filter(Boolean).join(' · ')
