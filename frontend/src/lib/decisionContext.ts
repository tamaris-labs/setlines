/**
 * Contexte d'une décision (audit PC du 30 octobre, A02) : d'où l'on vient quand on ouvre
 * l'atelier — origine, lentille et chemin de Spot, indicateur, date d'observation, projets du
 * signal. Module pur.
 *
 * Le lien ne porte que des identifiants, jamais un nom ni un montant : le serveur les relit avec
 * les droits de la personne qui l'ouvre (GET /api/peak/context). Il ne crée donc aucun droit ;
 * un projet devenu invisible disparaît sans être nommé.
 */
import { definitions, LENSES, lensLabel, type IndicatorKey, type Lens } from './indicators'
import { tr } from './i18n'

export type Origin = 'spot' | 'tableau' | 'alerte'

export interface DecisionContext {
  from: Origin
  /** Indicateur de départ (Spot ou tableau de bord) */
  indicator: IndicatorKey | null
  /** Lentilles et chemin de la carte Spot (identifiants de nœuds, pas de libellés) */
  lens: Lens | null
  then: Lens[]
  path: string[]
  /** Date d'observation du signal (AAAA-MM-JJ) */
  observed: string | null
  /** Projets du signal, tels que vus à l'origine : identifiants seulement */
  ids: string[]
}

const ORIGINS: readonly Origin[] = ['spot', 'tableau', 'alerte']
const INDICATORS: readonly IndicatorKey[] = ['weather', 'progress', 'budget', 'delay', 'protected', 'stale']
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i
/** Clé de nœud Spot : « unit:… », « pf:…/theme:… », « year:2026 », « method:scrum »… */
const NODE = /^[a-z]+:[\w-]{1,64}(?:\/[a-z]+:[\w-]{1,64}){0,4}$/
/** Au-delà, le lien est tronqué (même borne que le serveur) */
const MAX_IDS = 50

const validDay = (v: string | null): string | null => {
  if (!v || !/^\d{4}-\d{2}-\d{2}$/.test(v)) return null
  const d = new Date(`${v}T00:00:00Z`)
  return Number.isNaN(d.getTime()) || d.toISOString().slice(0, 10) !== v ? null : v
}

const list = (v: string | null) => (v ?? '').split(',').map((x) => x.trim()).filter(Boolean)

/**
 * Lit le contexte d'une adresse (« depuis=spot&ind=protected&l=org&p=unit:…&obs=…&ids=… »).
 * Sans origine connue : pas de contexte (lien direct). Tout morceau invalide est ignoré.
 */
export function decodeContext(query: string): DecisionContext | null {
  const q = new URLSearchParams(query.startsWith('?') ? query.slice(1) : query)
  const from = q.get('depuis') as Origin | null
  if (!from || !ORIGINS.includes(from)) return null
  const lens = q.get('l') as Lens | null
  const ind = q.get('ind') as IndicatorKey | null
  const validLens = lens && LENSES.includes(lens) ? lens : null
  return {
    from,
    indicator: ind && INDICATORS.includes(ind) ? ind : null,
    lens: validLens,
    then: validLens ? list(q.get('e')).filter((l): l is Lens => LENSES.includes(l as Lens) && l !== validLens).slice(0, 3) : [],
    // Un chemin n'a de sens qu'avec sa lentille
    path: validLens ? list(q.get('p')).filter((k) => NODE.test(k)).slice(0, 6) : [],
    observed: validDay(q.get('obs')),
    ids: [...new Set(list(q.get('ids')).filter((id) => UUID.test(id)))].slice(0, MAX_IDS),
  }
}

/** Le contexte en paramètres d'adresse, sans « ? ». Les virgules restent lisibles. */
export function encodeContext(c: DecisionContext): string {
  const q = new URLSearchParams({ depuis: c.from })
  if (c.indicator) q.set('ind', c.indicator)
  if (c.lens) {
    q.set('l', c.lens)
    if (c.then.length) q.set('e', c.then.join(','))
    if (c.path.length) q.set('p', c.path.join(','))
  }
  if (c.observed) q.set('obs', c.observed)
  const ids = [...new Set(c.ids.filter((id) => UUID.test(id)))].slice(0, MAX_IDS)
  if (ids.length) q.set('ids', ids.join(','))
  return q.toString().replace(/%2C/g, ',').replace(/%3A/g, ':').replace(/%2F/g, '/')
}

/**
 * L'atelier ouvert depuis « Délais » du tableau de bord, sur les projets à date protégée menacée :
 * le fil dit « Tableau de bord », pas « Panorama » (rejeu du 18/11).
 */
export const dashboardWorkshop = (ids: string[], observed: string | null): DecisionContext => ({
  from: 'tableau',
  indicator: 'protected',
  lens: null,
  then: [],
  path: [],
  observed,
  ids,
})

export const workshopHref = (c: DecisionContext | null) => (c ? `#/atelier?${encodeContext(c)}` : '#/atelier')
export const peakHref = (c: DecisionContext | null) => (c ? `#/peak?${encodeContext(c)}` : '#/peak')

/** Retour à l'origine : Spot rouvre la même lentille, le même niveau et l'explication de l'indicateur. */
export function originHref(c: DecisionContext): string {
  if (c.from === 'tableau') return '#/tableau-de-bord'
  if (c.from === 'alerte') return '#/notifications'
  const q = new URLSearchParams()
  if (c.lens) q.set('l', c.lens)
  if (c.then.length) q.set('e', c.then.join(','))
  if (c.path.length) q.set('p', c.path.join(','))
  if (c.indicator) q.set('i', c.indicator)
  const s = q.toString().replace(/%2C/g, ',').replace(/%3A/g, ':').replace(/%2F/g, '/')
  return s ? `#/carte?${s}` : '#/carte'
}

export const originLabel: Record<Origin, string> = {
  spot: tr('Panorama'),
  tableau: tr('Tableau de bord'),
  alerte: tr('Alerte'),
}

export const indicatorLabel = (c: DecisionContext) => (c.indicator ? definitions[c.indicator].label : null)

/** Filtre lisible : « Organisation › Services techniques ». Les noms viennent de la carte relue. */
export function filterLabel(c: DecisionContext, names: string[]): string | null {
  if (!c.lens) return null
  const lenses = [c.lens, ...c.then].map((l) => lensLabel[l]).join(' puis ')
  return names.length ? `${lenses} › ${names.join(' › ')}` : lenses
}

// --- Unités : des projets d'un côté, des mois d’équipe en surcharge de l'autre ---

const plural = (n: number, one: string, many: string) => `${n} ${n > 1 ? many : one}`

/** « 2 projets à dates protégées menacées » : l'unité du signal de Spot. */
export const projectsAtRisk = (n: number) => plural(n, tr('projet à date protégée menacée'), tr('projets à dates protégées menacées'))

/** « 4 mois d’équipe en surcharge » : l'unité de Peak et de l'atelier. */
export const teamMonthConflicts = (n: number) => (n ? plural(n, tr('mois d’équipe en surcharge'), tr('mois d’équipe en surcharge')) : tr('aucun mois d’équipe en surcharge'))

/** Définition affichée partout où les deux unités se croisent. */
export const CONFLICT_DEFINITION =
  tr('Un mois d’équipe en surcharge : une équipe, un mois, où les projets à dates protégées demandent plus que sa capacité.')

/** Conflits (équipe × mois) où figure au moins un projet du signal. */
export function conflictsTouching(conflicts: { project_ids?: (string | null)[] }[], ids: Iterable<string>): number {
  const set = new Set(ids)
  return conflicts.filter((c) => (c.project_ids ?? []).some((id) => id !== null && set.has(id))).length
}

/** Pourquoi l'atelier raisonne plus large que le signal, en une phrase. */
export function scopeSentence(scope: string | null, total: number, touching: number): string {
  const where = scope ? `« ${scope} »` : tr('votre périmètre d’origine')
  const base = tr('Portée élargie au portefeuille entier : les conflits se calculent sur toutes les équipes partagées, et une équipe sature avec les projets de toutes les directions, pas seulement ceux de {where}.', { where })
  if (!total) return base
  return `${base} ${touching ? tr('{plural} sur {total} touche{v} les projets du signal.', { plural: plural(touching, 'conflit', 'conflits'), total, v: touching > 1 ? 'nt' : '' }) : tr('Aucun des {plural} ne touche les projets du signal.', { plural: plural(total, 'conflit', 'conflits') })}`
}

/**
 * Le contexte en une ligne de texte, pour une demande d'arbitrage : ni nom de projet ni montant,
 * car le destinataire relit l'atelier avec ses propres droits.
 */
export function contextText(c: DecisionContext, opts: { scope: string | null; signal: number; conflicts: number; observedLabel: string | null }): string {
  const parts = [tr('Contexte : {originLabel}', { originLabel: originLabel[c.from] })]
  if (opts.scope) parts.push(opts.scope)
  const ind = indicatorLabel(c)
  if (c.indicator === 'protected') parts.push(projectsAtRisk(opts.signal))
  else if (ind) parts.push(tr('indicateur « {ind} »', { ind }))
  if (opts.observedLabel) parts.push(tr('observé le {observedLabel}', { observedLabel: opts.observedLabel }))
  return tr('{join}. L’atelier compare {teamMonthConflicts} au plan validé, calculés sur toutes les équipes partagées.', { join: parts.join(', '), teamMonthConflicts: teamMonthConflicts(opts.conflicts) })
}
