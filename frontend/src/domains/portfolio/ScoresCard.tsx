import { useQuery } from '@tanstack/react-query'

import { api, type Project } from '../../api'
import { Card } from '../../components/ui/Card'
import { CodeMark } from '../../components/ui/CodeMark'
import { tr } from '../../lib/i18n'
import { useHidden } from '../../lib/modules'
import { inProgress } from '../../lib/portfolioCount'
import { PANORAMA_MIN, ranked } from '../../lib/projectScore'
import { projectPath } from '../../lib/router'
import { useMe } from '../../lib/session'

const flat = (items: Project[]): Project[] => items.flatMap((p) => [p, ...flat(p.children)])

/** Panorama : les notes des projets en cours du niveau affiché (0.5.2, P27), du mieux noté au
 * moins bien noté, à partir de trois projets notés ; en dessous, une ligne le dit. */
export function ScoresCard({ ids }: { ids: string[] }) {
  const me = useMe().data
  const hidden = useHidden(me)
  const shown = Boolean(me?.is_member) && !hidden.has('scoring')
  const projects = useQuery({ queryKey: ['projects'], queryFn: api.projects, enabled: shown })
  if (!shown || !projects.data) return null
  const here = new Set(ids)
  const current = flat(projects.data).filter((p) => here.has(p.id) && !p.masked && inProgress(p))
  const rated = ranked(current)
  if (!rated.length) return null
  return (
    <Card className="p-4">
      <h2 className="m-0 flex items-baseline gap-2 text-[length:var(--sl-panel-title)] font-display-style">{tr('Notes des projets en cours')}{' '}<span className="font-data text-[length:var(--sl-text-min)] font-normal text-muted">{rated.length}</span>
      </h2>
      {rated.length < PANORAMA_MIN ? (
        <p className="m-0 mt-2 text-[length:var(--sl-text-small)] text-muted">{rated.length > 1 ? tr('{n} projets notés : la comparaison s’affiche à partir de trois.', { n: rated.length }) : tr('Un projet noté : la comparaison s’affiche à partir de trois.')}</p>
      ) : (
        <>
          <ul className="m-0 mt-2 list-none p-0">
            {rated.slice(0, 5).map((r) => (
              <li key={r.id} className="flex items-center gap-3 border-t border-line py-2 first:border-t-0">
                <span className="flex min-w-0 grow flex-col gap-1">
                  <a href={projectPath(r.id)} className="min-w-0 text-ink no-underline hover:underline"><CodeMark code={r.code} />{r.name}</a>
                  {r.previous !== null && r.previous !== r.score && (
                    <span className="text-[length:var(--sl-text-small)] text-muted">{r.score < r.previous ? tr('en baisse de {n}', { n: r.previous - r.score }) : tr('en hausse de {n}', { n: r.score - r.previous })}</span>
                  )}
                  <span className="h-1.5 w-full overflow-hidden rounded-full bg-sunken" aria-hidden="true">
                    <span className="block h-full rounded-full bg-line-strong" style={{ width: `${r.score}%` }} />
                  </span>
                </span>
                <span className="font-data font-semibold">
                  {r.score}
                  <span className="sr-only">{tr(' sur 100')}</span>
                </span>
              </li>
            ))}
          </ul>
          <p className="m-0 mt-1 text-[length:var(--sl-text-small)] text-muted">{tr('{n} projets notés sur {total} en cours.', { n: rated.length, total: current.length })}</p>
        </>
      )}
    </Card>
  )
}
