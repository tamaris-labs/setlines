import type { Project } from '../api'
import { tr } from './i18n'
import { consolidatedWeather, totalBudget, weightedProgress } from './portfolio'

/**
 * Colonnes de la grille paramétrable des projets (0.4.3), sans interface. Une vue enregistrée
 * nomme des colonnes de cette liste fermée ; une clé inconnue est ignorée. Les montants ne
 * paraissent que si le serveur les donne : un projet sans montant lisible laisse la case vide.
 */
export type Cell = string | number | null

export interface ColumnDef {
  key: string
  label: () => string
  value: (p: Project) => Cell
  numeric?: boolean
}

const WEATHER: Record<string, () => string> = { calm: () => tr('Calme'), swell: () => tr('Houle'), rough: () => tr('Grosse mer') }

export const VIEW_COLUMNS: ColumnDef[] = [
  { key: 'rank', label: () => tr('Rang'), value: (p) => p.rank ?? null, numeric: true },
  // Code lisible (0.8.4) : aucun pour un projet confidentiel
  { key: 'code', label: () => tr('Code'), value: (p) => p.code ?? null },
  { key: 'name', label: () => tr('Projet'), value: (p) => p.name },
  { key: 'manager', label: () => tr('Responsable'), value: (p) => p.manager ?? null },
  { key: 'org_unit', label: () => tr('Direction'), value: (p) => p.portfolio?.org_unit?.name ?? null },
  { key: 'portfolio', label: () => tr('Portefeuille'), value: (p) => p.portfolio?.name ?? null },
  { key: 'theme', label: () => tr('Thème'), value: (p) => p.themes.map((t) => t.name).join(', ') || null },
  { key: 'weather', label: () => tr('Météo'), value: (p) => { const w = consolidatedWeather(p); return w ? WEATHER[w]() : null } },
  { key: 'progress', label: () => tr('Avancement (%)'), value: (p) => weightedProgress(p), numeric: true },
  { key: 'start', label: () => tr('Début'), value: (p) => p.start_date ?? null },
  { key: 'end', label: () => tr('Fin'), value: (p) => p.end_date ?? null },
  { key: 'budget', label: () => tr('Budget prévu (€)'), value: (p) => (p.budget_planned === null || p.budget_planned === undefined ? null : totalBudget(p)), numeric: true },
  { key: 'committed', label: () => tr('Engagé (€)'), value: (p) => p.budget_committed ?? null, numeric: true },
  // Dernière note d'un projet en cours (0.5.2), sur 100 ; proposée avec la notation seulement
  { key: 'score', label: () => tr('Score'), value: (p) => p.score ?? null, numeric: true },
]

/** Colonnes de la liste par défaut : sans vue choisie, la grille habituelle s'affiche */
export const DEFAULT_COLUMNS = ['rank', 'name', 'manager', 'org_unit', 'theme', 'weather', 'progress', 'budget']

export const columnsOf = (keys: readonly string[]): ColumnDef[] => keys.map((k) => VIEW_COLUMNS.find((c) => c.key === k)).filter((c): c is ColumnDef => Boolean(c))

export const isDefaultColumns = (keys: readonly string[] | null | undefined): boolean =>
  !keys || (keys.length === DEFAULT_COLUMNS.length && keys.every((k, i) => k === DEFAULT_COLUMNS[i]))

/** Le tableau affiché, prêt pour l'export Excel : les projets confidentiels gardent leur seul rang */
export function viewTable(projects: Project[], keys: readonly string[]): { columns: string[]; rows: Cell[][] } {
  const cols = columnsOf(keys)
  const rows: Cell[][] = []
  const add = (p: Project) => {
    rows.push(cols.map((c) => (p.masked ? (c.key === 'rank' ? (p.rank ?? null) : c.key === 'name' ? tr('Projet confidentiel') : null) : c.value(p))))
    p.children.forEach(add)
  }
  projects.forEach(add)
  return { columns: cols.map((c) => c.label()), rows }
}
