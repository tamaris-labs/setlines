import type { ProjectDetail, ProjectPatch } from '../../api'
import { clientFigures } from '../../lib/client'
import { currencySymbol, euros } from '../../lib/format'
import { Card } from '../../components/ui/Card'
import { EditableNumber, EditableText } from '../../components/ui/Editable'
import { percentText, tr } from '../../lib/i18n'
import { MarginDetail, MarginMode } from './MarginDetail'

/**
 * Projet client (lot PB, rc.20) : client, contrat, chiffre d'affaires et marge prévus et
 * réalisés. Des montants saisis ou importés, pas une comptabilité ; mêmes droits que le budget.
 */
export function ClientPanel({ project: p, edit, save }: { project: ProjectDetail; edit: boolean; save: (body: ProjectPatch, label: string) => void }) {
  const amounts = p.access.can_see_amounts
  const sym = currencySymbol()
  const f = clientFigures(p)
  // Marge calculée (0.5.0, lot 6, maquette validée le 27/11) : CA réalisé − achats − temps valorisés
  const computed = p.margin_mode === 'computed'
  const money = (key: 'revenue_planned' | 'revenue_actual' | 'margin_planned' | 'margin_actual', label: string) => (
    <div className="flex min-w-0 flex-col gap-0.5 rounded-ui-sm bg-sunken px-3 py-2">
      <span className="text-[length:var(--sl-text-min)] text-muted">{label}</span>
      {!amounts ? (
        // Le survol ne se voit pas au toucher : la raison s'écrit, en petit
        <span className="text-muted" title={tr('Montants réservés aux responsables, aux pilotes et à la direction')}>
          — <span className="text-[length:var(--sl-text-min)]">{tr('Montant réservé')}</span>
        </span>
      ) : edit && !(computed && key === 'margin_actual') ? (
        <EditableNumber
          label={tr('{label} en k{sym}', { label, sym })}
          value={Math.round((p[key] ?? 0) / 1000)}
          display={euros(p[key])}
          min={key.startsWith('revenue') ? 0 : undefined}
          suffix={`k${sym}`}
          onSave={(v) => save({ [key]: v * 1000 }, tr('{label} modifié', { label }))}
          className="font-data font-semibold"
        />
      ) : (
        <span className="font-data font-semibold">
          {euros(p[key])}
          {computed && key === 'margin_actual' && f.actualRate !== null ? ` · ${percentText(f.actualRate)}` : ''}
        </span>
      )}
    </div>
  )
  return (
    <Card className="flex flex-col">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-line px-5 py-3">
        <h2 className="m-0 text-[length:var(--sl-panel-title)] font-display-style">{tr('Client et rentabilité')}</h2>
        {amounts && f.rate !== null && (
          <span className={f.rate < f.plannedRate! ? 'text-swell' : 'text-muted'}>{tr('Taux de marge {rate} %{v}', { rate: f.rate, v: f.plannedRate !== null ? tr(' (prévu {plannedRate} %)', { plannedRate: f.plannedRate }) : '' })}</span>
        )}
      </div>
      <div className="flex flex-col gap-3 px-5 py-4">
        <dl className="m-0 grid grid-cols-1 gap-2 sm:grid-cols-2">
          <div className="flex min-w-0 flex-col gap-0.5">
            <dt className="text-[length:var(--sl-text-min)] text-muted">{tr('Client')}</dt>
            <dd className="m-0 min-w-0">
              <EditableText label={tr('Client')} value={p.client_name ?? ''} placeholder={tr('Projet interne')} disabled={!edit} onSave={(v) => save({ client_name: v || null }, v ? tr('Client modifié') : tr('Client retiré'))} />
            </dd>
          </div>
          <div className="flex min-w-0 flex-col gap-0.5">
            <dt className="text-[length:var(--sl-text-min)] text-muted">{tr('Contrat')}</dt>
            <dd className="m-0 min-w-0">
              <EditableText label={tr('Référence du contrat')} value={p.contract_ref ?? ''} placeholder={tr('Référence')} disabled={!edit} onSave={(v) => save({ contract_ref: v || null }, tr('Contrat modifié'))} />
            </dd>
          </div>
        </dl>
        {amounts && edit && (p.client_name || p.revenue_planned != null) && <MarginMode p={p} save={save} />}
        {(p.client_name || p.revenue_planned != null) && (
          <div className="grid grid-cols-2 gap-2 lg:grid-cols-4">
            {money('revenue_planned', tr('CA prévu'))}
            {money('revenue_actual', tr('CA réalisé'))}
            {money('margin_planned', tr('Marge prévue'))}
            {money('margin_actual', computed && amounts ? tr('Marge réalisée (calculée)') : tr('Marge réalisée'))}
          </div>
        )}
        {amounts && <MarginDetail p={p} edit={edit} save={save} />}
        {amounts && f.warning && <p className="m-0 rounded-ui-sm bg-swell/12 px-3 py-2 text-swell">{f.warning}</p>}
      </div>
    </Card>
  )
}
