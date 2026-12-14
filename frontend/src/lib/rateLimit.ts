import { tr } from './i18n'

/**
 * Réponse 429 (rc.25, B-04) : « trop de demandes » n'est pas une panne. Le serveur ou le frontal
 * donne le délai dans l'en-tête `Retry-After` (secondes, ou date HTTP).
 */

/** Plafond d'attente annoncée : au-delà, la valeur est sans doute une erreur. */
const MAX_WAIT = 3600

/** Secondes à attendre d'après `Retry-After` ; null si l'en-tête manque ou est illisible. */
export function parseRetryAfter(value: string | null | undefined, now = Date.now()): number | null {
  const text = value?.trim()
  if (!text) return null
  let seconds: number
  if (/^\d+$/.test(text)) seconds = Number(text)
  else {
    const at = Date.parse(text)
    if (Number.isNaN(at)) return null
    seconds = Math.ceil((at - now) / 1000)
  }
  return Math.min(Math.max(seconds, 1), MAX_WAIT)
}

/** « Trop de demandes : réessayez dans N s » ; sans délai connu, « dans un instant ». */
export function tooManyRequests(seconds: number | null | undefined): string {
  return seconds
    ? tr('Trop de demandes : réessayez dans {n} s', { n: seconds })
    : tr('Trop de demandes : réessayez dans un instant')
}
