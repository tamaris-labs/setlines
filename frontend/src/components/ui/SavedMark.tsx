import { useMutationState, type MutationKey } from '@tanstack/react-query'
import { IconCheck } from '@tabler/icons-react'
import { useEffect, useState } from 'react'

import { cn } from '../../lib/cn'
import { tr } from '../../lib/i18n'

export type SaveState = { status: 'idle' | 'pending' | 'success' | 'error'; error?: unknown; at?: number }

/** Durée pendant laquelle « Enregistré » reste affiché après un succès */
export const SAVED_FOR = 3000

/**
 * Marque d'enregistrement (0.7.2, cahier § 8) : « Enregistrement… », puis « Enregistré » quelques
 * secondes, ou l'erreur, qui reste. Pour un écran enregistré champ par champ (fiche de tâche,
 * story, création à la volée) : on lit la dernière mutation qui porte `mutationKey`, sans rien
 * faire remonter des champs. L'état d'attente et le succès sont annoncés poliment, l'erreur
 * comme une alerte.
 */
export function SavedMark({ mutationKey, className, errors = true }: {
  mutationKey: MutationKey
  className?: string
  /** `false` quand l'écran notifie déjà l'erreur (une seule annonce) */
  errors?: boolean
}) {
  // Seuls les enregistrements faits depuis l'ouverture comptent : rouvrir une fiche ne redit pas
  // « Enregistré », ni une erreur d'avant
  const [since] = useState(() => Date.now())
  const states = useMutationState({
    filters: { mutationKey, predicate: (m) => m.state.submittedAt >= since },
    select: (m): SaveState => ({ status: m.state.status, error: m.state.error, at: m.state.submittedAt }),
  })
  const last = states.at(-1) ?? { status: 'idle' }
  return <SavedMarkView state={!errors && last.status === 'error' ? { status: 'idle' } : last} className={className} />
}

/**
 * Création à la volée (Kanban, lots) : l'écran suit son propre enregistrement. `track` attend la
 * promesse de l'ajout (vrai s'il a réussi ; l'échec, l'appelant le notifie déjà).
 */
export function useSaveState() {
  const [state, setState] = useState<SaveState>({ status: 'idle' })
  const track = async (saving: Promise<boolean>) => {
    setState({ status: 'pending' })
    const ok = await saving
    setState(ok ? { status: 'success', at: Date.now() } : { status: 'idle' })
    return ok
  }
  return [state, track] as const
}

/** La marque seule, à partir d'un état donné (catalogue, écran qui suit son propre enregistrement) */
export function SavedMarkView({ state, className }: { state: SaveState; className?: string }) {
  const [fresh, setFresh] = useState(false)
  useEffect(() => {
    if (state.status !== 'success') return setFresh(false)
    setFresh(true)
    const t = window.setTimeout(() => setFresh(false), SAVED_FOR)
    return () => window.clearTimeout(t)
  }, [state.status, state.at])
  return (
    // Vide, la marque ne prend aucune place (sa zone d'annonce reste, pour être lue au premier état)
    <div className={cn('flex flex-wrap items-center gap-2 text-[length:var(--sl-text-small)] [&:not(:has(>:not(:empty)))]:absolute [&:not(:has(>:not(:empty)))]:p-0', className)}>
      {/* Zone d'annonce toujours en place, même vide : masquée, elle n'est pas toujours lue */}
      <span aria-live="polite" className="inline-flex items-center gap-1">
        {state.status === 'pending' && <span className="text-muted">{tr('Enregistrement…')}</span>}
        {state.status === 'success' && fresh && (
          <span className="inline-flex items-center gap-1 text-calm" data-saved="">
            <IconCheck size={16} aria-hidden="true" />
            {tr('Enregistré')}
          </span>
        )}
      </span>
      {state.status === 'error' && (
        <span role="alert" className="text-danger">
          {tr('Non enregistré : {reason}', { reason: (state.error as Error | null)?.message || tr('Action refusée') })}
        </span>
      )}
    </div>
  )
}
