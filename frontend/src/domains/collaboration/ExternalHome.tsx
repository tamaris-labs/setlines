import { useQuery } from '@tanstack/react-query'

import { api, type Project } from '../../api'
import { Card } from '../../components/ui/Card'
import { CodedName } from '../../components/ui/CodeMark'
import { EmptyState } from '../../components/ui/EmptyState'
import { WeatherBadge } from '../../components/WeatherIcon'
import { accountLabel, roleLabel } from '../../lib/access'
import { day } from '../../lib/format'
import { planPath, projectPath } from '../../lib/router'
import { useMe } from '../../lib/session'
import { QueryState } from '../../components/ui/QueryState'
import { ScreenHeader } from '../../components/ui/ScreenHeader'
import { tr } from '../../lib/i18n'

/** Accueil d'un invité ou d'un prestataire : ses projets seulement, pas de portefeuille. */
export function ExternalHome() {
  const me = useMe().data
  const projects = useQuery({ queryKey: ['projects'], queryFn: api.projects })
  const flat = (list: Project[]): Project[] => list.flatMap((p) => [p, ...flat(p.children)])
  const mine = flat(projects.data ?? []).filter((p) => p.access.role && !p.masked)

  return (
    <div className="flex flex-col gap-6">
      <ScreenHeader
        title={tr('Vos projets')}
        note={
          <>
            {me?.tenant} · {me ? accountLabel[me.account_type] : ''}
            {me?.company ? ` · ${me.company.name}` : ''}
          </>
        }
      >
        {me?.expires_on && <p className="m-0 text-muted">{tr('Votre accès court jusqu\'au {day}.', { day: day(me.expires_on) })}</p>}
      </ScreenHeader>
      <QueryState
        query={projects}
        shape="list"
        fallback={tr('Vos projets ne se sont pas chargés.')}
        isEmpty={() => mine.length === 0}
        empty={<EmptyState>{tr('Aucun projet ne vous est ouvert pour l\'instant : votre contact peut vous y inviter.')}</EmptyState>}
      >
        {() => (
      <div className="grid gap-3 sm:grid-cols-2">
        {mine.map((p) => (
          <Card key={p.id} className="flex flex-col gap-2 p-4">
            <div className="flex items-start justify-between gap-2">
              <a href={projectPath(p.id)} className="min-w-0 text-[length:var(--sl-panel-title)] font-semibold text-ink no-underline hover:text-accent">
                <CodedName code={p.code} name={p.name} lines={2} />
              </a>
              {p.weather && <WeatherBadge weather={p.weather} />}
            </div>
            <span className="text-muted">{tr('{roleLabel} · du {day} au {day2} · {progress} %', { roleLabel: roleLabel[p.access.role!], day: day(p.start_date), day2: day(p.end_date), progress: p.progress })}</span>
            <div className="flex gap-3">
              <a href={projectPath(p.id)} className="sl-link">{tr('Fiche')}</a>
              <a href={planPath(p.id)} className="sl-link">{tr('Planning')}</a>
            </div>
          </Card>
        ))}
      </div>
        )}
      </QueryState>
    </div>
  )
}
