import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'

import type { Dashboard } from '../../api'
import { ApiError } from '../../api/client'
import { CompliancePill } from '../../components/CompliancePill'
import { Button } from '../../components/ui/Button'
import { ErrorNotice } from '../../components/ui/ErrorNotice'
import { CodeMark } from '../../components/ui/CodeMark'
import { DataTable, type Column } from '../../components/ui/DataTable'
import { WeatherIcon, weatherLabel } from '../../components/WeatherIcon'
import { portfolioComplianceQuery } from '../../lib/complianceAccess'
import { roleLabel } from '../../lib/access'
import { useHidden } from '../../lib/modules'
import { useMe } from '../../lib/session'
import { cn } from '../../lib/cn'
import { day, pct } from '../../lib/format'
import { tr } from '../../lib/i18n'
import { projectPath } from '../../lib/router'

/**
 * « Mes projets » à l'ordinateur (revue du design, 0.1.18) : huit lignes puis « Voir les autres »
 * (règle 6) ; la colonne Rôle ne paraît que si elle distingue quelque chose ; le nom en encre.
 * Colonne Conformité (0.5.3, L12) : seulement quand un de ces projets a un manque.
 */
export function MyProjectsTable({ projects }: { projects: Dashboard['my_projects'] }) {
  const [all, setAll] = useState(false)
  const LIMIT = 8
  const rows = all ? projects : projects.slice(0, LIMIT)
  const roles = new Set(projects.map((p) => p.role)).size > 1
  const me = useMe().data
  const off = useHidden(me).has('compliance') || !me?.is_member
  const compliance = useQuery({ ...portfolioComplianceQuery, enabled: !off, retry: false })
  const gaps = new Map((compliance.data?.projects ?? []).map((r) => [r.id, r]))
  const withGaps = !off && projects.some((p) => gaps.has(p.id))
  type Row = Dashboard['my_projects'][number]
  // Un refus ou un « introuvable » (module fermé) n'est pas une panne : seul un vrai échec se dit
  const complianceFailed = !off && compliance.isError && !(compliance.error instanceof ApiError && [403, 404].includes(compliance.error.status))
  const columns: Column<Row>[] = [
    {
      key: 'name',
      header: tr('Projet'),
      primary: true,
      cell: (p) => (
        <a href={projectPath(p.id)} className="font-medium text-ink no-underline hover:text-accent hover:underline">
          <CodeMark code={p.code} fixed className="mr-1.5 font-normal" />
          {p.name}
        </a>
      ),
    },
    ...(roles ? [{ key: 'role', header: tr('Rôle'), secondary: true, cell: (p: Row) => <span className="text-muted">{p.role ? roleLabel[p.role] : '—'}</span> }] : []),
    {
      key: 'weather',
      header: tr('Météo'),
      cell: (p) => (
        <span className="flex items-center gap-1.5">
          <WeatherIcon weather={p.weather} size={16} /> {weatherLabel[p.weather]}
        </span>
      ),
    },
    { key: 'progress', header: tr('Avancement'), align: 'end', cell: (p) => <span className="font-data">{pct(p.progress)}</span> },
    {
      key: 'milestone',
      header: tr('Prochain jalon'),
      secondary: true,
      cell: (p) =>
        p.next_milestone ? (
          <span>
            <CodeMark code={p.next_milestone.code} />{p.next_milestone.name} <span className="text-muted">· {day(p.next_milestone.date, false)}</span>
          </span>
        ) : (
          <span className="text-muted">—</span>
        ),
    },
    {
      key: 'late',
      header: tr('Tâches en retard'),
      align: 'end',
      cell: (p) => (
        <span className={cn('font-data', p.late_tasks > 0 ? 'font-semibold text-rough' : 'text-muted')}>
          {p.late_tasks ? tr('{late_tasks} tâche{v}', { late_tasks: p.late_tasks, v: p.late_tasks > 1 ? 's' : '' }) : '—'}
        </span>
      ),
    },
    ...(withGaps
      ? [{ key: 'compliance', header: tr('Conformité'), secondary: true, cell: (p: Row) => (gaps.get(p.id) ? <CompliancePill health={gaps.get(p.id)!.health} /> : <span className="text-muted">—</span>) }]
      : []),
  ]
  return (
    <>
    {complianceFailed && (
      <ErrorNotice error={new Error(tr('La conformité des projets ne s’est pas chargée.'))} onRetry={() => void compliance.refetch()} />
    )}
    <DataTable
      caption={tr('Mes projets')}
      captionHidden
      columns={columns}
      rows={rows}
      rowKey={(p) => p.id}
      empty={tr('Aucun projet.')}
      footer={
        projects.length > LIMIT && (
          <Button variant="link" onClick={() => setAll((v) => !v)}>
            {all ? tr('Réduire la liste') : tr('Voir les {n} autres projets', { n: projects.length - LIMIT })}
          </Button>
        )
      }
    />
    </>
  )
}
