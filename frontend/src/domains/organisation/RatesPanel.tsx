import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'

import { api } from '../../api'
import { day, eurosExact, localToday } from '../../lib/format'
import { Button } from '../../components/ui/Button'
import { askConfirm } from '../../components/ui/confirm'
import { Card, CardHeader } from '../../components/ui/Card'
import { Input, Select } from '../../components/ui/Field'
import { toast } from '../../components/ui/toast'
import { tr } from '../../lib/i18n'

/**
 * Taux journaliers par équipe (lot U) : coût standard chargé d'une journée, à partir d'une
 * date. Un nouveau taux ne réécrit pas le passé : chaque temps est valorisé au taux en vigueur
 * le jour où il a été passé. Les prestataires ne sont pas valorisés (leur coût est dans les
 * commandes). Sans taux, les temps restent comptés, sans coût.
 */
export function RatesPanel() {
  const qc = useQueryClient()
  const q = useQuery({ queryKey: ['rates'], queryFn: api.time.rates })
  const [team, setTeam] = useState('')
  const [amount, setAmount] = useState('')
  const [from, setFrom] = useState(localToday())
  const add = useMutation({
    mutationFn: () => api.time.addRate({ team_id: team, amount: Number(amount.replace(',', '.')), valid_from: from }),
    onSuccess: (r) => {
      qc.setQueryData(['rates'], r)
      qc.invalidateQueries({ queryKey: ['project-time'] })
      setAmount('')
      toast.success(tr('Taux enregistré'))
    },
    onError: (e: Error) => toast.error(e.message),
  })
  const remove = useMutation({
    mutationFn: (id: string) => api.time.removeRate(id),
    onSuccess: (r) => qc.setQueryData(['rates'], r),
    onError: (e: Error) => toast.error(e.message),
  })
  const data = q.data
  const submit = (e: FormEvent) => {
    e.preventDefault()
    if (team && Number(amount.replace(',', '.')) > 0 && from) add.mutate()
  }
  return (
    <Card>
      <CardHeader
        title={tr('Taux journaliers')}
        subtitle={tr('Coût standard chargé d’une journée, par équipe (rémunération, charges, part de structure). Il valorise les temps passés ; un nouveau taux s’applique à partir de sa date, sans réécrire le passé.')}
      />
      {data && data.rates.length === 0 && <p className="m-0 px-5 py-3 text-muted">{tr('Aucun taux : les temps passés sont comptés en jours, sans coût.')}</p>}
      {data && data.rates.length > 0 && (
        <ul className="m-0 flex list-none flex-col p-0">
          {data.rates.map((r) => (
            <li key={r.id} className="flex flex-wrap items-center justify-between gap-2 border-t border-line px-5 py-2.5">
              <span>
                <span className="font-semibold">{r.team}</span>{' '}{tr('· {eurosExact} par jour · à partir du {day}', { eurosExact: eurosExact(r.amount), day: day(r.valid_from) })}</span>
              <Button size="sm" variant="ghost" onClick={async () => (await askConfirm(tr('Retirer le taux de {team} ?', { team: r.team }), tr('Les temps passés de cette équipe seront valorisés sans ce taux. C’est définitif.'), tr('Retirer'))) && remove.mutate(r.id)}>{tr('Retirer')}</Button>
            </li>
          ))}
        </ul>
      )}
      {data && (
        <form onSubmit={submit} className="flex flex-wrap items-end gap-2 border-t border-line px-5 py-3">
          <Select aria-label={tr('Équipe')} value={team} onChange={(e) => setTeam(e.target.value)} className="w-56">
            <option value="">{tr('Équipe…')}</option>
            {data.teams.map((t) => (
              <option key={t.id} value={t.id}>
                {t.name}
              </option>
            ))}
          </Select>
          <Input aria-label={tr('Taux en euros par jour')} inputMode="decimal" placeholder={tr('€ par jour')} value={amount} onChange={(e) => setAmount(e.target.value)} className="w-32" />
          <Input aria-label={tr('À partir du')} type="date" value={from} onChange={(e) => setFrom(e.target.value)} className="w-44" />
          <Button type="submit" variant="secondary" disabled={add.isPending || !team || !amount}>{tr('Ajouter')}</Button>
        </form>
      )}
    </Card>
  )
}
