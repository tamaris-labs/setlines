import { useEffect, useRef, useState, type ReactNode } from 'react'

import { ApiError } from '../../api/client'
import { tr } from '../../lib/i18n'
import { AccessDenied } from '../AccessDenied'
import { ErrorNotice } from './ErrorNotice'
import { Loading, type SkeletonShape } from './Skeleton'

/** Ce que lit l'enveloppe d'une requête de React Query (v5) */
export interface QueryLike<T> {
  data?: T
  isPending: boolean
  isError: boolean
  error: unknown
  /** « idle » pour une requête désactivée (`enabled: false`) : pas de squelette sans fin */
  fetchStatus?: 'fetching' | 'paused' | 'idle'
  refetch: () => unknown
}

/** Texte d'un échec de chargement : l'introuvable, la panne, le réseau (le refus a son gabarit) */
function loadFailureText(error: unknown, fallback: string): string {
  // Projet confidentiel vu en ligne masquée (tri du 16/12) : la personne sait qu'il existe
  if (error instanceof ApiError && error.code === 'project.confidential') return tr('Projet confidentiel, réservé à son équipe')
  if (error instanceof ApiError && error.status === 404)
    return tr('Introuvable. L’élément a peut-être été supprimé, ou vous n’y avez pas accès.')
  if (typeof navigator !== 'undefined' && navigator.onLine === false) return tr('Hors connexion : vérifiez le réseau, puis réessayez.')
  return fallback
}

/**
 * Enveloppe commune d'une requête (cahier 0.7, § 7) : un écran n'écrit plus son chargement, son
 * vide ni son échec.
 * - Chargement : le squelette (`Loading`), seulement si la requête part vraiment.
 * - Échec : 403 → `AccessDenied` dans l'écran ; 404 → « introuvable » ; le reste → la panne, avec
 *   « Réessayer ». « Introuvable » n'est plus la réponse à tout.
 * - Vide : `empty` quand `isEmpty(data)`.
 * Pendant un nouvel essai, le focus reste dans l'avis (« Nouvel essai… ») ; au succès, il passe au
 * contenu (`main`), jamais sur `body`.
 */
export function QueryState<T>({
  query,
  isEmpty,
  empty,
  lines,
  shape,
  fallback,
  contact,
  children,
}: {
  query: QueryLike<T>
  isEmpty?: (data: T) => boolean
  empty?: ReactNode
  lines?: number
  shape?: SkeletonShape
  /** Texte de la panne, propre à l'écran : « Les demandes ne se sont pas chargées. » */
  fallback: string
  /** À qui demander l'accès, pour un objet que la personne voit déjà */
  contact?: string
  children: (data: T) => ReactNode
}) {
  const box = useRef<HTMLDivElement>(null)
  const [retried, setRetried] = useState(false)
  const fetching = query.fetchStatus !== 'idle'

  useEffect(() => {
    if (retried && query.data !== undefined && !query.isError) {
      setRetried(false)
      document.getElementById('contenu')?.focus()
    }
  }, [retried, query.data, query.isError])

  if (query.isError) {
    const error = query.error
    if (error instanceof ApiError && error.status === 403)
      return <AccessDenied inline message={error.message} contact={contact} />
    const again = fetching && retried
    return (
      <div ref={box} tabIndex={-1} className="outline-none">
        {again ? (
          <p role="status" className="m-0 text-muted">
            {tr('Nouvel essai…')}
          </p>
        ) : (
          <ErrorNotice
            error={new Error(loadFailureText(error, fallback))}
            onRetry={() => {
              setRetried(true)
              box.current?.focus()
              void query.refetch()
            }}
          />
        )}
      </div>
    )
  }
  if (query.isPending) return fetching ? <Loading lines={lines} shape={shape} /> : null
  const data = query.data as T
  if (isEmpty?.(data) && empty !== undefined) return <>{empty}</>
  return <>{children(data)}</>
}
