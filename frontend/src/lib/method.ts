/**
 * Nom d'une méthode de projet, traduit au rendu (0.9.2, mineur du panel) : une table calculée à
 * l'import du module gardait la langue du chargement. Scrum et Kanban ne se traduisent pas.
 */
import { tr } from './i18n'

export const METHODS = ['waterfall', 'scrum', 'kanban'] as const

export function methodName(method: string): string | undefined {
  if (method === 'waterfall') return tr('Par phases')
  if (method === 'scrum') return 'Scrum'
  if (method === 'kanban') return 'Kanban'
  return undefined
}
