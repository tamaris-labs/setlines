/**
 * Carte : arborescence du portefeuille par lentille, consolidation des indicateurs et
 * explication de chaque chiffre (cahier des charges, section 6). Module pur : aucune requête,
 * aucun rendu. Les valeurs par projet arrivent du serveur déjà filtrées par les droits.
 */
import { treemap, treemapSquarify, hierarchy } from 'd3-hierarchy'

import { consolidateWeather } from './weather'
import type { MapData, MapProject, Weather } from '../api'
import { tr } from './i18n'
import { methodName } from './method'
import { inProgress } from './portfolioCount'

export type Lens = 'org' | 'theme' | 'type' | 'method' | 'team' | 'weather' | 'year'
export type Measure = 'budget' | 'effort' | 'count'
export type ColorBy = 'weather' | 'delta' | 'risk'
export type Level = 'tenant' | 'group' | 'portfolio' | 'project'

export const LENSES: Lens[] = ['org', 'theme', 'type', 'method', 'team', 'weather', 'year']
export const lensLabel: Record<Lens, string> = {
  org: tr('Organisation'),
  theme: tr('Thème'),
  type: tr('Type de projet'),
  method: tr('Méthode'),
  team: tr('Équipe principale'),
  weather: tr('Météo'),
  year: tr('Portefeuille annuel'),
}
const WEATHER: Record<string, string> = { calm: tr('Calme'), swell: tr('Houle'), rough: tr('Grosse mer') }
export const measureLabel: Record<Measure, string> = { budget: tr('Budget'), effort: tr('Charge'), count: tr('Nombre de projets') }
export const colorLabel: Record<ColorBy, string> = { weather: tr('Météo'), delta: tr('Écart planning'), risk: tr('Risques') }

export interface MapNode {
  key: string
  /** Code du projet ou du portefeuille, en gris devant le nom (règle des codes courts, 1.2.1) */
  code?: string | null
  name: string
  level: Level
  /** Projet représenté par le nœud (niveau projet) */
  project?: MapProject
  children: MapNode[]
  /** Projets sans enfants sous ce nœud : base de toutes les consolidations */
  leaves: MapProject[]
}

const UNSET = tr('Non renseigné')

function node(key: string, name: string, level: Level, children: MapNode[], project?: MapProject, code = project?.code): MapNode {
  const leaves = children.length ? children.flatMap((c) => c.leaves) : project ? [project] : []
  return { key, code, name, level, project, children, leaves }
}

/** Groupe une liste en conservant l'ordre d'apparition des clés. */
function groupBy<T>(items: T[], key: (item: T) => string): Map<string, T[]> {
  const out = new Map<string, T[]>()
  for (const item of items) {
    const k = key(item)
    out.set(k, [...(out.get(k) ?? []), item])
  }
  return out
}

const byName = (a: MapNode, b: MapNode) =>
  a.name === UNSET ? 1 : b.name === UNSET ? -1 : a.name.localeCompare(b.name, 'fr')

/**
 * Arborescence de la carte. Organisation : direction (premier niveau) → portefeuille → projet →
 * sous-projets. Autres lentilles : groupe → projet → sous-projets ; un programme se classe selon
 * son projet de tête, pour qu'il ne soit jamais coupé en morceaux. Une seconde lentille (`then`)
 * subdivise chaque groupe (ou chaque portefeuille) avant les projets.
 */
export function buildTree(data: MapData, lens: Lens, then: Lens | Lens[] | null = null): MapNode {
  // Lentilles suivantes (lot CM) : autant qu'on veut, chacune subdivise la précédente
  const chain = (Array.isArray(then) ? then : then ? [then] : []).filter((l, i, all) => l !== lens && all.indexOf(l) === i)
  const rows = new Map(data.projects.map((p) => [p.id, p]))
  const kids = groupBy(
    data.projects.filter((p) => p.parent_id && rows.has(p.parent_id)),
    (p) => p.parent_id as string,
  )
  const projectNode = (p: MapProject): MapNode =>
    node(p.id, p.name, 'project', (kids.get(p.id) ?? []).map(projectNode).sort(byName), p)
  // Projets de premier niveau visibles (un sous-projet dont le parent est caché remonte)
  const tops = data.projects.filter((p) => !p.parent_id || !rows.has(p.parent_id))

  const units = new Map(data.org_units.map((u) => [u.id, u]))
  const rootUnit = (id: string | null) => {
    let unit = id ? units.get(id) : undefined
    while (unit?.parent_id && units.has(unit.parent_id)) unit = units.get(unit.parent_id)
    return unit
  }
  const named = (list: { id: string; name: string }[] | undefined) => new Map((list ?? []).map((x) => [x.id, x.name]))
  const themes = named(data.themes)
  const types = named(data.types)
  const teams = named(data.teams)

  /** Clé et libellé d'un projet selon une lentille « plate » */
  const keyOf = (l: Lens, p: MapProject): [string, string] => {
    switch (l) {
      case 'org': {
        const u = rootUnit(p.org_unit_id)
        return [u?.id ?? '', u?.name ?? UNSET]
      }
      case 'theme':
        return [p.theme_ids[0] ?? '', themes.get(p.theme_ids[0] ?? '') ?? UNSET]
      case 'type':
        return [p.type_id ?? '', types.get(p.type_id ?? '') ?? UNSET]
      case 'method':
        return [p.method ?? '', methodName(p.method ?? '') ?? UNSET]
      case 'team':
        return [p.team_id ?? '', teams.get(p.team_id ?? '') ?? tr('Sans charge déclarée')]
      case 'weather':
        return [p.weather ?? '', WEATHER[p.weather ?? ''] ?? UNSET]
      case 'year':
        return [p.fiscal_year ? String(p.fiscal_year) : '', p.fiscal_year ? tr('Portefeuille {fiscal_year}', { fiscal_year: p.fiscal_year }) : UNSET]
    }
  }
  /** Groupes d'une lentille plate, chacun subdivisé par les lentilles suivantes */
  const groupsOf = (items: MapProject[], l: Lens, prefix: string, rest: Lens[]): MapNode[] =>
    [...groupBy(items, (p) => keyOf(l, p)[0])].map(([id, list]) => {
      const key = `${prefix}${l}:${id || 'none'}`
      const children = rest.length ? groupsOf(list, rest[0], `${key}/`, rest.slice(1)) : list.map(projectNode).sort(byName)
      return node(key, keyOf(l, list[0])[1], 'group', children.sort(byName))
    })
  const leavesOf = (items: MapProject[], prefix: string) =>
    chain.length ? groupsOf(items, chain[0], prefix, chain.slice(1)) : items.map(projectNode).sort(byName)

  let groups: MapNode[]
  if (lens === 'org') {
    const portfolios = new Map(data.portfolios.map((p) => [p.id, p]))
    groups = [...groupBy(tops, (p) => rootUnit(p.org_unit_id)?.id ?? '')].map(([unitId, list]) => {
      const inner = [...groupBy(list, (p) => p.portfolio_id ?? '')].map(([pfId, items]) =>
        node(
          `pf:${pfId || 'none'}`,
          portfolios.get(pfId)?.name ?? tr('Hors portefeuille'),
          'portfolio',
          leavesOf(items, `pf:${pfId || 'none'}/`).sort(byName),
          undefined,
          portfolios.get(pfId)?.code,
        ),
      )
      return node(`unit:${unitId || 'none'}`, units.get(unitId)?.name ?? UNSET, 'group', inner.sort(byName))
    })
  } else {
    groups = groupsOf(tops, lens, '', chain)
  }
  return node('root', data.tenant, 'tenant', groups.sort(byName))
}

/** Nœud au bout d'un chemin de clés ; s'arrête au dernier nœud trouvé. */
export function walk(root: MapNode, path: string[]): MapNode[] {
  const trail = [root]
  for (const key of path) {
    const next = trail[trail.length - 1].children.find((c) => c.key === key)
    if (!next) break
    trail.push(next)
  }
  return trail
}

/** Chemin vers le nœud d'un projet (pour arriver sur la carte depuis une fiche). */
export function pathTo(root: MapNode, key: string): string[] | null {
  for (const child of root.children) {
    if (child.key === key) return [key]
    const sub = pathTo(child, key)
    if (sub) return [child.key, ...sub]
  }
  return null
}

// --- Indicateurs ---

export interface Indicators {
  count: number
  active: number
  weather: Weather
  /** Part du budget en grosse mer et en houle (0–1) */
  roughShare: number
  swellShare: number
  progress: number
  budgetPlanned: number | null
  /** Budget prévu des seuls projets dont on voit les montants, et leur nombre (audit pilote) :
   * la synthèse le dit « sur N projets » au lieu de tout masquer pour un seul budget caché */
  budgetSeen: { planned: number; committed: number; projects: number; hidden: number }
  budgetCommitted: number | null
  budgetSpent: number | null
  effortTotal: number
  effortLeft: number
  delayMax: number | null
  delayMean: number | null
  protectedRisk: number
  /** Pire criticité de risque ouvert (Risques) ; vide si aucun risque n'est visible */
  riskMax: number | null
  staleShare: number
  /** Ensemble composé uniquement de projets confidentiels masqués : ni météo ni avancement */
  undisclosed: boolean
}

const STALE_DAYS = 30
const isActive = (p: MapProject) => p.status === 'active'
const isStale = (p: MapProject) => isActive(p) && (p.stale_days === null || p.stale_days > STALE_DAYS)
/** Projets dont on peut lire l'état : une ligne masquée ne compte que dans les montants. */
export const disclosed = (leaves: MapProject[]) => leaves.filter((p) => !p.masked)
/** Poids budgétaire : sans montant visible, chaque projet compte pour un. */
const weightOf = (leaves: MapProject[]) => {
  const hidden = leaves.some((p) => p.budget_planned === null)
  return (p: MapProject) => (hidden ? 1 : p.budget_planned || 0)
}
const sum = (values: number[]) => values.reduce((s, v) => s + v, 0)

/** Météo d'un ensemble : un projet seul garde la sienne ; au-delà, part du budget en difficulté. */
export function weatherOf(all: MapProject[]): { weather: Weather; rough: number; swell: number } {
  return consolidateWeather(disclosed(all).map((p) => ({ weather: p.weather, weight: p.budget_planned })))
}

/** Avancement pondéré par la charge ; à défaut par le budget ; à défaut moyenne simple. */
export function progressOf(all: MapProject[], programme = false): number {
  const leaves = disclosed(all)
  if (!leaves.length) return 0
  // Règle d'un programme (0.5.0, lot 5, comme le serveur) : un sous-projet terminé compte pour
  // 100 %, et la charge ne pondère que si chacun en a une (sinon il pèserait zéro)
  const done = (p: MapProject) => (programme && p.status === 'done' ? 100 : (p.progress ?? 0))
  const effort = sum(leaves.map((p) => p.effort_total))
  if (programme ? leaves.every((p) => p.effort_total > 0) : effort > 0) return Math.round(sum(leaves.map((p) => p.effort_total * done(p))) / effort)
  const weight = weightOf(leaves)
  const budget = sum(leaves.map(weight))
  if (budget > 0) return Math.round(sum(leaves.map((p) => weight(p) * done(p))) / budget)
  return Math.round(sum(leaves.map(done)) / leaves.length)
}

/** Pire criticité ouverte des projets dont on voit les risques ; vide si on n'en voit aucun. */
function riskMaxOf(leaves: MapProject[]): number | null {
  const seen = leaves.map((p) => p.risk_max).filter((v): v is number => typeof v === 'number')
  return seen.length ? Math.max(...seen) : null
}

export function consolidate(leaves: MapProject[], programme = false): Indicators {
  const hidden = leaves.some((p) => p.budget_planned === null)
  const w = weatherOf(leaves)
  const delays = leaves.filter((p) => p.delta_weeks !== null)
  const weight = weightOf(delays)
  const delayWeight = sum(delays.map(weight))
  const active = disclosed(leaves).filter(isActive)
  return {
    count: leaves.length,
    active: active.length,
    weather: w.weather,
    roughShare: w.rough,
    swellShare: w.swell,
    progress: progressOf(leaves, programme),
    budgetPlanned: hidden ? null : sum(leaves.map((p) => p.budget_planned ?? 0)),
    budgetSeen: {
      planned: sum(leaves.map((p) => p.budget_planned ?? 0)),
      committed: sum(leaves.map((p) => (p.budget_planned === null ? 0 : (p.budget_committed ?? 0)))),
      projects: leaves.filter((p) => p.budget_planned !== null).length,
      hidden: leaves.filter((p) => p.budget_planned === null).length,
    },
    budgetCommitted: hidden ? null : sum(leaves.map((p) => p.budget_committed ?? 0)),
    budgetSpent: hidden ? null : sum(leaves.map((p) => p.budget_spent ?? 0)),
    effortTotal: sum(leaves.map((p) => p.effort_total)),
    effortLeft: sum(leaves.map((p) => p.effort_left)),
    delayMax: delays.length ? Math.max(...delays.map((p) => p.delta_weeks as number)) : null,
    // Un projet en avance sur sa référence ne compense pas le retard des autres (audit DGS, C14) :
    // « moy. −7 sem. » se lisait comme de l'avance pour toute une direction
    delayMean: delays.length
      ? Math.round(
          (delayWeight
            ? sum(delays.map((p) => weight(p) * Math.max(0, p.delta_weeks as number))) / delayWeight
            : sum(delays.map((p) => Math.max(0, p.delta_weeks as number))) / delays.length) * 10,
        ) / 10
      : null,
    protectedRisk: leaves.filter((p) => p.protected_risk).length,
    riskMax: riskMaxOf(leaves),
    staleShare: active.length ? active.filter(isStale).length / active.length : 0,
    undisclosed: leaves.length > 0 && disclosed(leaves).length === 0,
  }
}

// --- Indicateur explicable ---

export type IndicatorKey = 'weather' | 'progress' | 'budget' | 'delay' | 'protected' | 'stale'

export const definitions: Record<IndicatorKey, { label: string; definition: string; rule: string }> = {
  weather: {
    label: tr('Météo'),
    definition: tr('État de la mer de l’ensemble, à partir de la météo déclarée de chaque projet.'),
    rule: tr('Un projet seul garde sa météo déclarée. Au-delà, selon la part du budget en difficulté (grosse mer) : plus de 25 % → grosse mer, plus de 10 % → houle, sinon calme. Même règle dans le portefeuille, la carte et le plan.'),
  },
  progress: {
    label: tr('Avancement'),
    definition: tr('Part du travail réalisé sur l’ensemble des projets.'),
    rule: tr('Moyenne des avancements pondérée par la charge (jours/homme) ; à défaut par le budget, à défaut moyenne simple.'),
  },
  budget: {
    label: tr('Budget'),
    definition: tr('Budget prévu des projets, part déjà engagée (commandes) et part facturée.'),
    rule: tr('Somme des budgets prévus et engagés ; le facturé compte les factures enregistrées, payées ou non. Vide si l’un des montants n’est pas visible pour vous.'),
  },
  delay: {
    label: tr('Écart planning'),
    definition: tr('Décalage de la date de fin par rapport au dernier plan validé dans Arbitrage.'),
    rule: tr('Fin prévue moins fin du plan validé, en semaines : écart maximal et moyenne pondérée par le budget.'),
  },
  protected: {
    label: tr('Dates protégées menacées'),
    definition: tr('Jalons contractuels ou réglementaires dont la date prévue dépasse la date due.'),
    rule: tr('Nombre de projets ayant au moins une date protégée menacée.'),
  },
  stale: {
    // « Fraîcheur 0 % » se lisait « rien de frais » ; le libellé dit maintenant ce qu'on compte (UX-008)
    label: tr('Sans mise à jour depuis {STALE_DAYS} jours', { STALE_DAYS }),
    definition: tr('Projets en cours dont personne n’a rien mis à jour récemment.'),
    rule: tr('Part des projets actifs sans modification ni météo depuis {STALE_DAYS} jours.', { STALE_DAYS }),
  },
}

export interface Contributor {
  id: string
  code?: string | null
  name: string
  /** Valeur lisible du projet pour cet indicateur */
  value: string
  /** Poids dans l'indicateur (0–1), pour la barre de contribution */
  share: number
}

const pct = (v: number) => `${Math.round(v * 100)} %`
const weatherWord: Record<Weather, string> = { calm: tr('calme'), swell: tr('houle'), rough: tr('grosse mer') }

/** Projets qui font l'indicateur, du plus influent au moins influent. */
export function contributors(key: IndicatorKey, all: MapProject[], format: (n: number) => string = String): Contributor[] {
  const weight = weightOf(all)
  const total = sum(all.map(weight)) || 1
  // Les projets confidentiels masqués n'apparaissent jamais un par un
  const leaves = disclosed(all)
  const hidden = all.filter((p) => p.masked)
  const pick = (list: MapProject[], value: (p: MapProject) => string, share: (p: MapProject) => number) =>
    list
      .map((p) => ({ id: p.id, code: p.code, name: p.name, value: value(p), share: share(p) }))
      .sort((a, b) => b.share - a.share)
  switch (key) {
    case 'weather':
      // Grosse mer d'abord, puis houle ; chaque groupe par part de budget
      return (['rough', 'swell'] as const).flatMap((w) =>
        pick(leaves.filter((p) => p.weather === w), () => weatherWord[w], (p) => weight(p) / total),
      )
    case 'progress': {
      const effort = sum(leaves.map((p) => p.effort_total))
      return pick(leaves, (p) => `${p.progress} %`, (p) => (effort ? p.effort_total / effort : weight(p) / total))
    }
    case 'budget': {
      if (all.some((p) => p.budget_planned === null)) return []
      const rows = pick(leaves, (p) => format(p.budget_planned ?? 0), (p) => (p.budget_planned ?? 0) / total)
      if (!hidden.length) return rows
      const amount = sum(hidden.map((p) => p.budget_planned ?? 0))
      const label = hidden.length > 1 ? tr('{length} projets confidentiels', { length: hidden.length }) : tr('Projet confidentiel')
      return [...rows, { id: 'confidentiels', name: label, value: format(amount), share: amount / total }].sort((a, b) => b.share - a.share)
    }
    case 'delay': {
      const late = leaves.filter((p) => (p.delta_weeks ?? 0) > 0)
      const max = Math.max(1, ...late.map((p) => p.delta_weeks as number))
      return pick(late, (p) => tr('+{delta_weeks} sem.', { delta_weeks: p.delta_weeks }), (p) => (p.delta_weeks as number) / max)
    }
    case 'protected':
      return pick(leaves.filter((p) => p.protected_risk), () => tr('menacée'), (p) => weight(p) / total)
    case 'stale':
      return pick(
        leaves.filter(isStale),
        (p) => (p.stale_days === null ? 'jamais' : `${p.stale_days} j`),
        (p) => Math.min(1, (p.stale_days ?? 365) / 365),
      )
  }
}

/** Valeur principale lisible d'un indicateur. */
export function headline(key: IndicatorKey, ind: Indicators, format: (n: number) => string = String): string {
  switch (key) {
    case 'weather':
      return weatherWord[ind.weather]
    case 'progress':
      return `${ind.progress} %`
    case 'budget':
      return ind.budgetPlanned === null ? '—' : format(ind.budgetPlanned)
    case 'delay':
      // Pas « aucun retard » à côté d'une date protégée menacée (audit DGS, C14)
      // Un écart en semaines sous son étiquette (0.2.1, C5) : la date protégée menacée a son
      // propre indicateur, juste à côté ; « 0 sem. » ne rassure pas à tort (audit DGS, C14)
      return ind.delayMax === null ? '—' : ind.delayMax > 0 ? tr('+{delayMax} sem.', { delayMax: ind.delayMax }) : tr('{n} sem.', { n: 0 })
    case 'protected':
      // Une unité explicite : des projets, à ne pas confondre avec les mois d’équipe en surcharge de Peak
      return tr('{n} projet{v}', { n: ind.protectedRisk, v: ind.protectedRisk > 1 ? 's' : '' })
    case 'stale':
      return pct(ind.staleShare)
  }
}

// --- Taille, couleur et disposition ---

/** Projets en cours d'une zone : la règle de comptage de l'en-tête (D-22), pour la carte aussi (audit 0.1.18). */
export const liveLeaves = (n: MapNode) => n.leaves.filter(inProgress)

export function measureOf(n: MapNode, measure: Measure): number {
  const leaves = liveLeaves(n)
  if (measure === 'count') return leaves.length
  if (measure === 'effort') return sum(leaves.map((p) => p.effort_total))
  return sum(leaves.map((p) => p.budget_planned ?? 0))
}

/** Teinte d'une zone : jeton de météo, ou écart planning (au-delà de 4 semaines : grosse mer). */
export function toneOf(n: MapNode, color: ColorBy): Weather | 'neutral' {
  const leaves = liveLeaves(n)
  const ind = consolidate(leaves)
  if (color === 'weather') return leaves.length && !ind.undisclosed ? ind.weather : 'neutral'
  // Risques : forte ou critique (9 et plus) grosse mer, modérée houle, faible ou aucun calme
  if (color === 'risk') return ind.riskMax === null ? 'neutral' : ind.riskMax >= 9 ? 'rough' : ind.riskMax >= 4 ? 'swell' : 'calm'
  if (ind.delayMax === null) return 'neutral'
  return ind.delayMax > 4 ? 'rough' : ind.delayMax > 0 ? 'swell' : 'calm'
}

export interface Tile {
  node: MapNode
  x: number
  y: number
  w: number
  h: number
}

/**
 * Disposition en carte proportionnelle (squarified) des enfants d'un nœud. Une zone de valeur
 * nulle (budget non visible, projet sans charge) garde une petite place pour rester cliquable.
 */
/**
 * Mesure réellement utilisée : le budget ne pèse que s'il est visible partout à ce niveau ;
 * sinon les zones dont les montants sont cachés paraîtraient vides. On compte alors les projets.
 */
export function effectiveMeasure(n: MapNode, measure: Measure): Measure {
  return measure === 'budget' && n.leaves.some((p) => p.budget_planned === null) ? 'count' : measure
}

export function layout(parent: MapNode, wanted: Measure, width: number, height: number, gap = 4): Tile[] {
  if (!parent.children.length || width <= 0 || height <= 0) return []
  const measure = effectiveMeasure(parent, wanted)
  let values = parent.children.map((c) => measureOf(c, measure))
  // Rien à mesurer (montants masqués) : on compte les projets
  if (!sum(values)) values = parent.children.map((c) => Math.max(1, c.leaves.length))
  const floor = (sum(values) || 1) * 0.02
  const weights = new Map(parent.children.map((c, i) => [c.key, Math.max(values[i], floor)]))
  const root = hierarchy<{ key?: string; children?: { key: string }[] }>({
    children: parent.children.map((c) => ({ key: c.key })),
  })
    .sum((d) => (d.key ? (weights.get(d.key) ?? 0) : 0))
    .sort((a, b) => (b.value ?? 0) - (a.value ?? 0))
  treemap<{ key?: string }>().tile(treemapSquarify).size([width, height]).paddingInner(gap).round(true)(root)
  const byKey = new Map(parent.children.map((c) => [c.key, c]))
  return (root.leaves() as unknown as { data: { key: string }; x0: number; y0: number; x1: number; y1: number }[]).map(
    (l) => ({ node: byKey.get(l.data.key) as MapNode, x: l.x0, y: l.y0, w: l.x1 - l.x0, h: l.y1 - l.y0 }),
  )
}

export const levelLabel: Record<Level, string> = {
  tenant: tr('Organisation'),
  group: tr('Groupe'),
  portfolio: tr('Portefeuille'),
  project: tr('Projet'),
}

/** Répartition d'une zone en projets par état de la mer (Panorama parlant, demande du 17/11) :
 * les projets en cours dont la météo se lit, le confidentiel masqué laissé de côté. */
export function seaSpread(leaves: MapProject[]): { calm: number; swell: number; rough: number; total: number } {
  const seen = leaves.filter((p) => inProgress(p) && p.weather)
  const count = (w: Weather) => seen.filter((p) => p.weather === w).length
  return { calm: count('calm'), swell: count('swell'), rough: count('rough'), total: seen.length }
}

/** Phrase d'arrivée du Panorama : « N projets en grosse mer dans M zones · K dates protégées
 * menacées », sur les zones affichées ; vide quand rien n'est en grosse mer ni menacé. */
export function arrivalFacts(zones: MapNode[]): { rough: number; zones: number; protectedRisk: number } {
  let rough = 0
  let hit = 0
  let protectedRisk = 0
  for (const z of zones) {
    const live = z.leaves.filter(inProgress)
    const r = seaSpread(live).rough
    rough += r
    if (r > 0) hit += 1
    protectedRisk += live.filter((p) => p.protected_risk).length
  }
  return { rough, zones: hit, protectedRisk }
}

/**
 * Projets comptés sous un nœud. Un programme (nœud projet qui a des sous-projets) : tout le
 * programme, sous-projets terminés compris, hors préparation (règle d'un programme, 0.5.0, la
 * même que la liste des projets et le comité). Un autre niveau : les projets en cours (D-22).
 */
function countedLeaves(n: MapNode): MapProject[] {
  if (n.level === 'project' && n.children.length) return n.leaves.filter((p) => p.status !== 'draft')
  return n.leaves.filter(inProgress)
}

/** Indicateurs d'un nœud selon sa règle (`countedLeaves`). */
export const consolidateNode = (n: MapNode): Indicators => consolidate(countedLeaves(n), n.level === 'project' && n.children.length > 0)
