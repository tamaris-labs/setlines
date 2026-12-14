import { tr } from './i18n'

/**
 * Phrase de bas de la carte « Conformité du portefeuille » au niveau le plus haut du Panorama
 * (0.8.6, vérification des profils). Les deux nombres comptent la même chose : les projets suivis
 * en manque que la personne lit, sur les projets suivis. La carte ne liste que ceux de la carte
 * (en cours) : un projet en préparation ou terminé en manque est dit à part, sans être nommé ici.
 */
export function portfolioGapSentence(gaps: number, listed: number, followed: number): string {
  const head = tr('{n} en manque sur {total} projets suivis, parmi ceux que vous lisez.', { n: gaps, total: followed })
  const aside = gaps - listed
  if (aside <= 0) return head
  return `${head} ${aside === 1 ? tr('1 hors de la carte (en préparation ou terminé) n’est pas listé.') : tr('{k} hors de la carte (en préparation ou terminés) ne sont pas listés.', { k: aside })}`
}
