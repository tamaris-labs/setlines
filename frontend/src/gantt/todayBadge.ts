/**
 * Pastille « Aujourd'hui » de l'en-tête du Gantt (vérification à l'écran de la 0.2.2, C11) : dans
 * la ligne des mois, elle cachait le mois qui commence juste après le trait (« nov. 2026
 * [Aujourd'hui] 2026 » en vue Mois). Sans ligne de dates en dessous (vue Mois), elle descend dans
 * la moitié basse, vide ; sinon, le mois qu'elle couvrirait se décale après elle.
 */

/** Largeur réservée à la pastille, marge comprise (en pixels) */
export const TODAY_BADGE_W = 92

export function todayBadgeLow(minorTicks: number): boolean {
  return minorTicks === 0
}

/** Décalage à gauche du libellé d'un mois qui commence sous la pastille ; 0 s'il est libre. */
export function monthLabelShift(tickX: number, todayX: number | null, low: boolean): number {
  if (todayX === null || low) return 0
  return tickX >= todayX - 4 && tickX < todayX + TODAY_BADGE_W ? todayX + TODAY_BADGE_W - tickX : 0
}
