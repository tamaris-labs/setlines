/**
 * Feuille « Plus » du téléphone : un lien qu'on y touche la referme, même s'il mène à l'écran
 * déjà ouvert ou au même écran avec d'autres réglages (vue d'un favori, filtre, article d'aide) ;
 * fermer au seul changement d'écran la laissait ouverte (retour du 12 novembre).
 */
export function leavesMenu(target: unknown): boolean {
  const el = target as { closest?: (selector: string) => unknown } | null
  return typeof el?.closest === 'function' && Boolean(el.closest('a[href]'))
}
