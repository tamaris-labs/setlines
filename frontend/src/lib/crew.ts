/**
 * Personnes à qui confier une tâche depuis les Lots : les membres du projet, une fois chacun (une
 * personne a plusieurs rôles sur le projet), et les équipes que l'on dirige, comme la fiche de
 * tâche (audit responsable d'équipe 0.1.18, A2 : « Aurélie Martin, Aurélie Martin… »). Un simple
 * lecteur n'est pas proposé : il ne ferait pas avancer la tâche (rejeu du 18/11).
 */
export interface Person {
  id: string
  name: string
}

export function crewPeople(members: { user?: Person | null; role?: string }[], assignable: Record<string, Person[]> = {}): Person[] {
  const all = [...members.flatMap((m) => (m.user && m.role !== 'reader' ? [m.user] : [])), ...Object.values(assignable).flat()]
  return [...new Map(all.map((p) => [p.id, p])).values()]
}
