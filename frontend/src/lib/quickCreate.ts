import { useQuery } from '@tanstack/react-query'

import { api, type Project } from '../api'

function editable(p: Project): boolean {
  return (p.children.length === 0 && p.access.can_edit) || p.children.some(editable)
}

/**
 * La personne peut-elle créer une tâche dans au moins un projet ? Seule condition pour proposer la
 * saisie rapide au téléphone (le « + » du Tableau de bord, l'entrée de « … » ailleurs).
 */
export function useCanQuickCreate(enabled = true, here: string | null = null): boolean {
  const projects = useQuery({ queryKey: ['projects'], queryFn: api.projects, enabled })
  return enabled && canCreateHere(projects.data ?? [], here)
}

function find(projects: Project[], id: string): Project | undefined {
  for (const p of projects) {
    const found = p.id === id ? p : find(p.children, id)
    if (found) return found
  }
  return undefined
}

/**
 * Sur la fiche d'un projet (`here`), la saisie rapide ne se propose que si la personne peut y
 * créer une tâche (1.0.4, profils 1.0.3) : sur une fiche en lecture, le « + Nouvelle tâche » de
 * l'en-tête ne viserait pas ce projet. Ailleurs : un projet modifiable suffit.
 */
export function canCreateHere(projects: Project[], here: string | null): boolean {
  if (here === null) return projects.some(editable)
  const project = find(projects, here)
  return project !== undefined && editable(project)
}

/** Écrans sans « + » de repli (0.4.1) : réglages, administration, aide, création et messages ; les équipes (une tâche n'y est pas l'action attendue, la saisie rapide reste dans « … » et à la touche C). */
const NO_FALLBACK = new Set(['setup', 'crew', 'platform', 'feedback', 'help', 'sessions', 'authorize', 'design', 'new', 'import', 'notifications', 'exchanges', 'teams', 'team'])

/**
 * Le « + » de saisie rapide tient-il lieu d'action principale sur cet écran ? Oui sur les écrans
 * de consultation, de pilotage et de travail (Panorama, Projets, Planning, Agenda, Tableau
 * de bord, vues d'un projet…) quand l'écran n'a pas d'action principale à lui.
 */
export const fallbackPage = (page: string) => !NO_FALLBACK.has(page)
