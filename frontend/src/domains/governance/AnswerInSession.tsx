import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'

import { api, type CommitteeLine } from '../../api'
import { Button } from '../../components/ui/Button'
import { Input } from '../../components/ui/Field'
import { optionLabel } from '../../lib/arbitrations'
import { tr } from '../../lib/i18n'

type Pending = CommitteeLine['pending'][number]

/**
 * Rendre un arbitrage en séance (0.5.3) : seulement pour sa destinataire, qu'elle présente ou
 * suive la séance au téléphone (`mine`, calculé par le serveur). Même geste et même règle que
 * l'écran Arbitrages (`answer_arbitration`, « seul le destinataire ») : la décision entre au
 * registre du projet. Adressé à l'instance du comité (`body_id`), qui tient le comité et fait
 * avancer le projet le rend au nom de l'instance. Les autres voient l'arbitrage en attente.
 */
export function AnswerInSession({ committeeId, pending }: { committeeId: string; pending: Pending }) {
  const qc = useQueryClient()
  const [open, setOpen] = useState(false)
  const [option, setOption] = useState<number | null>(null)
  const [note, setNote] = useState('')
  const answer = useMutation({
    mutationFn: async () => {
      const answer = note.trim() || null
      if (pending.body_id) await api.committees.answerForBody(committeeId, pending.id, { option: option ?? 0, answer })
      else await api.arbitrations.answer(pending.id, { outcome: 'decided', option, answer })
    },
    onSuccess: () => {
      setOpen(false)
      void qc.invalidateQueries({ queryKey: ['committee', committeeId] })
      void qc.invalidateQueries({ queryKey: ['arbitrations'] })
    },
  })
  const options = pending.options ?? []
  if (!pending.mine || options.length === 0) return null
  if (!open)
    return (
      <Button size="sm" variant="secondary" onClick={() => setOpen(true)}>
        {pending.body_id ? tr('Rendre au nom de {body}', { body: pending.recipient }) : tr('Rendre l’arbitrage')}
      </Button>
    )
  return (
    <form
      className="flex w-full flex-col gap-2"
      onSubmit={(e) => {
        e.preventDefault()
        if (option !== null) answer.mutate()
      }}
    >
      <fieldset className="m-0 flex flex-col gap-1 border-0 p-0">
        <legend className="mb-1 font-semibold">{tr('Votre arbitrage')}</legend>
        {options.map((label, i) => (
          <label key={i} className="flex items-center gap-2">
            <input type="radio" name={`option-${pending.id}`} checked={option === i} onChange={() => setOption(i)} />
            {optionLabel(pending.investment, label)}
          </label>
        ))}
      </fieldset>
      <Input aria-label={tr('Précision (facultatif)')} placeholder={tr('Précision (facultatif)')} maxLength={2000} value={note} onChange={(e) => setNote(e.target.value)} />
      {answer.isError && (
        <p role="alert" className="m-0 text-danger">
          {(answer.error as Error).message}
        </p>
      )}
      <span className="flex flex-wrap gap-2">
        <Button type="submit" variant="primary" disabled={option === null || answer.isPending}>
          {tr('Rendre l’arbitrage')}
        </Button>
        <Button type="button" variant="ghost" onClick={() => setOpen(false)}>
          {tr('Annuler')}
        </Button>
      </span>
    </form>
  )
}
