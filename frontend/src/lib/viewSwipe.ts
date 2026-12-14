/**
 * Balayage entre les vues d'un projet au téléphone (rc.17, `docs/etudes/mobile.md` § 3.3) : vers la
 * gauche la vue suivante, vers la droite la précédente, dans l'ordre des onglets. Le geste et ses
 * seuils sont ceux de `lib/swipe.ts` ; ce module dit seulement où il mène et où il ne démarre pas.
 */

/** La vue où mène chaque sens ; rien au bout de la liste ou si la vue courante n'y est pas. */
export function adjacentViews<T extends { id: string }>(tabs: T[], active: string): { left?: T; right?: T } {
  const i = tabs.findIndex((t) => t.id === active)
  if (i < 0) return {}
  return { left: tabs[i + 1], right: tabs[i - 1] }
}

/** Ce qui garde son propre geste : champs, curseurs, lignes balayables, feuilles et dialogues. */
const OWN_GESTURE = 'input, textarea, select, [contenteditable="true"], [role="slider"], [role="dialog"], [data-swipe-row], [draggable="true"]'

/** Le geste part d'un élément qui défile en largeur, ou qui a son propre geste : on le lui laisse. */
export function blocksViewSwipe(target: Element | null): boolean {
  if (!target || target.closest(OWN_GESTURE)) return true
  for (let el: Element | null = target; el; el = el.parentElement) {
    if (el.scrollWidth > el.clientWidth + 1) {
      const overflow = getComputedStyle(el).overflowX
      if (overflow === 'auto' || overflow === 'scroll') return true
    }
  }
  return false
}
