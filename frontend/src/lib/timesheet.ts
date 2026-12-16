import { tr, locale } from './i18n'
/** Temps passés (lot U) : demi-journées, jours ouvrés, libellés. Module pur. */

const iso = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`

/** Les `n` derniers jours ouvrés, aujourd'hui compris s'il est ouvré, du plus récent au plus ancien. */
export function lastWorkdays(n: number, today = new Date()): string[] {
  const out: string[] = []
  const d = new Date(today.getFullYear(), today.getMonth(), today.getDate())
  while (out.length < n) {
    if (d.getDay() !== 0 && d.getDay() !== 6) out.push(iso(d))
    d.setDate(d.getDate() - 1)
  }
  return out
}

/** Rien à saisir cette semaine : pas de bloc. Une semaine passée vide reste affichée, pour revenir. */
export const weekIsEmpty = (rows: number, start: string, today: string) => rows === 0 && start === mondayOf(today)

/** 1 → « ½ journée », 2 → « 1 journée » */
export const halfLabel = (half: number) => (half === 1 ? tr('½ journée') : half === 2 ? tr('1 journée') : '—')

/** 2.5 → « 2,5 j » ; 0.5 → « ½ j » */
export function daysLabel(days: number): string {
  if (days === 0.5) return tr('½ j')
  return tr('{n} j', { n: days.toLocaleString(locale(), { maximumFractionDigits: 1 }) })
}

/** Type d'un temps exceptionnel (1.1.8), pour l'écran */
export const kindLabel = (kind: string): string =>
  kind === 'on_call' ? tr('Astreinte') : kind === 'overtime' ? tr('Heures supplémentaires') : kind === 'intervention' ? tr('Intervention') : tr('Normal')

/** Marque courte d'un type dans une case de « Ma semaine » (1.1.8) : le type sans la couleur */
export const kindShort = (kind: string): string => (kind === 'on_call' ? tr('A') : kind === 'overtime' ? tr('HS') : tr('I'))

/**
 * Jour voisin au téléphone (1.1.8) : un jour ouvré, sauf depuis le week-end, qu'on parcourt jour
 * par jour (samedi, dimanche, puis lundi ; du samedi en arrière, le vendredi). Le week-end
 * s'ouvre par son bouton.
 */
export function stepDay(isoDay: string, step: -1 | 1): string {
  const [y, m, d] = isoDay.split('-').map(Number)
  const date = new Date(y, m - 1, d)
  const weekend = date.getDay() === 0 || date.getDay() === 6
  if (!weekend) return nextWorkday(isoDay, step)
  date.setDate(date.getDate() + step)
  return iso(date)
}

/**
 * Type envoyé pour une case (1.1.8) : rien un jour travaillé ; un jour non travaillé, celui du
 * temps déjà saisi (le serveur le garde ; rien pour un temps « normal » d'avant), sinon celui choisi.
 */
export function kindToSend(offDays: readonly string[] | undefined, day: string, held: string | undefined, hasTime: boolean, chosen: string): string | undefined {
  if (!offDays?.includes(day)) return undefined
  // Un temps d'avant la 1.1.8 reste « normal » : on ne renvoie pas ce type, le serveur le garde
  if (hasTime) return held === 'normal' ? undefined : held
  return chosen
}

/** Cellule de la semaine : 0 → 1 → 2 → 0 */
/**
 * Demi-journée suivante au clic : vide → ½ → 1 j → vide. `room` : ce que la journée peut encore
 * recevoir sur cette tâche (2 moins le temps saisi ailleurs) ; une valeur qui ne tient pas est
 * sautée pour revenir à vide, sinon une journée complète ne pouvait plus être effacée (retour
 * du 30 octobre).
 */
export function nextHalf(half: number, room = 2): number {
  const next = (half + 1) % 3
  return next > room ? 0 : next
}

/** Lundi de la semaine d'une date ISO, décalé de `weeks` semaines */
export function mondayOf(isoDay: string, weeks = 0): string {
  const [y, m, d] = isoDay.split('-').map(Number)
  const date = new Date(y, m - 1, d)
  const back = (date.getDay() + 6) % 7
  date.setDate(date.getDate() - back + 7 * weeks)
  return iso(date)
}

/** Synthèse et export CSV des temps : réservés aux contributeurs et au-dessus (B-14). Le refus
 *  (403) s'affiche explicitement au lieu d'une page vide ; un autre état (404 : prestataire) non. */
export const timeDenied = (error: unknown): boolean =>
  typeof error === 'object' && error !== null && (error as { status?: number }).status === 403

export const timeDeniedMessage = () => tr('Les temps passés sont réservés aux contributeurs et au-dessus.')

/** Feuille de temps validée (0.4.3) : projets dont la semaine reste à envoyer (brouillon ou renvoyée). */
export function toSend(weeks: { project: string; status: string }[] | undefined): string[] {
  return (weeks ?? []).filter((w) => w.status === 'draft' || w.status === 'returned').map((w) => w.project)
}

/** Jour ouvré voisin d'une date ISO (−1 : la veille ouvrée, +1 : le lendemain ouvré). */
export function nextWorkday(isoDay: string, step: -1 | 1): string {
  const [y, m, d] = isoDay.split('-').map(Number)
  const date = new Date(y, m - 1, d)
  do date.setDate(date.getDate() + step)
  while (date.getDay() === 0 || date.getDay() === 6)
  return iso(date)
}

/** Une semaine passée restée à envoyer ou renvoyée est visible de son responsable (0.6.1) : on le dit à la personne */
export const visibleToManager = (status: string, weekStart: string, now: string): boolean => (status === 'draft' || status === 'returned') && weekStart < mondayOf(now)

/** Libellé de l'état d'une semaine sur un projet à temps validés */
export const weekStatusLabel = (status: string): string =>
  status === 'submitted' ? tr('envoyée') : status === 'approved' ? tr('validée') : status === 'returned' ? tr('renvoyée') : tr('à envoyer')
