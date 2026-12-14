import type { AgileData, SprintItem } from '../api'

export interface SprintSummary {
  sprint: SprintItem
  /** Jours restants, aujourd'hui compris ; 0 une fois la fin passée */
  daysLeft: number
  storiesDone: number
  stories: number
  blocked: number
}

/** Bloc « Sprint en cours » de la synthèse (D14, 0.1.20) : de quoi rendre compte en deux minutes. */
export function sprintSummary(data: AgileData, today: string): SprintSummary | null {
  const sprint = data.sprints.find((s) => s.id === data.current_sprint_id && s.status === 'active')
  if (!sprint) return null
  const mine = data.stories.filter((s) => s.sprint_id === sprint.id)
  const daysLeft = Math.max(0, Math.round((Date.parse(sprint.end_date) - Date.parse(today)) / 86_400_000) + 1)
  return {
    sprint,
    daysLeft,
    storiesDone: mine.filter((s) => s.status === 'done').length,
    stories: mine.length,
    blocked: mine.filter((s) => s.status !== 'done' && s.blocked_reason).length,
  }
}
