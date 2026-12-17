import { useQuery } from '@tanstack/react-query'

import { api } from '../../api'
import { day, eurosExact, pct } from '../../lib/format'
import { daysLabel, timeDenied, timeDeniedMessage } from '../../lib/timesheet'
import { linkButton } from '../../components/ui/Button'
import { Card, CardHeader } from '../../components/ui/Card'
import { tr } from '../../lib/i18n'
import { CodeMark } from '../../components/ui/CodeMark'

/**
 * Temps passés du projet (lot U) : par tâche, prévu contre passé, et le coût valorisé au taux
 * journalier de chaque équipe pour qui voit les montants (prestataires exclus : leur coût est
 * dans les commandes).
 */
export function ProjectTimePanel({ projectId }: { projectId: string }) {
  const q = useQuery({ queryKey: ['project-time', projectId], queryFn: () => api.time.project(projectId), retry: (n, e) => !timeDenied(e) && n < 2 })
  const t = q.data
  if (!t && timeDenied(q.error)) {
    return (
      <Card>
        <CardHeader title={tr('Temps passés')} />
        <p className="m-0 px-5 py-4 text-muted">{timeDeniedMessage()}</p>
      </Card>
    )
  }
  if (!t) return null
  const rows = t.rows.filter((r) => r.spent_days > 0 || r.planned_days)
  return (
    <Card>
      <CardHeader
        title={tr('Temps passés')}
        subtitle={[
          `${daysLabel(t.spent_days)} saisis`,
          t.required ? tr('saisie obligatoire') : tr('saisie facultative'),
          t.cost !== null ? tr('coût interne {eurosExact}', { eurosExact: eurosExact(t.cost) }) : null,
          t.unrated_days ? tr('{daysLabel} sans taux', { daysLabel: daysLabel(t.unrated_days) }) : null,
          // Projet à temps validés (0.5.0) : ces jours ne coûtent qu.une fois la semaine validée
          t.pending_days ? tr('{daysLabel} à valider, non comptés', { daysLabel: daysLabel(t.pending_days) }) : null,
          t.vendor_days ? tr('dont {daysLabel} de prestataires (non valorisés)', { daysLabel: daysLabel(t.vendor_days) }) : null,
          t.billable_days ? `${daysLabel(t.billable_days)} facturables` : null,
          // Interventions un jour non travaillé (1.1.8), au taux normal
          t.exceptional_days ? tr('dont exceptionnel : {daysLabel}', { daysLabel: daysLabel(t.exceptional_days) }) : null,
        ]
          .filter(Boolean)
          .join(' · ')}
        actions={
          t.spent_days > 0 && (
            <a className={linkButton('secondary', 'sm')} href={api.time.csvUrl(projectId, !!t.billable_days)} download title={tr('Temps passés en CSV, pour la facturation')}>
              {t.billable_days ? tr('Export facturable') : tr('Export CSV')}
            </a>
          )
        }
      />
      {/* Semaines validées par la personne elle-même (0.5.0) : permis, mais signalé */}
      {t.self_approved?.length ? (
        <p className="m-0 border-t border-line px-5 py-2 text-[length:var(--sl-text-small)] text-swell">
          {tr('Validées par la personne elle-même : {weeks}', { weeks: t.self_approved.map((s) => tr('{person}, semaine du {week}', { person: s.person, week: day(s.week, false) })).join(' ; ') })}
        </p>
      ) : null}
      {rows.length === 0 ? (
        <p className="m-0 px-5 py-4 text-muted">{tr('Aucun temps saisi pour l’instant.')}</p>
      ) : (
        <div role="region" tabIndex={0} aria-label={tr('Temps saisis, défilant')} className="overflow-x-auto">
          <table className="sl-table w-full min-w-[460px] border-collapse">
            <caption className="sr-only">{tr('Temps saisis')}</caption>
            <thead>
              <tr className="text-left text-[length:var(--sl-text-min)] text-muted">
                <th className="px-5 py-2 font-normal">{tr('Tâche')}</th>
                <th className="px-2 py-2 text-right font-normal">{tr('Prévu')}</th>
                <th className="px-2 py-2 text-right font-normal">{tr('Passé')}</th>
                <th className="px-2 py-2 text-right font-normal">{tr('Avancement')}</th>
                {t.cost !== null && <th className="px-5 py-2 text-right font-normal">{tr('Coût')}</th>}
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => {
                const over = r.planned_days !== null && r.spent_days > r.planned_days
                return (
                  <tr key={r.task_id} className="border-t border-line">
                    <td className="px-5 py-2">
                      <CodeMark code={r.task_code} />{r.task}
                      {r.exceptional_days ? <span className="block text-[length:var(--sl-text-min)] text-muted">{tr('dont exceptionnel : {daysLabel}', { daysLabel: daysLabel(r.exceptional_days) })}</span> : null}
                    </td>
                    <td className="px-2 py-2 text-right font-data text-muted">{r.planned_days !== null ? daysLabel(r.planned_days) : '—'}</td>
                    <td className={over ? 'px-2 py-2 text-right font-data font-semibold text-rough' : 'px-2 py-2 text-right font-data'}>{daysLabel(r.spent_days)}</td>
                    <td className="px-2 py-2 text-right font-data text-muted">{pct(r.progress)}</td>
                    {t.cost !== null && <td className="px-5 py-2 text-right font-data">{r.cost !== null ? eurosExact(r.cost) : '—'}</td>}
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      )}
      {t.by_team.length > 0 && (
        <p className="m-0 border-t border-line px-5 py-3 text-[length:var(--sl-text-small)] text-muted">{tr('Par équipe : {join}', { join: t.by_team.map((b) => `${b.team} ${daysLabel(b.days)}`).join(' · ') })}</p>
      )}
    </Card>
  )
}
