import { useQuery } from '@tanstack/react-query'

import { api } from '../../api'
import { tr } from '../../lib/i18n'

/**
 * La demande d'où vient un projet, au téléphone (retour du 2 novembre) : le fil complet est replié
 * sous « Détails », ce lien reste dans le premier écran. Illisible ou absente : rien.
 */
export function OriginLink({ projectId }: { projectId: string }) {
  const q = useQuery({ queryKey: ['context', 'project', projectId], queryFn: () => api.context('project', projectId), staleTime: 30_000 })
  const origin = q.data?.trail.find((s) => s.kind === 'request')
  if (!origin?.link) return null
  return (
    <section aria-label={tr('Demande d\'origine')} className="flex items-baseline justify-between gap-x-3">
      <span className="shrink-0 text-muted">{tr('Demande d\'origine')}</span>
      <a href={origin.link} className="flex min-h-[var(--sl-target-min)] min-w-0 items-center text-accent no-underline">
        <span className="truncate" title={origin.label}>{origin.label}</span>
        <span aria-hidden="true" className="shrink-0">&nbsp;›</span>
      </a>
    </section>
  )
}
