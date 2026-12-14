export interface Person {
  id: string
  name: string
}

/**
 * Personnes proposées comme responsable d'une tâche dans le tableur (audit 0.1.10, A2) : les mêmes
 * que la fiche de la tâche. L'équipe du projet (pour qui modifie le planning), les membres de
 * l'équipe à qui la tâche est confiée quand on la dirige (`assignable` du planning), et la
 * personne déjà affectée, gardée même si elle n'y figure plus.
 */
export function assigneeOptions(
  crew: { user: Person | null }[],
  assignable: Record<string, Person[]> | undefined,
  teamId: string | null | undefined,
  current: Person | null,
): Person[] {
  const fromCrew = crew.flatMap((m) => (m.user ? [{ id: m.user.id, name: m.user.name }] : []))
  // Avec l'équipe du projet (qui modifie le planning), tous les membres de ses équipes (P3)
  const fromTeam = crew.length ? Object.values(assignable ?? {}).flat() : teamId ? (assignable?.[teamId] ?? []) : []
  const options = [...new Map([...fromCrew, ...fromTeam].map((p) => [p.id, p])).values()]
  if (current && !options.some((p) => p.id === current.id)) options.push(current)
  return options
}
