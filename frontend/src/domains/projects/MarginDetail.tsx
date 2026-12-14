import type { ProjectDetail, ProjectPatch } from '../../api'
import { EditableNumber } from '../../components/ui/Editable'
import { Segmented } from '../../components/ui/Tabs'
import { cn } from '../../lib/cn'
import { eurosExact } from '../../lib/format'
import { locale, percentText, tr } from '../../lib/i18n'
import { daysLabel } from '../../lib/timesheet'

type Props = { p: ProjectDetail; edit: boolean; save: (body: ProjectPatch, label: string) => void }

/**
 * Marge d'un projet client (0.5.0, lot 6), d'après la maquette validée le 27/11 : le mode
 * (saisie ou calculée) se choisit par le responsable du projet seul ; calculée, la marge se lit
 * avec son détail, ce qui n'est pas compté, et les jours vendus contre consommés. Réservé à qui
 * voit les montants (le panneau ne l'affiche pas aux autres).
 */
export function MarginMode({ p, save }: Omit<Props, 'edit'>) {
  if (!p.access.chooses_margin) return null
  const mode = p.margin_mode ?? 'entered'
  return (
    <div className="flex flex-wrap items-center gap-3">
      <span aria-hidden="true" className="text-[length:var(--sl-text-small)] text-muted">{tr('Marge réalisée :')}</span>
      <Segmented
        label={tr('Marge réalisée :')}
        value={mode}
        options={[
          ['entered', tr('Saisie')],
          ['computed', tr('Calculée')],
        ]}
        onChange={(v) => mode !== v && save({ margin_mode: v }, v === 'computed' ? tr('Marge calculée') : tr('Marge saisie'))}
      />
    </div>
  )
}

export function MarginDetail({ p, edit, save }: Props) {
  const computed = p.margin_mode === 'computed'
  const sold = p.sold_days ?? null
  const consumed = p.consumed_days ?? null
  const ratio = sold && consumed !== null ? Math.round((consumed / sold) * 100) : null
  return (
    <>
      {computed && p.revenue_actual != null && (
        <dl aria-label={tr('Détail de la marge calculée')} className="m-0 grid grid-cols-[1fr_auto] gap-x-4 gap-y-1 text-[length:var(--sl-text-small)]">
          <dt className="text-muted">{tr('CA réalisé')}</dt>
          <dd className="m-0 text-right font-data">{eurosExact(p.revenue_actual)}</dd>
          <dt className="text-muted">{tr('− achats facturés')}</dt>
          <dd className="m-0 text-right font-data">{eurosExact(p.budget_spent ?? 0)}</dd>
          <dt className="text-muted">{tr('− coût du temps passé (jours × tarif journalier de l’équipe)')}</dt>
          <dd className="m-0 text-right font-data">{eurosExact(p.margin_time_cost ?? 0)}</dd>
        </dl>
      )}
      {computed && !!p.unrated_days && (
        <p className="m-0 text-[length:var(--sl-text-small)] text-swell">
          <span aria-hidden="true">▲ </span>
          {tr('{days} sans tarif journalier ne sont pas comptés :', { days: daysLabel(p.unrated_days) })}{' '}
          <a href="#/parametrage?onglet=fonctions" className="sl-link">{tr('renseigner les tarifs')}</a>
        </p>
      )}
      {computed && !!p.pending_days && (
        <p className="m-0 text-[length:var(--sl-text-small)] text-swell">
          <span aria-hidden="true">▲ </span>
          {tr('{days} à valider ne sont pas encore comptés.', { days: daysLabel(p.pending_days) })}
        </p>
      )}
      {(sold !== null || (computed && edit)) && (
        <div className="flex flex-col gap-1 border-t border-line pt-3">
          <span className="flex flex-wrap items-center gap-x-1 text-[length:var(--sl-text-small)]">
            {tr('Jours vendus')}
            {edit ? (
              <EditableNumber label={tr('Jours vendus')} value={sold ?? 0} display={sold !== null ? String(sold) : '—'} min={0} onSave={(v) => save({ sold_days: v }, tr('Jours vendus modifiés'))} className="font-data font-semibold" />
            ) : (
              <b className="font-data">{sold !== null ? sold.toLocaleString(locale(), { maximumFractionDigits: 1 }) : '—'}</b>
            )}
            {consumed !== null && (
              <>
                {' · '}
                {tr('consommés')} <b className="font-data">{consumed.toLocaleString(locale(), { maximumFractionDigits: 1 })}</b>
                {ratio !== null && ` (${percentText(ratio)})`}
              </>
            )}
          </span>
          {ratio !== null && (
            <span aria-hidden="true" className="h-1 w-full overflow-hidden rounded-full bg-sunken">
              <span className={cn('block h-full', ratio > 100 ? 'bg-rough' : 'bg-ink/35')} style={{ width: `${Math.min(100, ratio)}%` }} />
            </span>
          )}
        </div>
      )}
    </>
  )
}
