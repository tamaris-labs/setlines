import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'

import { api } from '../../api'
import { rateText } from '../../lib/benefits'
import { Badge } from '../../components/ui/Badge'
import { Button } from '../../components/ui/Button'
import { Card, CardHeader } from '../../components/ui/Card'
import { Input } from '../../components/ui/Field'
import { toast } from '../../components/ui/toast'
import { tr } from '../../lib/i18n'

const small = 'text-[length:var(--sl-text-small)]'

/**
 * VAN et TRI dans le retour sur investissement (rc.21.1, lot SH, décision D3) : activables par
 * toute organisation, désactivés par défaut. Pour une organisation publique, l'option est « non
 * recommandée », explication à côté, et reste activable en connaissance de cause.
 */
export function RoiSettingsPanel() {
  const qc = useQueryClient()
  const q = useQuery({ queryKey: ['admin', 'roi-settings'], queryFn: api.benefits.settings })
  const s = q.data
  const [rate, setRate] = useState<string | null>(null)
  const save = useMutation({
    mutationFn: (body: { npv_enabled: boolean; discount_rate: number | null }) => api.benefits.saveSettings(body),
    onSuccess: (next) => {
      qc.setQueryData(['admin', 'roi-settings'], next)
      void qc.invalidateQueries({ queryKey: ['benefits'] })
      setRate(null)
      toast.success(next.npv_enabled ? tr('VAN et TRI activés') : tr('VAN et TRI désactivés'))
    },
    onError: (e: Error) => toast.error(e.message),
  })
  if (!s) return null
  const shown = rate ?? String(Math.round(s.discount_rate * 1000) / 10).replace('.', ',')
  const parsed = Number(shown.replace(',', '.')) / 100
  const valid = Number.isFinite(parsed) && parsed >= 0 && parsed <= 0.2
  return (
    <Card>
      <CardHeader title={tr('Valeur actuelle nette et taux de rentabilité')} subtitle={tr('Dans le retour sur investissement des projets : flux par année, VAN au taux d’actualisation choisi, TRI. Chaque chiffre est expliqué.')} />
      <div className="flex flex-col gap-3 border-t border-line px-5 py-3">
        <label className="flex items-start gap-2">
          <input type="checkbox" className="mt-1" checked={s.npv_enabled} disabled={save.isPending} onChange={(e) => save.mutate({ npv_enabled: e.target.checked, discount_rate: valid ? parsed : null })} />
          <span className="flex flex-col gap-0.5">
            <span className="font-medium">
              {tr('Calculer la VAN et le TRI')}{' '}
              {!s.recommended && <Badge tone="swell">{tr('Non recommandé pour le secteur public')}</Badge>}
            </span>
            {!s.recommended ? (
              <span className={`${small} text-muted`}>{tr('Les gains d’un projet public sont surtout non financiers : service rendu, conformité, sécurité. Un TRI calculé sur des gains estimés donne une impression de précision trompeuse ; le bilan des bénéfices en dit plus. L’activation reste possible, en connaissance de cause.')}</span>
            ) : (
              <span className={`${small} text-muted`}>{tr('Utile pour comparer des projets d’investissement entre eux et au coût de l’argent de l’entreprise.')}</span>
            )}
          </span>
        </label>
        {s.npv_enabled && (
          <form
            className="flex flex-wrap items-end gap-2"
            onSubmit={(e) => {
              e.preventDefault()
              if (valid) save.mutate({ npv_enabled: true, discount_rate: parsed })
            }}
          >
            <label className={`${small} flex flex-col gap-0.5`}>
              {tr('Taux d’actualisation (%)')}
              <Input inputMode="decimal" value={shown} onChange={(e) => setRate(e.target.value)} className="w-28" aria-invalid={!valid} />
            </label>
            <Button type="submit" size="sm" disabled={!valid || rate === null || save.isPending}>{tr('Enregistrer')}</Button>
            <span className={`${small} text-muted`}>{tr('Actuellement {rate}. De 0 à 20 % ; 4 % si vous n’en choisissez pas.', { rate: rateText(s.discount_rate) ?? '—' })}</span>
          </form>
        )}
      </div>
    </Card>
  )
}
