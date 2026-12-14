import { useQuery } from '@tanstack/react-query'

import { api } from '../../api'
import { frDate } from '../../lib/instances'
import { euros, pct } from '../../lib/format'
import { baselineGap, costLabel, projectionScope, slipLabel } from '../../lib/projection'
import { aiStatusQuery, openAssistant } from '../../components/AssistantPanel'
import { Button } from '../../components/ui/Button'
import { Card } from '../../components/ui/Card'
import { Detail } from '../../components/ui/Detail'
import { QueryState } from '../../components/ui/QueryState'
import { tr, locale } from '../../lib/i18n'

const num = (v: number, digits = 1) => v.toLocaleString(locale(), { maximumFractionDigits: digits })
const ratio = (v: number) => v.toLocaleString(locale(), { minimumFractionDigits: 2, maximumFractionDigits: 2 })

const tone = (v: number | null) => (v === null ? 'text-ink' : v >= 0.95 ? 'text-calm' : v >= 0.8 ? 'text-swell' : 'text-rough')

/** Projection calculée (valeur acquise) ; l'assistant peut l'expliquer, il ne la calcule pas. */
export function ProjectionPanel({ projectId }: { projectId: string }) {
  const query = useQuery({ queryKey: ['projection', projectId], queryFn: () => api.projection(projectId) })
  const ai = useQuery(aiStatusQuery)
  const p = query.data
  // Un échec se dit, avec « Réessayer » ; pendant le chargement, rien (panneau d'appoint)
  if (!p)
    return query.isError ? (
      <Card pad="md">
        <QueryState query={query} fallback={tr('La projection ne s’est pas chargée. Réessayez dans un instant.')}>
          {() => null}
        </QueryState>
      </Card>
    ) : null
  const scope = projectionScope(p)
  const slip = slipLabel(p.slip_days)
  const reference = p.planned_end ? tr('le {day}{v}', { day: frDate(p.planned_end), v: p.scope === 'visible' ? tr(' (fin de vos tâches)') : '' }) : ''
  const slipNote = !slip || !reference ? undefined : p.slip_days === 0 ? tr('Tenue : {reference}', { reference }) : tr('{slip} sur {reference}', { slip, reference })

  return (
    <Card className="flex flex-col">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line px-5 py-3">
        <h2 className="m-0 text-[length:var(--sl-panel-title)] font-display-style">{tr('Projection')}</h2>
        {ai.data?.enabled && (
          <Button size="sm" variant="ghost" onClick={() => openAssistant('projection')}>{tr('Expliquer')}</Button>
        )}
      </div>
      <div className="flex flex-col gap-3 px-5 py-4">
        {scope && <p className="m-0 text-[length:var(--sl-text-small)] text-muted">{scope}</p>}
        {/* En deux lignes (simplicité, P3, 0.7.3) : le verdict, puis la fin projetée ; les indices
            et le coût sous « Détail de la projection », replié */}
        <p className="m-0 font-semibold">{p.verdict}</p>
        <p className="m-0">
          {tr('Fin projetée')}{' : '}
          <span className={`font-data font-semibold ${p.slip_days && p.slip_days > 14 ? 'text-rough' : 'text-ink'}`}>{p.forecast_end ? frDate(p.forecast_end) : '—'}</span>
          {slipNote && <span className="text-muted">{' · '}{slipNote}</span>}
        </p>
        <Detail label={tr('Détail de la projection')} defaultOpen={false}>
          <dl className="m-0 grid grid-cols-2 gap-x-4 gap-y-2">
            <Item label={tr('Prévu à date')} value={p.planned_pct === null ? '—' : `${pct(num(p.planned_pct, 0))}`} />
            <Item label={tr('Réalisé')} value={p.earned_pct === null ? '—' : `${pct(num(p.earned_pct, 0))}`} />
            <Item label={tr('Rythme (SPI)')} hint={tr('Avancement réalisé divisé par l’avancement prévu à cette date : sous 1, le projet est en retard.')} note={tr('Fait ÷ prévu à ce jour : sous 1, en retard.')} value={p.spi === null ? '—' : ratio(p.spi)} className={tone(p.spi)} />
            {/* Le plan validé, référence de l'écart de la carte : les deux lectures se recoupent (rejeu du 18/11) */}
            {p.baseline_end && <Item label={tr('Plan validé')} value={frDate(p.baseline_end)} note={baselineGap(p) ?? undefined} />}
            {p.cpi !== null && (
              <Item
                label={tr('Coût (CPI)')}
                hint={tr('Valeur acquise divisée par le coût réel : sous 1, le projet dépense plus que prévu.')}
                note={tr('Acquis ÷ dépensé : sous 1, dérive de coût.')}
                value={ratio(p.cpi)}
                className={tone(p.cpi)}
              />
            )}
            {p.estimate_at_completion !== null && (
              <Item label={costLabel(p)} value={euros(p.estimate_at_completion)} note={p.cost_basis === 'committed' ? tr('sur l\'engagé, faute de factures') : undefined} />
            )}
          </dl>
          <div className="text-[length:var(--sl-text-small)] text-muted">
            <p className="m-0">{tr('Hypothèses du calcul')}</p>
            <ul className="m-0 mt-1.5 flex flex-col gap-1 pl-5">
              {p.hypotheses.map((h) => (
                <li key={h}>{h}</li>
              ))}
            </ul>
          </div>
        </Detail>
      </div>
    </Card>
  )
}

function Item({ label, value, note, className, hint }: { label: string; value: string; note?: string; className?: string; hint?: string }) {
  return (
    <div className="flex min-w-0 flex-col">
      <dt className="text-[length:var(--sl-text-small)] text-muted" title={hint}>{label}</dt>
      <dd className={`m-0 font-data text-[length:var(--sl-panel-title)] font-semibold ${className ?? 'text-ink'}`}>{value}</dd>
      {note && <dd className="m-0 text-[length:var(--sl-text-min)] text-muted">{note}</dd>}
    </div>
  )
}
