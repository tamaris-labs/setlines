/**
 * Alertes ciblées (P32, 0.3.0) : « prévenez-moi si un projet de ma direction passe en grosse
 * mer ». Chacun les pose pour lui-même ; elles partent aussitôt, et seulement pour un projet que
 * la personne lit au moment où sa météo change (droits vérifiés par le serveur).
 */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'

import { api } from '../../api'
import { Button } from '../../components/ui/Button'
import { Select } from '../../components/ui/Field'
import { toast } from '../../components/ui/toast'
import { tr } from '../../lib/i18n'

type Level = 'rough' | 'swell'

export function WeatherAlerts() {
  const qc = useQueryClient()
  const alerts = useQuery({ queryKey: ['alerts'], queryFn: api.alerts.list })
  const meta = useQuery({ queryKey: ['meta'], queryFn: api.meta })
  const [unit, setUnit] = useState('')
  const [level, setLevel] = useState<Level>('rough')
  const done = () => qc.invalidateQueries({ queryKey: ['alerts'] })
  const add = useMutation({
    mutationFn: () => api.alerts.set({ org_unit_id: unit || null, level }),
    onSuccess: () => {
      done()
      toast.success(tr('Alerte enregistrée'))
    },
    onError: (e: Error) => toast.error(e.message),
  })
  const remove = useMutation({ mutationFn: api.alerts.remove, onSuccess: done, onError: (e: Error) => toast.error(e.message) })
  const unitWord = meta.data?.unit_label ? tr(meta.data.unit_label).toLowerCase() : tr('direction')
  const levelLabel: Record<Level, string> = { rough: tr('passe en grosse mer'), swell: tr('passe en houle ou en grosse mer') }
  return (
    <div className="mt-2 flex flex-col gap-2 border-t border-line pt-3">
      <p className="m-0 font-semibold">{tr('Alertes météo')}</p>
      <p className="m-0 text-[length:var(--sl-text-small)] text-muted">{tr('Prévenu aussitôt quand un projet que vous lisez franchit le seuil choisi.')}</p>
      {(alerts.data ?? []).length > 0 && (
        <ul className="m-0 flex list-none flex-col gap-1 p-0">
          {(alerts.data ?? []).map((a) => (
            <li key={a.id} className="flex flex-wrap items-center gap-2">
              <span>
                {tr('Un projet de {scope} {what}', { scope: a.org_unit ?? tr('tout ce que je lis'), what: levelLabel[a.level] })}
              </span>
              <Button size="sm" variant="ghost" disabled={remove.isPending} onClick={() => remove.mutate(a.id)}>{tr('Retirer')}</Button>
            </li>
          ))}
        </ul>
      )}
      <div className="flex flex-wrap items-center gap-2">
        <span>{tr('Prévenez-moi si un projet de')}</span>
        <Select aria-label={tr('Périmètre de l’alerte ({unit})', { unit: unitWord })} value={unit} onChange={(e) => setUnit(e.target.value)} className="w-auto">
          <option value="">{tr('tout ce que je lis')}</option>
          {(meta.data?.org_units ?? []).map((u) => (
            <option key={u.id} value={u.id}>{u.name}</option>
          ))}
        </Select>
        <Select aria-label={tr('Seuil de l’alerte')} value={level} onChange={(e) => setLevel(e.target.value as Level)} className="w-auto">
          <option value="rough">{levelLabel.rough}</option>
          <option value="swell">{levelLabel.swell}</option>
        </Select>
        <Button size="sm" variant="secondary" disabled={add.isPending} onClick={() => add.mutate()}>{tr('Ajouter l’alerte')}</Button>
      </div>
    </div>
  )
}
