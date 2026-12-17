import { useQuery } from '@tanstack/react-query'

import { api } from '../../api'
import { Card } from '../../components/ui/Card'
import { CodeMark } from '../../components/ui/CodeMark'
import { sprintSummary } from '../../lib/currentSprint'
import { localToday } from '../../lib/format'
import { tr } from '../../lib/i18n'
import { agilePath } from '../../lib/router'

/** Sprint en cours sur la synthèse d'un projet Scrum (D14, 0.1.20) : objectif, jours restants, avancée. */
export function CurrentSprint({ projectId }: { projectId: string }) {
  const query = useQuery({ queryKey: ['agile', projectId], queryFn: () => api.agile.get(projectId), retry: false })
  const s = query.data ? sprintSummary(query.data, localToday()) : null
  if (!s) return null
  const { sprint } = s
  const pct = sprint.points ? Math.round((100 * sprint.points_done) / sprint.points) : 0
  return (
    <Card role="region" aria-label={tr('Sprint en cours')} className="flex flex-col gap-2 p-4">
      <span className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
        <strong className="font-semibold"><CodeMark code={sprint.code} />{tr('{name}, en cours', { name: sprint.name })}</strong>
        <span className="text-muted">{s.daysLeft > 1 ? tr('{n} jours restants', { n: s.daysLeft }) : s.daysLeft === 1 ? tr('Dernier jour') : tr('Fin dépassée : à clore')}</span>
        <a href={agilePath(projectId)} className="ml-auto text-accent hover:underline">{tr('Ouvrir le sprint')}</a>
      </span>
      {sprint.goal && <span>{tr('Objectif : {goal}', { goal: sprint.goal })}</span>}
      <span className="flex flex-wrap items-center gap-x-4 gap-y-1 text-[length:var(--sl-text-small)]">
        <span>{tr('{done} stories finies sur {all}', { done: s.storiesDone, all: s.stories })}</span>
        <span>{tr('{points_done} / {points} points finis', { points_done: sprint.points_done, points: sprint.points })}</span>
        <span className="h-2 w-32 overflow-hidden rounded-full bg-sunken" aria-hidden="true">
          <span className="block h-full bg-calm" style={{ width: `${pct}%` }} />
        </span>
        {s.blocked > 0 && <span className="font-semibold text-rough">{s.blocked > 1 ? tr('{n} bloquées', { n: s.blocked }) : tr('1 bloquée')}</span>}
      </span>
    </Card>
  )
}
