import { ApiError } from '../api'
import { tr } from '../lib/i18n'
import { ErrorNotice } from './ui/ErrorNotice'

/**
 * Refus explicite d'une page réservée (rc.25, B-29) : jamais une page vide. Un seul gabarit
 * (#311, USA-07) : titre, raison, lien de retour.
 *
 * `inline` (0.7.2, cahier § 7) : le refus d'un bloc dans un écran qui a déjà son en-tête ; ni
 * titre de niveau 1, ni largeur, ni lien de retour, annoncé poliment. `contact` dit à qui demander
 * l'accès ; l'appelant ne le passe que si la personne voit déjà l'objet, jamais pour un objet
 * qu'elle ne peut pas voir (qui reste « introuvable »).
 */
export function AccessDenied({
  message,
  title,
  back,
  inline,
  contact,
}: {
  message: string
  title?: string
  back?: { href: string; label: string }
  inline?: boolean
  contact?: string
}) {
  if (inline)
    return (
      <div role="status" className="flex flex-col gap-1 rounded-ui-sm border border-line px-3 py-2">
        <p className="m-0 font-semibold">{title ?? tr('Accès réservé')}</p>
        <p className="m-0 text-muted">{message}</p>
        {contact && <p className="m-0 text-muted">{contact}</p>}
      </div>
    )
  return (
    <div role="alert" className="mx-auto flex w-full max-w-page flex-col gap-2 py-8">
      <h1 className="m-0 text-[length:var(--sl-page-title)] font-display-style text-ink">{title ?? tr('Accès réservé')}</h1>
      <p className="m-0 text-muted">{message}</p>
      {contact && <p className="m-0 text-muted">{contact}</p>}
      <a href={back?.href ?? '#/'} className="sl-link">{back?.label ?? tr('Retour à l’accueil')}</a>
    </div>
  )
}

/**
 * Échec de chargement d'un écran : un refus (403) prend le gabarit ci-dessus, le reste l'avis
 * d'erreur commun (`ErrorNotice`, cahier 0.7, § 4.4), dont ce nom reste l'alias. Les écrans
 * migrés passent par `QueryState` (0.7.2), qui distingue aussi l'introuvable et la panne.
 */
export function LoadFailure({ error, fallback, onRetry }: { error: unknown; fallback: string; onRetry?: () => void }) {
  if (error instanceof ApiError && error.status === 403) return <AccessDenied message={error.message} />
  return <ErrorNotice error={error ?? new Error(fallback)} fallback={fallback} onRetry={onRetry} />
}
