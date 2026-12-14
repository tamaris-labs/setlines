import { forwardRef } from 'react'

import { type Issue, looseIssues } from '../../lib/apiError'
import { tr } from '../../lib/i18n'
import { Button } from './Button'

const isIssueList = (error: unknown): error is Issue[] =>
  Array.isArray(error) && error.every((i) => typeof (i as Issue | null)?.text === 'string')

/**
 * Avis d'erreur (cahier 0.7, § 4.4) : dans la coque des fenêtres, les erreurs qu'aucun champ
 * affiché ne porte ; hors formulaire, l'échec d'un chargement, avec « Réessayer ». Il remplace les
 * `role="alert"` écrits à la main. Rien si l'erreur est vide.
 */
export const ErrorNotice = forwardRef<HTMLDivElement, {
  /** Une erreur de l'API, ou une liste d'erreurs sans champ */
  error: unknown
  title?: string
  /** Échec de chargement : « Réessayer » */
  onRetry?: () => void
  fallback?: string
}>(function ErrorNotice({ error, title, onRetry, fallback }, ref) {
  if (!error) return null
  const items = isIssueList(error) ? error : looseIssues(error, [])
  const texts = items.map((i) => i.text).filter(Boolean)
  if (!texts.length && fallback) texts.push(fallback)
  if (!texts.length) return null
  return (
    <div
      ref={ref}
      role="alert"
      tabIndex={-1}
      className="sl-error-notice flex flex-col gap-1 rounded-ui-sm border-l-4 border-danger bg-danger-soft px-3 py-2 text-ink outline-none focus-visible:ring-2 focus-visible:ring-focus"
    >
      {title && <p className="m-0 font-semibold">{title}</p>}
      {texts.length === 1 ? (
        <p className="m-0">{texts[0]}</p>
      ) : (
        <ul className="m-0 flex list-disc flex-col gap-0.5 pl-5">
          {texts.map((t) => (
            <li key={t}>{t}</li>
          ))}
        </ul>
      )}
      {onRetry && (
        <div>
          <Button size="sm" variant="secondary" onClick={onRetry}>
            {tr('Réessayer')}
          </Button>
        </div>
      )}
    </div>
  )
})
