import { lang, tr } from '../lib/i18n'

// Responsable d'une tâche (P28, 0.1.20) : « Owner » en anglais, « Manager » restant au projet
const taskOwner = lang() === 'en' ? 'Owner' : tr('Responsable')

/**
 * Colonnes du Gantt « tableur » (E1, 0.1.10 ; N17, 0.1.12), sans interface : largeurs par défaut,
 * bornes, largeurs tirées à la main (gardées dans le navigateur) et partage de la largeur avec la
 * frise, qui reste lisible sur un écran de 1366 px.
 */

/** Les six colonnes du tableur, toujours là quand il est ouvert. */
export type BaseKey = 'num' | 'start' | 'end' | 'duration' | 'preds' | 'owner'
/** Colonnes que la personne ajoute pour elle-même (0.4.0), dans le menu des colonnes. */
export type ExtraKey = 'progress' | 'gap' | 'refStart' | 'refEnd' | 'actualStart' | 'actualEnd' | 'remaining' | 'effort' | 'team'
export type SheetKey = BaseKey | ExtraKey

export interface SheetColumn {
  key: SheetKey
  label: string
  /** Libellé complet (en-tête abrégé) */
  title: string
  width: number
  min: number
  max: number
}

export const SHEET_COLUMNS: readonly SheetColumn[] = [
  { key: 'num', label: tr('N°'), title: tr('Numéro de la ligne'), width: 36, min: 30, max: 60 },
  // Une date garde son année et l'icône du calendrier (A11)
  { key: 'start', label: tr('Début'), title: tr('Début'), width: 118, min: 112, max: 180 },
  { key: 'end', label: tr('Fin'), title: tr('Fin'), width: 118, min: 112, max: 180 },
  { key: 'duration', label: tr('Durée'), title: tr('Durée, en jours'), width: 56, min: 50, max: 100 },
  { key: 'preds', label: tr('Préd.'), title: tr('Prédécesseurs : numéros des lignes, séparés par des virgules ; type et décalage en jours ouvrés : FD fin→début (par défaut), DD début→début, FF fin→fin, DF début→fin, ex. 3DD+2j'), width: 76, min: 48, max: 200 },
  { key: 'owner', label: taskOwner, title: taskOwner, width: 140, min: 80, max: 300 },
]

/** Colonnes au choix (0.4.0), dans l'ordre où elles s'ajoutent après les six du tableur. */
export const EXTRA_COLUMNS: readonly (SheetColumn & { key: ExtraKey })[] = [
  { key: 'progress', label: tr('% ach.'), title: tr('% achevé'), width: 64, min: 64, max: 90 },
  { key: 'remaining', label: tr('Reste'), title: tr('Reste à faire, en jours'), width: 60, min: 50, max: 90 },
  { key: 'effort', label: tr('Charge'), title: tr('Charge prévue, en jours/homme'), width: 64, min: 52, max: 100 },
  { key: 'team', label: tr('Équipe'), title: tr('Équipe'), width: 120, min: 80, max: 240 },
  { key: 'gap', label: tr('Écart'), title: tr('Écart de fin à la référence, en jours'), width: 60, min: 50, max: 90 },
  { key: 'refStart', label: tr('Déb. réf.'), title: tr('Début de la référence'), width: 96, min: 88, max: 140 },
  { key: 'refEnd', label: tr('Fin réf.'), title: tr('Fin de la référence'), width: 96, min: 88, max: 140 },
  { key: 'actualStart', label: tr('Déb. réel'), title: tr('Début réel'), width: 118, min: 112, max: 180 },
  { key: 'actualEnd', label: tr('Fin réelle'), title: tr('Fin réelle'), width: 118, min: 112, max: 180 },
]
const ALL_COLUMNS: readonly SheetColumn[] = [...SHEET_COLUMNS, ...EXTRA_COLUMNS]

/** Colonnes qui n'ont de sens qu'avec une référence figée (plan 0.4.0, § 9) */
export const REFERENCE_KEYS: readonly ExtraKey[] = ['gap', 'refStart', 'refEnd', 'actualStart', 'actualEnd']

/**
 * Plafond des colonnes ajoutées selon la largeur du Gantt (pièges, étude du découpage § 8) : six
 * colonnes se serrent déjà à 1 366 px ; au-delà du plafond, les dernières choisies attendent.
 */
export function maxExtra(available: number): number {
  return available < 1200 ? 2 : available < 1500 ? 3 : available < 1800 ? 5 : EXTRA_COLUMNS.length
}

/**
 * Colonnes montrées : les six du tableur, puis celles que la personne a choisies, dans l'ordre du
 * menu, sous le plafond ; sans référence figée, aucune colonne de référence ni de dates réelles.
 */
export function sheetColumns(extra: readonly ExtraKey[], available: number, hasReference: boolean): SheetColumn[] {
  const wanted = EXTRA_COLUMNS.filter((c) => extra.includes(c.key) && (hasReference || !REFERENCE_KEYS.includes(c.key)))
  return [...SHEET_COLUMNS, ...wanted.slice(0, maxExtra(available))]
}

/**
 * Ajoute ou retire une colonne. Les dates réelles remplacent celles de la référence quand on les
 * montre, et inversement (pièges, étude du découpage § 8) : quatre colonnes de dates de plus ne
 * tiendraient pas à côté de la frise.
 */
export function toggleExtra(extra: readonly ExtraKey[], key: ExtraKey): ExtraKey[] {
  if (extra.includes(key)) return extra.filter((k) => k !== key)
  const actual: ExtraKey[] = ['actualStart', 'actualEnd']
  const reference: ExtraKey[] = ['refStart', 'refEnd']
  const replaced = actual.includes(key) ? reference : reference.includes(key) ? actual : []
  return [...extra.filter((k) => !replaced.includes(k)), key]
}

/** Ordre dans lequel les colonnes cèdent de la place à la frise (les dates en dernier). */
const SHRINK_ORDER: readonly SheetKey[] = [...EXTRA_COLUMNS.map((c) => c.key), 'owner', 'preds', 'duration', 'num', 'end', 'start']

/** Part minimale de la largeur visible gardée pour la frise, et son plancher en pixels. */
export const FRISE_SHARE = 0.42
const FRISE_MIN = 320

/** Largeur des noms gardée tant que les colonnes peuvent encore céder de la place. */
export const LABEL_COMFORT = 210

export type Chosen = Partial<Record<SheetKey, number>>

const clamp = (c: SheetColumn, w: number) => Math.round(Math.min(c.max, Math.max(c.min, w)))

/** Largeur bornée d'une colonne tirée à la main. */
export function clampColumn(key: SheetKey, width: number): number {
  return clamp(ALL_COLUMNS.find((c) => c.key === key)!, width)
}

/**
 * Largeurs des colonnes et des noms pour une largeur visible donnée. Une largeur choisie à la main
 * est respectée ; les autres cèdent de la place, noms d'abord (jusqu'à `labelMin`), puis colonnes
 * dans `SHRINK_ORDER`, jusqu'à laisser à la frise `FRISE_SHARE` de l'écran (au moins `FRISE_MIN`).
 */
export function fitSheet(
  available: number,
  label: number,
  chosen: Chosen = {},
  { labelMin = 150, labelChosen = false } = {},
  columns: readonly SheetColumn[] = SHEET_COLUMNS,
): { label: number; widths: Record<SheetKey, number> } {
  const widths = Object.fromEntries(
    columns.map((c) => [c.key, clamp(c, chosen[c.key] ?? c.width)]),
  ) as Record<SheetKey, number>
  const budget = available - Math.max(FRISE_MIN, Math.round(available * FRISE_SHARE))
  const used = () => label + Object.values(widths).reduce((a, b) => a + b, 0)
  let over = used() - budget
  const shrinkLabel = (floor: number) => {
    if (over <= 0 || labelChosen || label <= floor) return
    const give = Math.min(over, label - floor)
    label -= give
    over -= give
  }
  // Les noms gardent de quoi se lire (contrôle de la 0.1.12 : « Pose d », « Levée des réser » à
  // 1366 px) : ils cèdent jusqu'à `LABEL_COMFORT`, puis les colonnes, puis eux de nouveau
  shrinkLabel(Math.max(labelMin, LABEL_COMFORT))
  for (const key of SHRINK_ORDER) {
    if (over <= 0) break
    const c = columns.find((x) => x.key === key)
    if (!c || chosen[key] !== undefined) continue
    const give = Math.min(over, widths[key] - c.min)
    widths[key] -= give
    over -= give
  }
  shrinkLabel(labelMin)
  return { label: Math.round(label), widths }
}

const KEY = 'setline.gantt.sheetColumns'

/** Largeurs choisies par ce navigateur (vide si le stockage est indisponible ou invalide). */
export function readChosen(storage: Pick<Storage, 'getItem'> | undefined = safeStorage()): Chosen {
  try {
    const raw = JSON.parse(storage?.getItem(KEY) ?? '{}') as Record<string, unknown>
    const out: Chosen = {}
    for (const c of ALL_COLUMNS) {
      const v = Number(raw[c.key])
      if (raw[c.key] !== undefined && Number.isFinite(v)) out[c.key] = clamp(c, v)
    }
    return out
  } catch {
    return {}
  }
}

export function storeChosen(chosen: Chosen, storage: Pick<Storage, 'setItem' | 'removeItem'> | undefined = safeStorage()): void {
  try {
    if (Object.keys(chosen).length === 0) storage?.removeItem(KEY)
    else storage?.setItem(KEY, JSON.stringify(chosen))
  } catch {
    // Navigation privée, stockage bloqué : les largeurs valent pour la page seulement
  }
}

function safeStorage(): Storage | undefined {
  try {
    return typeof localStorage === 'undefined' ? undefined : localStorage
  } catch {
    return undefined
  }
}

/** Sous cette largeur, la colonne Responsable abrège les noms (audit 0.1.18, P28 : « Julie Be »). */
export const OWNER_SHORT_BELOW = 124

/** « Julie Bernard » → « Julie B. » ; un nom d'un seul mot reste entier. */
export function shortName(name: string): string {
  const parts = name.trim().split(/\s+/)
  if (parts.length < 2) return name.trim()
  return `${parts[0]} ${parts.slice(1).map((p) => `${p[0]}.`).join(' ')}`
}

const EXTRA_KEY = 'setline.gantt.sheetExtra'

/** Colonnes ajoutées par la personne (0.4.0), gardées dans son navigateur comme les largeurs. */
export function readExtra(storage: Pick<Storage, 'getItem'> | undefined = safeStorage()): ExtraKey[] {
  try {
    const raw = JSON.parse(storage?.getItem(EXTRA_KEY) ?? '[]') as unknown
    const known = new Set<string>(EXTRA_COLUMNS.map((c) => c.key))
    return Array.isArray(raw) ? (raw.filter((k) => typeof k === 'string' && known.has(k)) as ExtraKey[]) : []
  } catch {
    return []
  }
}

export function storeExtra(extra: readonly ExtraKey[], storage: Pick<Storage, 'setItem' | 'removeItem'> | undefined = safeStorage()): void {
  try {
    if (!extra.length) storage?.removeItem(EXTRA_KEY)
    else storage?.setItem(EXTRA_KEY, JSON.stringify(extra))
  } catch {
    // Stockage indisponible : le choix vaut pour la page seulement
  }
}
