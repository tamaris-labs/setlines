import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'

import { api } from '../../api'
import { dismissedSuggestions, dismissSuggestion, nextSuggestion, suggestionText } from '../../lib/suggestions'
import { tr } from '../../lib/i18n'
import { useMe } from '../../lib/session'
import { Button } from '../../components/ui/Button'
import { toast } from '../../components/ui/toast'

/**
 * Une fonction avancée se propose quand le besoin apparaît (0.3.1) : une phrase discrète, une
 * seule à la fois, refusable (« Plus tard »). Elle ne s'adresse qu'à l'administration, qui seule
 * peut activer une fonction ; la démonstration, partagée, n'en propose pas.
 */
export function FeatureSuggestion() {
  const qc = useQueryClient()
  const me = useMe().data
  const allowed = Boolean(me?.is_admin) && !me?.demo_organisation && !me?.second_factor_due
  const user = me?.user.id ?? ''
  const [, refresh] = useState(0)
  const list = useQuery({ queryKey: ['suggestions'], queryFn: api.modules.suggestions, enabled: allowed, retry: false })
  const activate = useMutation({
    mutationFn: (module: string) => api.modules.set({ hidden: (me?.hidden_modules ?? []).filter((m) => m !== module) }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['me'], exact: true })
      qc.invalidateQueries({ queryKey: ['modules'] })
      qc.invalidateQueries({ queryKey: ['suggestions'] })
      toast.success(tr('Fonction activée'))
    },
    onError: (e: Error) => toast.error(e.message),
  })
  const next = allowed ? nextSuggestion(list.data ?? [], dismissedSuggestions(user)) : null
  if (!next) return null
  const { name, text } = suggestionText(next)
  return (
    <aside aria-label={tr('Fonction proposée')} className="flex flex-wrap items-center gap-x-4 gap-y-2 rounded-ui border border-line bg-sunken px-4 py-2.5">
      <p className="m-0 min-w-0 flex-1 text-muted">{text}</p>
      <span className="flex items-center gap-2">
        <Button size="sm" variant="secondary" disabled={activate.isPending} onClick={() => activate.mutate(next.module)}>
          {tr('Activer {name}', { name })}
        </Button>
        <button
          type="button"
          className="sl-link"
          onClick={() => {
            dismissSuggestion(user, next.module)
            refresh((n) => n + 1)
          }}
        >
          {tr('Plus tard')}
        </button>
      </span>
    </aside>
  )
}
