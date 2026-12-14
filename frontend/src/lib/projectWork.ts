/**
 * Mon travail sur un projet (rc.17) : en haut de la synthèse au téléphone, le retard d'abord, puis
 * l'échéance la plus proche, sans échéance en dernier. Module pur.
 */
import type { WorkItem } from '../api'

const PROJECT_WORK_SHOWN = 3

export function projectWork(items: WorkItem[], projectId: string): { shown: WorkItem[]; total: number } {
  const mine = items
    .filter((i) => i.project_id === projectId)
    .sort((a, b) => Number(b.late) - Number(a.late) || (a.due ?? '9999').localeCompare(b.due ?? '9999'))
  return { shown: mine.slice(0, PROJECT_WORK_SHOWN), total: mine.length }
}
