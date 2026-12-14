/**
 * Invitations reçues (1.0.4, test d'intrusion 0.8.1, C1 bis) : une organisation qui ajoute une
 * personne déjà inscrite ailleurs attend son accord. Le bandeau le lui demande, quelle que soit
 * l'organisation où elle est connectée ; rien ne s'ouvre là-bas avant qu'elle accepte.
 */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { api } from '../api'
import { notifyError } from '../lib/apiError'
import { tr } from '../lib/i18n'
import { Button } from './ui/Button'
import { toast } from './ui/toast'

export function InvitationsBanner() {
  const qc = useQueryClient()
  const received = useQuery({ queryKey: ['me', 'invitations'], queryFn: api.invitations.received, retry: false })
  const answer = useMutation({
    mutationFn: ({ id, accept }: { id: string; accept: boolean }) =>
      accept ? api.invitations.accept(id) : api.invitations.decline(id),
    onSuccess: (list, { accept }) => {
      qc.setQueryData(['me', 'invitations'], list)
      void qc.invalidateQueries({ queryKey: ['me'] })
      toast(accept ? tr('Invitation acceptée : l’organisation est dans votre choix des organisations') : tr('Invitation refusée'))
    },
    // Invitation retirée entre-temps, organisation suspendue : on le dit et la liste se relit
    onError: (e: Error) => {
      notifyError(e)
      void received.refetch()
    },
  })
  if (received.isError) {
    // Échec dit sans bloquer l'écran : une invitation en attente ne doit pas passer inaperçue
    return (
      <p role="status" className="m-0 border-b border-line px-gutter py-1 text-[length:var(--sl-text-small)] text-muted">
        {tr('Invitations reçues indisponibles pour le moment : rechargez la page plus tard.')}
      </p>
    )
  }
  const list = received.data ?? []
  if (list.length === 0) return null
  return (
    <div role="status" className="flex flex-col gap-2 border-b border-swell/40 bg-swell/10 px-gutter py-2 text-ink">
      {list.map((invitation) => (
        <div key={invitation.id} className="flex flex-wrap items-center gap-2">
          <p className="m-0 min-w-0 flex-1">
            {tr('« {organisation} » vous invite à rejoindre son espace. Rien ne vous y est ouvert sans votre accord.', {
              organisation: invitation.organisation,
            })}
          </p>
          <Button size="sm" variant="primary" busy={answer.isPending} onClick={() => answer.mutate({ id: invitation.id, accept: true })}>
            {tr('Accepter l’invitation')}
          </Button>
          <Button size="sm" variant="secondary" busy={answer.isPending} onClick={() => answer.mutate({ id: invitation.id, accept: false })}>
            {tr('Refuser')}
          </Button>
        </div>
      ))}
    </div>
  )
}
