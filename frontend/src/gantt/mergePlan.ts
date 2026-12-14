import type { Plan } from '../api'

type Named = { id: string; name: string }

function union<T extends Named>(kept: T[] | undefined, added: T[] | undefined): T[] {
  const out = [...(kept ?? [])]
  for (const item of added ?? []) {
    const at = out.findIndex((x) => x.id === item.id)
    if (at < 0) out.push(item)
    else out[at] = item
  }
  return out
}

/**
 * Réponse partielle d'un enregistrement du Gantt (0.1.16) : le serveur ne renvoie que les éléments
 * changés (saisis ou recalculés). On les reporte sur le planning déjà reçu, dans l'ordre du
 * serveur (rang, puis début) ; liens, sprints et équipes dirigées restent ceux déjà reçus.
 */
export function mergePlan(previous: Plan | null, received: Plan): Plan {
  if (!received.partial || !previous) return received
  const changed = new Map(received.tasks.map((t) => [t.id, t]))
  const tasks = previous.tasks.map((t) => changed.get(t.id) ?? t)
  const known = new Set(previous.tasks.map((t) => t.id))
  for (const t of received.tasks) if (!known.has(t.id)) tasks.push(t)
  tasks.sort((a, b) => a.sort_order - b.sort_order || (a.start_date < b.start_date ? -1 : a.start_date > b.start_date ? 1 : 0))
  return {
    ...received,
    partial: false,
    tasks,
    dependencies: previous.dependencies,
    sprints: previous.sprints,
    assignable: previous.assignable,
    teams: union(previous.teams, received.teams),
    companies: union(previous.companies, received.companies),
    people: union(previous.people, received.people),
  }
}
