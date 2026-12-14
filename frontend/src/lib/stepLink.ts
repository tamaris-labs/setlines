import { scrollBehavior } from './motion'
import { hashParam, screenOf } from './router'

/**
 * « Y aller » d'une étape des premiers pas (retour du 05/12) : un lien vers l'écran déjà affiché
 * ne change pas l'adresse, et rien ne se passait. Même écran : défiler jusqu'à la carte visée
 * (`?carte=…`, élément `carte-…`) ; sans carte à montrer, le dire (`here`). Autre écran : le lien
 * navigue (`navigate`), et l'écran d'arrivée défile lui-même jusqu'à sa carte.
 */
export function followStep(link: string, hash = window.location.hash): 'navigate' | 'scrolled' | 'here' {
  if (screenOf(link) !== screenOf(hash)) return 'navigate'
  return scrollToCard(hashParam('carte', link)) ? 'scrolled' : 'here'
}

/** Défile jusqu'à la carte `carte-<id>` si elle est affichée ; vrai si elle l'est. */
export function scrollToCard(id: string | null): boolean {
  const el = id ? document.getElementById(`carte-${id}`) : null
  if (!el) return false
  el.scrollIntoView({ behavior: scrollBehavior(), block: 'start' })
  el.focus({ preventScroll: true })
  return true
}
