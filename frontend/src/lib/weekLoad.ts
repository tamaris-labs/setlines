/**
 * Charge par personne, semaine par semaine (0.4.2) : logique sans interface. Le serveur décide de
 * qui est montré et de ce qui est nommé ; ici, le ton de chaque semaine face au seuil de
 * l'organisation, les phrases de synthèse et la définition des trois chiffres, la même partout.
 */
import type { PersonWeeks, WeekLoad } from '../api'
import { locale, tr } from './i18n'

export type Tone = 'empty' | 'calm' | 'swell' | 'rough'

/** Horizons proposés ; 12 semaines par défaut, 4 au téléphone (décision du 26/11) */
export const HORIZONS = [4, 12, 26, 52] as const
export const DEFAULT_WEEKS = 12
export const PHONE_WEEKS = 4

/** Pourcentage d'une semaine ; vide sans capacité ni charge */
export function weekPct(w: Pick<WeekLoad, 'load' | 'capacity'>): number | null {
  if (w.capacity > 0) return Math.round((w.load / w.capacity) * 100)
  return null
}

/** Ton d'une semaine face au seuil : au-delà, grosse mer ; dès 85 % du seuil, houle. */
export function weekTone(w: Pick<WeekLoad, 'load' | 'capacity'>, threshold: number): Tone {
  if (w.load < 0.05) return 'empty'
  const pct = weekPct(w)
  if (pct === null) return 'rough' // chargée une semaine sans capacité (absence, jour non travaillé)
  return pct > threshold ? 'rough' : pct >= threshold * 0.85 ? 'swell' : 'calm'
}

/** Charge moyenne de la personne sur les semaines données, en % de sa capacité */
export function averagePct(weeks: Pick<WeekLoad, 'load' | 'capacity'>[]): number | null {
  const load = weeks.reduce((s, w) => s + w.load, 0)
  const cap = weeks.reduce((s, w) => s + w.capacity, 0)
  return cap > 0 ? Math.round((load / cap) * 100) : null
}
/** La phrase d'alerte : combien de personnes dépassent le seuil sur l'horizon. */
/** La phrase d'alerte : combien de personnes dépassent le seuil sur l'horizon ; « mine » : la personne ne voit qu'elle-même, la phrase parle d'elle seule. */
export function overloadLead(people: PersonWeeks[], threshold: number, weeks: number, mine = false): { text: string; tone?: 'rough' } {
  const over = people.filter((p) => p.over_weeks > 0).length
  if (!people.length) return { text: tr('Aucune personne à montrer.') }
  if (mine) {
    const me = people[0]
    if (!me.over_weeks) return { text: tr('Votre charge reste sous {pct} % de votre capacité sur les {weeks} prochaines semaines.', { pct: threshold, weeks }) }
    return { text: me.over_weeks > 1 ? tr('Votre charge dépasse {pct} % de votre capacité {n} semaines sur les {weeks} prochaines.', { pct: threshold, n: me.over_weeks, weeks }) : tr('Votre charge dépasse {pct} % de votre capacité une semaine sur les {weeks} prochaines.', { pct: threshold, weeks }), tone: 'rough' }
  }
  if (over === 0) return { text: tr('Personne n’est au-delà de {pct} % sur les {weeks} prochaines semaines.', { pct: threshold, weeks }) }
  return {
    text:
      over > 1
        ? tr('{n} personnes au-delà de {pct} % sur les {weeks} prochaines semaines.', { n: over, pct: threshold, weeks })
        : tr('Une personne au-delà de {pct} % sur les {weeks} prochaines semaines.', { pct: threshold, weeks }),
    tone: 'rough',
  }
}

/** « 2,5 » à la française */
export const days = (v: number) => v.toLocaleString(locale(), { maximumFractionDigits: 1 })

/** Semaine courte : « 30 nov. » */
export const weekLabel = (iso: string) => new Date(`${iso}T12:00:00`).toLocaleDateString(locale(), { day: 'numeric', month: 'short' })

/** Phrase d'une semaine, la même à l'écran et pour un lecteur d'écran */
export function weekDetail(w: WeekLoad): string {
  if (w.capacity > 0) return tr('Semaine du {week} : {load} jours affectés pour {cap} jours disponibles', { week: weekLabel(w.week), load: days(w.load), cap: days(w.capacity) })
  return w.load > 0 ? tr('Semaine du {week} : {load} jours affectés, aucun jour disponible', { week: weekLabel(w.week), load: days(w.load) }) : tr('Semaine du {week} : rien d’affecté', { week: weekLabel(w.week) })
}

/** Jours travaillés lisibles : « lun. à jeu. », « lun., mer., ven. » */
export const WEEKDAY_NAMES = () => [tr('lun.'), tr('mar.'), tr('mer.'), tr('jeu.'), tr('ven.')]

export function workDaysLabel(daysCode: string | null | undefined): string {
  const code = daysCode || '12345'
  if (code === '12345') return tr('lundi à vendredi')
  const names = WEEKDAY_NAMES()
  const picked = [...code].map((c) => Number(c)).sort()
  const consecutive = picked.every((d, i) => i === 0 || d === picked[i - 1] + 1)
  if (consecutive && picked.length > 2) return tr('{from} à {to}', { from: names[picked[0] - 1], to: names[picked[picked.length - 1] - 1] })
  return picked.map((d) => names[d - 1]).join(', ')
}

/**
 * Les trois chiffres de charge (P9), définis partout pareil : écran Équipes, aide, assistant.
 */
export const FIGURES = () => ({
  requested: tr('Demandé : ce que les projets demandent à l’équipe, aux dates qu’ils ont prévues.'),
  arbitrated: tr('Après arbitrage : ce qu’il en reste une fois les projets placés sur la capacité (Arbitrage).'),
  assigned: tr('Affecté : les tâches confiées nommément aux personnes, au prorata de leur affectation.'),
})
