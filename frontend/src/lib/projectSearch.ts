import type { Project } from '../api'

/**
 * Recherche d'un projet par son nom, pour la palette de commandes (Ctrl+K, audit rc.24, UX-14).
 *
 * La liste vient de `/api/projects`, déjà limitée par les droits de la personne : un projet
 * invisible n'y figure pas, et une ligne masquée (projet confidentiel vu d'au-dessus) est écartée
 * ici. Module pur : aucun accès propre aux données.
 */

/** Minuscules, sans accents ni ponctuation : « Wi-Fi », « wifi » et « WIFI » se retrouvent. */
export function fold(text: string): string {
  return text
    .normalize('NFD')
    .replace(/\p{Diacritic}/gu, '')
    .toLowerCase()
    .replace(/[^\p{L}\p{N}]+/gu, '')
}

function flat(projects: Project[]): Project[] {
  return projects.flatMap((p) => [p, ...flat(p.children)])
}

/** Projets (programmes et sous-projets compris) dont le nom contient la saisie, au plus `limit`. */
export function matchProjects(projects: Project[], query: string, limit = 8): Project[] {
  const q = fold(query)
  if (q.length < 2) return []
  return flat(projects)
    .filter((p) => !p.masked && fold(p.name).includes(q))
    .sort((a, b) => Number(fold(b.name).startsWith(q)) - Number(fold(a.name).startsWith(q)))
    .slice(0, limit)
}
