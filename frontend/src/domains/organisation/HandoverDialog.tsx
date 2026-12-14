import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'

import { api, type LeftoverKind, type LeftoverLine, type Person } from '../../api'
import { Button } from '../../components/ui/Button'
import { Combobox } from '../../components/ui/Combobox'
import { Dialog, DialogContent } from '../../components/ui/Dialog'
import { toast } from '../../components/ui/toast'
import { day } from '../../lib/format'
import { tr } from '../../lib/i18n'

const KIND: Record<LeftoverKind, string> = {
  task: tr('Tâche'),
  action: tr('Action'),
  arbitration: tr('Arbitrage à rendre'),
  role: tr('Responsable du projet'),
  week: tr('Temps'),
}
const ORDER: LeftoverKind[] = ['arbitration', 'task', 'action', 'role', 'week']

const key = (l: Pick<LeftoverLine, 'kind' | 'id'>) => `${l.kind}:${l.id}`

/**
 * « À reprendre » (0.6.1, étude personnes défaillantes § 5 C2) : ce qui reste au nom d'une
 * personne désactivée ou partie, et « Confier à… » en un geste, avec exception par ligne (une case
 * décochée n'est pas confiée). Proposée après une désactivation, elle se ferme et se retrouve par
 * le menu de la personne. Les semaines de temps non envoyées se lisent seulement : seule la
 * personne envoie sa semaine. Les rôles de pilote restent dans cet écran, pas ici.
 */
export function HandoverDialog({ person, people, onClose }: { person: Person; people: Person[]; onClose: () => void }) {
  const qc = useQueryClient()
  const left = useQuery({ queryKey: ['handover', person.membership_id], queryFn: () => api.handover.get(person.membership_id) })
  const [to, setTo] = useState('')
  const [off, setOff] = useState<Set<string>>(new Set())
  const [refused, setRefused] = useState<{ kind: string; id: string; reason: string }[]>([])
  const lines = [...(left.data?.lines ?? [])].sort((a, b) => ORDER.indexOf(a.kind) - ORDER.indexOf(b.kind))
  const movable = lines.filter((l) => l.can_hand_over)
  const chosen = movable.filter((l) => !off.has(key(l)))
  const give = useMutation({
    mutationFn: () => api.handover.give(person.membership_id, to, chosen.map((l) => ({ kind: l.kind, id: l.id }))),
    onSuccess: (out) => {
      qc.setQueryData(['handover', person.membership_id], out.left)
      qc.invalidateQueries({ queryKey: ['arbitrations'] })
      qc.invalidateQueries({ queryKey: ['me', 'work'] })
      setRefused(out.refused)
      if (out.done) toast.success(out.done > 1 ? tr('{n} éléments confiés', { n: out.done }) : tr('1 élément confié'))
    },
    onError: (e: Error) => toast.error(e.message),
  })
  const options = people
    .filter((p) => p.active && p.user.id !== person.user.id && p.account_type === 'member')
    .map((p) => ({ id: p.user.id, label: p.user.name, hint: p.user.title ?? undefined }))
  const why = (l: LeftoverLine) => refused.find((r) => r.kind === l.kind && r.id === l.id)?.reason
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent
        title={tr('À reprendre : {name}', { name: person.user.name })}
        description={tr('Ce qui reste à son nom sur les projets que vous modifiez. Chaque reprise est écrite au journal du projet.')}
      >
        {left.isPending ? (
          <p className="m-0 text-muted">{tr('Chargement…')}</p>
        ) : lines.length === 0 ? (
          <p className="m-0 text-muted">{tr('Rien ne reste à son nom sur vos projets.')}</p>
        ) : (
          <div className="flex flex-col gap-4">
            <ul className="m-0 flex list-none flex-col p-0">
              {lines.map((l) => (
                <li key={key(l)} className="flex flex-wrap items-start gap-3 border-t border-line py-2 first:border-t-0">
                  {l.can_hand_over ? (
                    <input
                      type="checkbox"
                      className="mt-1 shrink-0"
                      aria-label={tr('Confier : {title}', { title: l.title })}
                      checked={!off.has(key(l))}
                      onChange={(e) => setOff((prev) => {
                        const next = new Set(prev)
                        if (e.target.checked) next.delete(key(l))
                        else next.add(key(l))
                        return next
                      })}
                    />
                  ) : (
                    <span className="mt-1 w-4 shrink-0" aria-hidden="true" />
                  )}
                  <span className="flex min-w-0 flex-1 flex-col">
                    <span className="font-semibold">{l.title}</span>
                    <span className="text-[length:var(--sl-text-small)] text-muted">
                      {KIND[l.kind]} · {l.project}
                      {l.due ? ` · ${day(l.due, false)}` : ''}
                      {!l.can_hand_over ? ` · ${tr('seule la personne envoie sa semaine')}` : ''}
                    </span>
                    {why(l) && <span className="text-[length:var(--sl-text-small)] text-rough">{why(l)}</span>}
                  </span>
                </li>
              ))}
            </ul>
            {movable.length > 0 && (
              <div className="flex flex-wrap items-end gap-3">
                <div className="min-w-56 flex-1">
                  <Combobox aria-label={tr('Confier à…')} placeholder={tr('Confier à…')} value={to} onChange={setTo} options={options} recentKey="person" />
                </div>
                <Button disabled={!to || chosen.length === 0 || give.isPending} onClick={() => give.mutate()}>
                  {tr('Confier la sélection')}
                </Button>
              </div>
            )}
          </div>
        )}
        <div className="mt-4 flex justify-end">
          <Button variant="ghost" onClick={onClose}>{tr('Fermer')}</Button>
        </div>
      </DialogContent>
    </Dialog>
  )
}
