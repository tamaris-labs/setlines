import { tr } from './i18n'
/**
 * Listes repliées au téléphone (retour du 1er novembre) : un écran d'accueil chargé de risques,
 * d'échéances et de projets devenait trop long. Chaque liste montre ses premiers éléments et le
 * nombre des autres ; un appui la déplie. Sur ordinateur, rien ne change.
 */
export const FOLD_LIMIT = 3
/**
 * Sur ordinateur, les listes de l’accueil se replient aussi au-delà de six (#149) : l'accueil de
 * la direction faisait 4,5 écrans à 1440×900 sur la démonstration.
 */
export const DESKTOP_FOLD_LIMIT = 6

export interface Folded<T> {
  shown: T[]
  /** Éléments masqués tant que la liste est repliée. */
  rest: number
}

export function foldList<T>(items: readonly T[], open: boolean, limit = FOLD_LIMIT): Folded<T> {
  // Replier pour n'en cacher qu'un n'a pas de sens : le bouton prendrait autant de place que lui
  if (open || items.length <= limit + 1) return { shown: [...items], rest: 0 }
  return { shown: items.slice(0, limit), rest: items.length - limit }
}

export function moreLabel(rest: number): string {
  return rest === 1 ? tr('Voir l’autre') : tr('Voir les {rest} autres', { rest })
}
