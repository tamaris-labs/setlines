import { expectedProgress } from './expected'
import { consolidateWeather } from './weather'
import type { Project, Weather } from '../api'

/** Projets sans enfants : base de toutes les consolidations. */
export function leaves(project: Project): Project[] {
  return project.children.length ? project.children.flatMap(leaves) : [project]
}

/** Ce qui compte dans les totaux : un sous-projet en préparation n'y entre pas avant son lancement (rc.27). */
export function counted(project: Project): Project[] {
  const items = leaves(project)
  return project.status === 'draft' ? items : items.filter((p) => p.status !== 'draft')
}

/** Montant connu, ou 0 quand la personne connectée n'a pas à le voir. */
const amount = (value: number | null) => value ?? 0

/** Budget consolidé ; vide si l'un des montants est masqué pour la personne connectée. */
export function totalBudget(project: Project): number | null {
  const items = counted(project)
  if (items.some((p) => p.budget_planned === null)) return null
  return items.reduce((s, p) => s + amount(p.budget_planned), 0)
}

/** Engagé consolidé, sur les mêmes projets que le budget : les deux montants se comparent. */
export function totalCommitted(project: Project): number {
  return counted(project).reduce((s, p) => s + amount(p.budget_committed), 0)
}

/**
 * Avancement prévu à date d'un programme (0.1.18) : celui de chacun de ses projets comptés, au
 * rythme de son propre calendrier, pondéré par le budget comme l'avancement fait. Un projet
 * terminé vaut 100. Les dates du programme entier ne servent pas : il dure aussi longtemps que
 * son projet le plus long, et la comparaison « fait pour prévu » n'aurait plus de sens.
 */
export function expectedOfProgramme(project: Project, today: string): number | null {
  const items = counted(project)
    .filter((p) => p.progress !== null)
    .map((p) => ({ weight: amount(p.budget_planned), expected: p.status === 'done' ? 100 : expectedProgress(p.start_date, p.end_date, today) }))
  const known = items.filter((i): i is { weight: number; expected: number } => i.expected !== null)
  if (!known.length) return null
  const budget = known.reduce((s, i) => s + i.weight, 0)
  if (!budget) return Math.round(known.reduce((s, i) => s + i.expected, 0) / known.length)
  return Math.round(known.reduce((s, i) => s + i.weight * i.expected, 0) / budget)
}

/** Sous-projets en préparation, hors des totaux du programme : leur nombre et leur budget. */
export function preparing(project: Project): { count: number; budget: number } {
  const items = project.status === 'draft' ? [] : leaves(project).filter((p) => p.status === 'draft')
  return { count: items.length, budget: items.reduce((s, p) => s + amount(p.budget_planned), 0) }
}

/** Avancement pondéré par le budget, comme la consolidation côté serveur. */
export function weightedProgress(project: Project): number {
  // Un sous-projet confidentiel masqué n'entre pas dans l'avancement
  const items = counted(project).filter((p) => p.progress !== null)
  if (!items.length) return 0
  const budget = items.reduce((s, p) => s + amount(p.budget_planned), 0)
  if (!budget) return Math.round(items.reduce((s, p) => s + (p.progress ?? 0), 0) / items.length)
  return Math.round(items.reduce((s, p) => s + amount(p.budget_planned) * (p.progress ?? 0), 0) / budget)
}

/**
 * Météo consolidée (cahier des charges, section 6) : un projet simple garde sa météo ; un
 * programme passe en grosse mer au-delà de 25 % de son budget en difficulté, en houle au-delà
 * de 10 %.
 */
export function consolidatedWeather(project: Project): Weather {
  if (!project.children.length) return project.weather ?? 'calm'
  return consolidateWeather(leaves(project).map((p) => ({ weather: p.weather, weight: p.budget_planned }))).weather
}

export function hasProtectedRisk(project: Project): boolean {
  return leaves(project).some((p) => p.protected_milestone_at_risk)
}

/** Engagé au-delà du prévu : même règle que le compte « au-delà du prévu » du tableau de bord (lib/overview.ts). */
const isOverBudget = (p: Project) => p.budget_planned != null && p.budget_committed != null && p.budget_committed > p.budget_planned

/** Un projet, ou l'un de ses sous-projets, a engagé plus que son budget prévu. */
function hasOverBudget(project: Project): boolean {
  return leaves(project).some(isOverBudget)
}

export interface PortfolioFilter {
  orgUnitId?: string
  themeId?: string
  typeId?: string
  weather?: Weather
  /** P12 (0.1.20) : seulement les projets à dates protégées menacées (« #/?menace=1 ») */
  atRisk?: boolean
  /** Seulement les projets au-delà du budget prévu (« #/?budget=depasse », bouton Budget de « Où regarder ») */
  overBudget?: boolean
  /** CL (0.1.20) : montrer aussi les projets archivés, masqués par défaut */
  archived?: boolean
}

export function filterProjects(projects: Project[], f: PortfolioFilter): Project[] {
  return projects.filter(
    (p) =>
      (!f.orgUnitId || p.portfolio?.org_unit?.id === f.orgUnitId) &&
      (!f.themeId || p.themes.some((t) => t.id === f.themeId)) &&
      (!f.typeId || p.type_id === f.typeId) &&
      (!f.weather || matchesWeather(p, f.weather)) &&
      (!f.atRisk || hasProtectedRisk(p)) &&
      (!f.overBudget || hasOverBudget(p)) &&
      (Boolean(f.archived) || !p.archived_at),
  )
}

/**
 * Un programme répond au filtre de météo par sa météo consolidée ou par l'un de ses sous-projets :
 * « Grosse mer » montre tous les projets en grosse mer du bandeau (audit 0.1.18, DSI A4).
 */
function matchesWeather(project: Project, weather: Weather): boolean {
  if (consolidatedWeather(project) === weather) return true
  return project.children.length > 0 && leaves(project).some((p) => (p.weather ?? 'calm') === weather)
}

/**
 * Nombre de projets que montrent des lignes de la liste : un programme compte ses sous-projets
 * qui répondent au filtre, comme le tableau de bord (rejeu du 18/11 : « Houle » donnait 5 lignes
 * contre 6 projets au tableau de bord). Un programme sans sous-projet qui réponde compte pour un.
 */
export function projectCount(rows: Project[], f: PortfolioFilter = {}): number {
  return rows.reduce((n, p) => n + (p.children.length ? Math.max(1, leaves(p).filter((l) => leafFits(l, f)).length) : 1), 0)
}

/** Un projet sans enfants répond-il aux filtres de météo et de dates menacées ? */
function leafFits(p: Project, f: PortfolioFilter): boolean {
  return (!f.weather || (p.weather ?? 'calm') === f.weather) && (!f.atRisk || Boolean(p.protected_milestone_at_risk)) && (!f.overBudget || isOverBudget(p))
}

/** Filtre de météo ou de dates menacées actif : il retient les sous-projets en cause d'un programme. */
export const filtersChildren = (f: PortfolioFilter) => Boolean(f.weather || f.atRisk || f.overBudget)

/**
 * Sous-projets d'un programme que montre la liste filtrée (retour du 08/12, 0.9.5) : sous « Grosse
 * mer », ceux qui y sont, et non tous ses sous-projets, calmes compris. Le compte, l'export et la
 * liste suivent la même règle. Sans filtre de météo ni de dates menacées : tous.
 */
export function childrenInFilter(project: Project, f: PortfolioFilter): Project[] {
  if (!filtersChildren(f)) return project.children
  return project.children.filter((c) => leaves(c).some((l) => leafFits(l, f)))
}

export const isFiltered =(f: PortfolioFilter) => Boolean(f.orgUnitId || f.themeId || f.typeId || f.weather || f.atRisk || f.overBudget || f.archived)

/**
 * Exercice affiché par le portefeuille : l'année que couvrent le plus de projets (de leur début
 * à leur fin) ; l'année en cours quand il n'y a encore rien.
 */
export function fiscalYear(projects: Pick<Project, 'start_date' | 'end_date'>[], today = new Date()): number {
  const count = new Map<number, number>()
  for (const p of projects) {
    const from = p.start_date ? Number(p.start_date.slice(0, 4)) : null
    const to = p.end_date ? Number(p.end_date.slice(0, 4)) : from
    if (from === null || to === null) continue
    for (let y = from; y <= Math.min(to, from + 10); y++) count.set(y, (count.get(y) ?? 0) + 1)
  }
  let best = today.getFullYear()
  // L'année en cours dès qu'un projet la couvre (rejeu du 18/11 : « Exercice 2027 » le 18/11/2026)
  if (count.get(best)) return best
  let most = 0
  for (const [y, n] of [...count].sort((a, b) => a[0] - b[0])) {
    if (n > most) [best, most] = [y, n]
  }
  return best
}
