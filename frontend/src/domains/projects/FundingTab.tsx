/**
 * Recettes et subventions d'un projet (0.3.0), à côté des dépenses : ce qui vient en face du
 * budget, et le reste à charge (prévu moins acquis et encaissé). Mêmes droits que le budget.
 */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'

import { api, type Funding, type FundingKind, type FundingStatus } from '../../api'
import { eurosExact } from '../../lib/format'
import { Badge } from '../../components/ui/Badge'
import { Button } from '../../components/ui/Button'
import { askConfirm } from '../../components/ui/confirm'
import { Input, Select } from '../../components/ui/Field'
import { toast } from '../../components/ui/toast'
import { tr } from '../../lib/i18n'

const statusLabel = (s: FundingStatus) => ({ expected: tr('attendu'), granted: tr('acquis'), received: tr('encaissé') })[s]
const STATUSES: FundingStatus[] = ['expected', 'granted', 'received']

export function FundingTab({ projectId, unit }: { projectId: string; unit: string }) {
  const qc = useQueryClient()
  const query = useQuery({ queryKey: ['funding', projectId], queryFn: () => api.funding.get(projectId) })
  const set = (f: Funding) => qc.setQueryData(['funding', projectId], f)
  const onError = (e: Error) => toast.error(e.message)
  const [form, setForm] = useState({ kind: 'grant' as FundingKind, label: '', source: '', fiscal_year: '', amount: '' })
  const add = useMutation({
    mutationFn: () =>
      api.funding.add(projectId, {
        kind: form.kind,
        label: form.label.trim(),
        source: form.source.trim() || null,
        fiscal_year: form.fiscal_year ? Number(form.fiscal_year) : null,
        amount: Number(form.amount),
      }),
    onSuccess: (f) => {
      set(f)
      setForm({ ...form, label: '', source: '', amount: '' })
    },
    onError,
  })
  const change = useMutation({ mutationFn: ({ id, status }: { id: string; status: FundingStatus }) => api.funding.update(id, { status }), onSuccess: set, onError })
  const remove = useMutation({ mutationFn: api.funding.remove, onSuccess: set, onError })
  const f = query.data
  if (!f) return null
  const submit = (e: FormEvent) => {
    e.preventDefault()
    if (form.label.trim() && Number(form.amount) > 0) add.mutate()
  }
  return (
    <>
      <p className="m-0 flex flex-wrap gap-x-5 gap-y-0.5 border-b border-line px-5 py-3 text-muted">
        <span>{tr('acquis {amount}', { amount: eurosExact(f.granted + f.received) })}</span>
        <span>{tr('dont encaissé {amount}', { amount: eurosExact(f.received) })}</span>
        <span>{tr('attendu {amount}', { amount: eurosExact(f.expected) })}</span>
        <span className="font-semibold text-ink">{tr('reste à charge {amount} {unit}', { amount: eurosExact(f.remaining), unit: tr(unit) })}</span>
      </p>
      <ul className="m-0 flex list-none flex-col p-0">
        {f.items.length === 0 && <li className="px-5 py-4 text-muted">{tr('Aucune recette ni subvention.')}</li>}
        {f.items.map((x) => (
          <li key={x.id} className="flex flex-wrap items-center gap-x-3 gap-y-1 border-b border-line px-5 py-2.5 last:border-b-0">
            <Badge tone={x.kind === 'grant' ? 'accent' : 'neutral'}>{f.kinds[x.kind] ?? x.kind}</Badge>
            {x.fiscal_year && <span className="text-muted">{x.fiscal_year}</span>}
            <span className="flex min-w-0 flex-1 basis-40 flex-col">
              <span className="font-semibold break-words">{x.label}</span>
              {x.source && <span className="text-[length:var(--sl-text-min)] text-muted">{x.source}</span>}
            </span>
            <span className="shrink-0 font-data whitespace-nowrap">{eurosExact(x.amount)}</span>
            {f.can_edit ? (
              <Select aria-label={tr('État de {label}', { label: x.label })} value={x.status} onChange={(e) => change.mutate({ id: x.id, status: e.target.value as FundingStatus })} className="w-auto">
                {STATUSES.map((s) => (
                  <option key={s} value={s}>{statusLabel(s)}</option>
                ))}
              </Select>
            ) : (
              <span className="text-muted">{statusLabel(x.status)}</span>
            )}
            {f.can_edit && (
              <Button size="sm" variant="ghost" aria-label={tr('Retirer {label}', { label: x.label })} onClick={async () => (await askConfirm(tr('Retirer « {label} » ?', { label: x.label }), tr('Son montant ne compte plus en face du budget. C’est définitif.'), tr('Retirer'))) && remove.mutate(x.id)}>
                ×
              </Button>
            )}
          </li>
        ))}
      </ul>
      {f.can_edit && (
        <form onSubmit={submit} className="flex flex-wrap items-end gap-2 border-t border-line px-5 py-3">
          <Select aria-label={tr('Nature du financement')} value={form.kind} onChange={(e) => setForm({ ...form, kind: e.target.value as FundingKind })} className="w-auto">
            {(Object.keys(f.kinds) as FundingKind[]).map((k) => (
              <option key={k} value={k}>{f.kinds[k]}</option>
            ))}
          </Select>
          <div className="min-w-[10rem] flex-1">
            <Input aria-label={tr('Libellé du financement')} placeholder={tr('Dotation de soutien à l’investissement')} value={form.label} onChange={(e) => setForm({ ...form, label: e.target.value })} />
          </div>
          <Input aria-label={tr('Financeur')} placeholder={tr('Financeur')} value={form.source} onChange={(e) => setForm({ ...form, source: e.target.value })} className="w-40" />
          <Input aria-label={tr('Exercice')} type="number" min={2000} max={2100} placeholder={tr('Exercice')} value={form.fiscal_year} onChange={(e) => setForm({ ...form, fiscal_year: e.target.value })} className="w-24" />
          <Input aria-label={tr('Montant {unit}', { unit: tr(unit) })} type="number" min={0} step="0.01" placeholder={`€ ${tr(unit)}`} value={form.amount} onChange={(e) => setForm({ ...form, amount: e.target.value })} className="w-32" />
          <Button type="submit" variant="secondary" disabled={add.isPending}>{tr('Ajouter')}</Button>
        </form>
      )}
    </>
  )
}
