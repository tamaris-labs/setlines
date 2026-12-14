import type { PriorityItem } from '../api'
import { tr, locale } from './i18n'
import { formatCode } from './codes'

/**
 * Matrice de priorisation du portefeuille (lot EB, rc.12) : module pur.
 *
 * Deux lectures : valeur × effort, valeur × risque. Chaque élément noté tombe dans un quadrant ;
 * un élément sans valeur notée est listé à part (« Valeur non notée »), un élément noté sans
 * second axe aussi (« Effort non estimé », « Risque non évalué ») : rien n'est placé au hasard.
 *
 * Seuils :
 * - valeur haute à partir de 50 sur 100 (le milieu de la notation) ;
 * - effort élevé au-dessus de la médiane des efforts connus du périmètre (relatif : un petit
 *   portefeuille n'a pas les mêmes ordres de grandeur qu'un grand) ;
 * - risque élevé à partir d'une criticité de 9, la zone « forte » de la matrice des risques.
 */

export type Axis = 'effort' | 'risk'
export type QuadrantKey = 'quick' | 'major' | 'question' | 'avoid'

export const VALUE_CUT = 50
export const RISK_CUT = 9

export const axisLabel: Record<Axis, string> = { effort: tr('Valeur × effort'), risk: tr('Valeur × risque') }

export const quadrantInfo: Record<Axis, Record<QuadrantKey, { title: string; hint: string }>> = {
  effort: {
    quick: { title: tr('Gains rapides'), hint: tr('Forte valeur, effort contenu : à engager en premier.') },
    major: { title: tr('Projets majeurs'), hint: tr('Forte valeur, effort important : à planifier et à doter.') },
    question: { title: tr('À questionner'), hint: tr('Valeur faible, effort contenu : utiles, sans urgence.') },
    avoid: { title: tr('À éviter'), hint: tr('Valeur faible, effort important : à revoir ou à arrêter.') },
  },
  risk: {
    quick: { title: tr('À engager'), hint: tr('Forte valeur, risque maîtrisé.') },
    major: { title: tr('Paris à encadrer'), hint: tr('Forte valeur, risque fort : à suivre de près.') },
    question: { title: tr('À questionner'), hint: tr('Valeur faible, risque maîtrisé.') },
    avoid: { title: tr('À éviter'), hint: tr('Valeur faible, risque fort : à revoir ou à arrêter.') },
  },
}

/** Ordre de lecture (liste au téléphone, grille à l'écran) : haut gauche, haut droit, bas… */
export const QUADRANTS: QuadrantKey[] = ['quick', 'major', 'question', 'avoid']

export function median(values: number[]): number | null {
  if (!values.length) return null
  const s = [...values].sort((a, b) => a - b)
  const m = Math.floor(s.length / 2)
  return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2
}

/** Seuil d'effort : la médiane des efforts connus des éléments notés. */
export function effortCut(items: PriorityItem[]): number | null {
  return median(items.filter((i) => i.value !== null && i.effort !== null).map((i) => i.effort as number))
}

export function quadrantOf(value: number, other: number, otherCut: number, axis: Axis): QuadrantKey {
  const high = value >= VALUE_CUT
  const heavy = axis === 'risk' ? other >= otherCut : other > otherCut
  if (high) return heavy ? 'major' : 'quick'
  return heavy ? 'avoid' : 'question'
}

export interface Matrix {
  axis: Axis
  /** Seuil de l'axe choisi (médiane de l'effort, ou criticité 9) ; null si rien à placer */
  cut: number | null
  quadrants: Record<QuadrantKey, PriorityItem[]>
  /** Notés, mais sans second axe : effort non estimé, ou risque non évalué */
  missing: PriorityItem[]
  /** Sans valeur notée */
  unrated: PriorityItem[]
}

export function matrix(items: PriorityItem[], axis: Axis): Matrix {
  const cut = axis === 'effort' ? effortCut(items) : RISK_CUT
  const quadrants: Record<QuadrantKey, PriorityItem[]> = { quick: [], major: [], question: [], avoid: [] }
  const missing: PriorityItem[] = []
  const unrated: PriorityItem[] = []
  for (const item of items) {
    if (item.value === null) {
      unrated.push(item)
      continue
    }
    const other = axis === 'effort' ? item.effort : item.risk
    if (other === null || cut === null) {
      missing.push(item)
      continue
    }
    quadrants[quadrantOf(item.value, other, cut, axis)].push(item)
  }
  const byValue = (a: PriorityItem, b: PriorityItem) => (b.value ?? -1) - (a.value ?? -1) || a.name.localeCompare(b.name, 'fr')
  for (const k of QUADRANTS) quadrants[k].sort(byValue)
  missing.sort(byValue)
  unrated.sort((a, b) => a.name.localeCompare(b.name, 'fr'))
  return { axis, cut: axis === 'effort' ? cut : RISK_CUT, quadrants, missing, unrated }
}

export const missingLabel: Record<Axis, string> = { effort: tr('Effort non estimé'), risk: tr('Risque non évalué') }

/** Repère d'un élément : « D-12 » pour une demande, rien pour un projet. */
export function itemRef(i: PriorityItem): string | null {
  return i.kind === 'request' ? formatCode('request', i.number) : null
}

/** Ligne de faits : « Valeur 82 · 25 jours · criticité 6 ». */
export function itemFacts(i: PriorityItem): string {
  const parts: string[] = []
  if (i.value !== null) parts.push(tr('Valeur {value}', { value: i.value }))
  if (i.effort !== null) parts.push(tr('{n} jours', { n: formatDays(i.effort) }))
  if (i.risk !== null) parts.push(i.risk ? tr('criticité {risk}', { risk: i.risk }) : tr('aucun risque ouvert'))
  return parts.join(' · ')
}

function formatDays(n: number): string {
  return Number.isInteger(n) ? String(n) : n.toLocaleString(locale(), { maximumFractionDigits: 1 })
}

/** Lien d'un élément : sa fiche projet, ou la demande dans Lineup. */
export function itemHref(i: PriorityItem): string {
  return i.kind === 'project' ? `#/projets/${i.id}` : `#/demandes/${i.id}`
}
