import { toast } from 'sonner'

import { announceAlert } from './announce'
import { tr } from './i18n'
import { tooManyRequests } from './rateLimit'
/**
 * Message lisible pour une erreur de l'API. Les refus métier arrivent déjà en français
 * (`detail` texte) ; les erreurs de validation arrivent en liste structurée (FastAPI).
 */
const FIELDS: Record<string, string> = {
  sprint_id: tr('sprint'),
  owner_id: tr('personne'),
  start_date: tr('date de début'),
  end_date: tr('date de fin'),
  due_date: tr('échéance'),
  scheduled_at: tr('date et heure'),
  title: tr('titre'),
  name: tr('nom'),
  text: tr('texte'),
  question: tr('question'),
  options: tr('options'),
  points: tr('points'),
  recipient_id: tr('destinataire'),
}

const KINDS: Record<string, string> = {
  uuid_parsing: tr('choix invalide'),
  uuid_type: tr('choix invalide'),
  missing: tr('à renseigner'),
  string_too_short: tr('trop court'),
  string_too_long: tr('trop long'),
  too_short: tr('pas assez d’éléments'),
  too_long: tr('trop d’éléments'),
  date_from_datetime_parsing: tr('date invalide'),
  date_parsing: tr('date invalide'),
  datetime_parsing: tr('date et heure invalides'),
  int_parsing: tr('nombre attendu'),
  float_parsing: tr('nombre attendu'),
  greater_than_equal: tr('valeur trop petite'),
  less_than_equal: tr('valeur trop grande'),
  enum: tr('valeur non prévue'),
  literal_error: tr('valeur non prévue'),
}

/** Une erreur de saisie : sous son champ quand le serveur le désigne, sinon en bandeau (cahier 0.7, § 4.3) */
export interface Issue {
  field?: string
  text: string
}

interface ValidationEntry {
  type?: string
  loc?: (string | number)[]
  msg?: string
}

/** Refus à valeur insérée (0.8.1) : le gabarit français, traduit puis rempli */
interface Template {
  template: string
  params: Record<string, string>
}

const isTemplate = (detail: unknown): detail is Template =>
  Boolean(detail) && typeof detail === 'object' && typeof (detail as Template).template === 'string'

export function describeError(status: number, detail: unknown, fallback: string, retryAfter?: number | null): string {
  if (isTemplate(detail)) detail = tr(detail.template, detail.params)
  // Trop de demandes (rc.25, B-04) : le délai de l'en-tête Retry-After, regardé avant le texte du
  // serveur, qui le taisait (relevé de l'inventaire 0.7) ; un texte propre (quota) reste en tête
  if (status === 429) {
    if (typeof detail === 'string' && detail) return retryAfter ? `${tr(detail)} — ${tooManyRequests(retryAfter)}` : tr(detail)
    return tooManyRequests(retryAfter)
  }
  // Texte fixe du serveur : traduit par le dictionnaire de l'interface (lot PE)
  if (typeof detail === 'string' && detail) return tr(detail)
  if (Array.isArray(detail) && detail.length) {
    const parts = (detail as ValidationEntry[]).map((issue) => {
      // « Value error, … » : message écrit par nos propres validateurs, déjà en français
      if (issue.type === 'value_error' && issue.msg) return tr(issue.msg.replace(/^Value error,\s*/, ''))
      const field = fieldOf(issue)
      return tr('{what} : {kind}', { what: fieldLabel(field), kind: kindOf(issue) })
    })
    return tr('Enregistrement refusé — {join}', { join: [...new Set(parts)].join(' ; ') })
  }
  if (status >= 500) return tr('Le serveur a rencontré une erreur ; réessayez dans un instant.')
  return fallback
}

const fieldOf = (issue: ValidationEntry) =>
  [...(issue.loc ?? [])].reverse().find((x) => typeof x === 'string' && x !== 'body') as string | undefined
const kindOf = (issue: ValidationEntry) => KINDS[issue.type ?? ''] ?? tr('valeur refusée')
const fieldLabel = (field: string | undefined) => (field ? tr(FIELDS[field] ?? field.replace(/_/g, ' ')) : tr('donnée'))
const ownMessage = (issue: ValidationEntry) => tr((issue.msg ?? '').replace(/^Value error,\s*/, ''))

/**
 * Les erreurs d'une réponse, une par champ quand le serveur le désigne (cahier 0.7, § 4.3) :
 * la liste de validation de FastAPI, ou un refus avec l'en-tête `X-Setline-Field`.
 */
export function describeIssues(status: number, detail: unknown, field: string | null, retryAfter?: number | null): Issue[] {
  if (status !== 429 && Array.isArray(detail) && detail.length) {
    const seen = new Set<string>()
    return (detail as ValidationEntry[]).flatMap((issue) => {
      // Un validateur de modèle (« Value error, … ») ne désigne pas de champ
      const own = issue.type === 'value_error' && issue.msg
      const name = own ? undefined : fieldOf(issue)
      const text = own ? ownMessage(issue) : kindOf(issue)
      const key = `${name ?? ''}|${text}`
      if (seen.has(key)) return []
      seen.add(key)
      return [name ? { field: name, text } : { text }]
    })
  }
  const text = describeError(status, detail, tr('Action refusée ({status})', { status }), retryAfter)
  return field ? [{ field, text }] : [{ text }]
}

const issuesOf = (error: unknown): Issue[] => {
  const issues = (error as { issues?: unknown } | null)?.issues
  return Array.isArray(issues) ? (issues as Issue[]) : []
}

/** L'erreur d'un champ, ou rien */
export function fieldIssue(error: unknown, name: string): string | undefined {
  return issuesOf(error).find((i) => i.field === name)?.text
}

/**
 * Les erreurs sans champ, ou dont aucun champ affiché ne porte le nom : celles-ci gardent le nom
 * du champ dans leur texte, puisqu'elles s'affichent hors de lui.
 */
export function looseIssues(error: unknown, shown: readonly string[]): Issue[] {
  const issues = issuesOf(error)
  if (!issues.length && error) return [{ text: (error as Error | null)?.message || tr('Action refusée') }]
  return issues
    .filter((i) => !i.field || !shown.includes(i.field))
    .map((i) => (i.field && /^\p{Ll}/u.test(i.text) ? { text: tr('{what} : {kind}', { what: fieldLabel(i.field), kind: i.text }) } : { text: i.text }))
}

/** Erreur ignorée par la notification : motif refusé par la personne, session expirée (déjà traitée) */
const silent = (error: unknown) => {
  const e = error as { declined?: boolean; status?: number } | null
  return Boolean(e?.declined) || e?.status === 401
}

/**
 * Notification d'erreur commune : le seul appel permis à toast.error avec un message de l'API.
 * Depuis la 0.7.2 (cahier § 8), elle reste jusqu'à ce qu'on la ferme, avec sa croix ; la même
 * erreur remplace la précédente au lieu de s'empiler, et elle est annoncée sans attendre.
 */
export function notifyError(error: unknown, fallback?: string): void {
  if (silent(error)) return
  const message = (error as Error | null)?.message || fallback || tr('Action refusée')
  toast.error(message, { id: `erreur:${message}`, duration: Infinity, closeButton: true, richColors: true })
  announceAlert(message)
}
