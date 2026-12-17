/**
 * Plan pluriannuel : échelle qui s'élargit avec l'éloignement, rangement des projets en
 * étages et en axes, budget par exercice. Module pur : il reçoit la vue de l'API, il rend des
 * colonnes et des lignes ; l'écran et les exports dessinent à partir de lui.
 */
import { consolidatedWeather } from './portfolio'
import type { PlanConfidence, PlanThen, PlanTier, PlanView, Preproject, Project, Weather } from '../api'
import { lang, locale, tr } from './i18n'
import { euros } from './format'
import { formatCode } from './codes'

/** Trimestre et semestre (rc.21) : T1 et S1 en français, Q1 et H1 en anglais. */
const quarterLetter = () => (lang() === 'en' ? 'Q' : 'T')
const halfLetter = () => (lang() === 'en' ? 'H' : 'S')

export type Grain = 'year' | 'semester' | 'quarter'

export interface Column {
  key: string
  label: string
  year: number
  grain: Grain
  start: string
  /** Fin exclue */
  end: string
  /** Au-delà de N+1 : la planification y est indicative */
  far: boolean
  past: boolean
}

const iso = (y: number, m: number) => `${y}-${String(m).padStart(2, '0')}-01`
const year = (d: string) => Number(d.slice(0, 4))
const ms = (d: string) => Date.parse(`${d.slice(0, 10)}T00:00:00Z`)

/** Grain d'une année : trimestres pour l'année en cours et la suivante, puis semestres, puis années. */
function grainOf(y: number, today: string): Grain {
  const t = year(today)
  if (y < t) return 'year'
  if (y <= t + 1) return 'quarter'
  if (y === t + 2) return 'semester'
  return 'year'
}

export function columns(planStart: string, planEnd: string, today: string): Column[] {
  const t = year(today)
  const out: Column[] = []
  for (let y = year(planStart); y <= year(planEnd); y++) {
    const grain = grainOf(y, today)
    const base = { year: y, grain, far: y >= t + 2, past: y < t }
    if (grain === 'quarter')
      for (let q = 0; q < 4; q++)
        out.push({ ...base, key: `${y}-T${q + 1}`, label: `${quarterLetter()}${q + 1} ${y}`, start: iso(y, q * 3 + 1), end: q === 3 ? iso(y + 1, 1) : iso(y, q * 3 + 4) })
    else if (grain === 'semester')
      for (let s = 0; s < 2; s++)
        out.push({ ...base, key: `${y}-S${s + 1}`, label: `${halfLetter()}${s + 1} ${y}`, start: iso(y, s * 6 + 1), end: s === 1 ? iso(y + 1, 1) : iso(y, 7) })
    else out.push({ ...base, key: `${y}`, label: `${y}`, start: iso(y, 1), end: iso(y + 1, 1) })
  }
  return out
}

/**
 * Feuille de route glissante (E5, 0.3.0) : 12 ou 18 mois à partir du trimestre en cours, par
 * trimestre, au lieu de la période du plan ; elle avance d'elle-même avec la date du jour.
 */
export function rollingColumns(today: string, months: 12 | 18): Column[] {
  const t = year(today)
  let y = t
  let q = Math.floor((Number(today.slice(5, 7)) - 1) / 3)
  const out: Column[] = []
  for (let i = 0; i < months / 3; i++) {
    out.push({ key: `${y}-T${q + 1}`, label: `${quarterLetter()}${q + 1} ${y}`, year: y, grain: 'quarter', start: iso(y, q * 3 + 1), end: q === 3 ? iso(y + 1, 1) : iso(y, q * 3 + 4), far: y >= t + 2, past: false })
    q += 1
    if (q === 4) {
      q = 0
      y += 1
    }
  }
  return out
}

/** Position d'une date en unités de colonne (chaque colonne vaut 1, quel que soit son grain). */
export function position(date: string, cols: Column[]): number {
  if (!cols.length) return 0
  const t = ms(date)
  if (t <= ms(cols[0].start)) return 0
  for (let i = 0; i < cols.length; i++) {
    const a = ms(cols[i].start)
    const b = ms(cols[i].end)
    if (t < b) return i + (t - a) / (b - a)
  }
  return cols.length
}

/** Barre d'une période : début et largeur en unités de colonne ; vide si hors du plan. */
export function span(start: string, end: string, cols: Column[]): { from: number; width: number } | null {
  if (!cols.length || ms(end) < ms(cols[0].start) || ms(start) >= ms(cols[cols.length - 1].end)) return null
  const from = position(start, cols)
  const to = position(end, cols)
  return { from, width: Math.max(to - from, 0.15) }
}

/** Années et leurs colonnes, pour l'en-tête et le budget par exercice. */
export function yearSpans(cols: Column[]): { year: number; from: number; to: number; far: boolean }[] {
  const out: { year: number; from: number; to: number; far: boolean }[] = []
  cols.forEach((c, i) => {
    const last = out[out.length - 1]
    if (last && last.year === c.year) last.to = i + 1
    else out.push({ year: c.year, from: i, to: i + 1, far: c.far })
  })
  return out
}

/** Une date dite avec la précision qu'on peut honnêtement lui donner. */
export function approxDate(date: string, today: string): string {
  const y = year(date)
  const m = Number(date.slice(5, 7))
  const grain = grainOf(y, today)
  if (grain === 'quarter') return `${quarterLetter()}${Math.floor((m - 1) / 3) + 1} ${y}`
  if (grain === 'semester') return `${halfLetter()}${m <= 6 ? 1 : 2} ${y}`
  return y > year(today) ? tr('vers {y}', { y }) : `${y}`
}

export function addMonths(date: string, months: number): string {
  const y = year(date)
  const m = Number(date.slice(5, 7)) - 1 + months
  return iso(y + Math.floor(m / 12), (m % 12) + 1)
}

/** Montant court : « 450 k€ », « 1,2 M€ ». */
export function shortAmount(v: number): string {
  // Même écriture que le reste de l'application (« €1.6M » en anglais, 0.1.13)
  // Un chiffre après la virgule au-delà du million (« 1,3 M€ »), comme l'échelle du plan
  if (Math.abs(v) >= 1_000_000) return euros(Math.round(v / 100_000) * 100_000)
  if (Math.abs(v) >= 1_000) return euros(v)
  return `${Math.round(v).toLocaleString(locale())} €`
}

// --- Rangement ---

export type SectionKey = PlanTier | 'outside' | 'preprojects'
export type GroupBy = 'theme' | 'portfolio'

export interface PlanRow {
  id: string
  /** Code « P-12 » d'un projet ; aucun pour un projet masqué ni un préprojet (son code est dans le nom) */
  code?: string | null
  name: string
  kind: 'project' | 'preproject'
  href: string | null
  start: string | null
  end: string | null
  confidence: PlanConfidence
  weather: Weather | null
  masked: boolean
  atRisk: boolean
  manager: string | null
  status: string
  /** Budget par exercice ; vide si la personne ne voit pas les montants */
  budget: Record<number, number> | null
  /** Budget total connu (prévu, ou estimation d'un préprojet) */
  total: number | null
  /** État à la date de comparaison (bilan) ; vide sans comparaison ou si le projet n'existait pas */
  then?: PlanThen | null
  progress?: number | null
  children: PlanRow[]
}

export interface Group {
  name: string
  /** Code du portefeuille (PF-3, 1.2.1), quand les projets se rangent par portefeuille */
  code?: string | null
  rows: PlanRow[]
}

export interface Section {
  key: SectionKey
  groups: Group[]
  totals: Record<number, number> | null
}

export const sectionLabel = (key: SectionKey, sector: 'public' | 'private'): string =>
  ({
    flagship: sector === 'private' ? tr('Projets stratégiques') : tr('Projets phares du mandat'),
    structural: sector === 'private' ? tr('Transformation interne') : tr('Projets internes et structurants'),
    outside: tr('Hors plan'),
    preprojects: tr('Préprojets envisagés'),
  })[key]

export const sectionMeaning = (key: SectionKey, sector: 'public' | 'private'): string =>
  ({
    flagship: sector === 'private' ? tr('Ce que voient les clients et le marché.') : tr('Ce que voient les habitants : les engagements du mandat.'),
    structural: tr('Systèmes, bâtiments, organisation : ce qui rend les autres possibles.'),
    outside: tr('Projets que personne n’a encore placés dans le plan.'),
    preprojects: tr('Demandes ouvertes, placées d’après leur date souhaitée et leur durée estimée.'),
  })[key]

function sumYears(items: (Record<number, number> | null)[]): Record<number, number> | null {
  if (items.some((b) => b === null)) return null
  const out: Record<number, number> = {}
  for (const b of items) for (const [y, v] of Object.entries(b ?? {})) out[Number(y)] = (out[Number(y)] ?? 0) + v
  return out
}

function projectRow(p: Project, view: PlanView): PlanRow {
  const detail = view.details[p.id]
  const children = p.children.map((c) => projectRow(c, view))
  let budget: Record<number, number> | null = detail?.budget_by_year
    ? Object.fromEntries(Object.entries(detail.budget_by_year).map(([y, v]) => [Number(y), v]))
    : null
  // Un programme sans lignes propres : la somme de ses sous-projets, sans ceux en préparation
  // quand il est lancé, comme son budget consolidé (0.2.1, C3 : 951 k€ contre 1 114 k€ par exercice)
  const summed = p.status === 'draft' ? children : children.filter((c) => c.status !== 'draft')
  if (budget && !Object.keys(budget).length && children.length) budget = sumYears(summed.map((c) => c.budget)) ?? budget
  return {
    id: p.id,
    code: p.code,
    name: p.name,
    kind: 'project',
    href: p.masked ? null : `#/projets/${p.id}`,
    start: p.start_date,
    end: p.end_date,
    confidence: detail?.confidence ?? 'planned',
    // Un programme prend la météo consolidée de ses sous-projets, comme dans le portefeuille
    weather: p.children.length ? consolidatedWeather(p) : p.weather,
    masked: p.masked,
    atRisk: p.protected_milestone_at_risk,
    manager: p.manager,
    status: p.status,
    budget,
    total: p.budget_planned,
    // Sans comparaison choisie, aucun projet n'est « nouveau » (audit formateur, F4)
    then: view.compare_at ? (detail?.then ?? null) : undefined,
    progress: p.progress,
    children,
  }
}

function preprojectRow(r: Preproject): PlanRow {
  const end = r.start ? addMonths(r.start, r.months ?? 12) : null
  return {
    id: r.id,
    name: `${formatCode('request', r.number)} · ${r.title}`,
    kind: 'preproject',
    href: `#/demandes/${r.id}`,
    start: r.start,
    end,
    confidence: 'envisaged',
    weather: null,
    masked: false,
    atRisk: false,
    manager: null,
    status: r.status,
    budget: null,
    total: r.estimate_budget,
    children: [],
  }
}

const groupName = (p: { themes?: { name: string; is_primary: boolean }[]; portfolio?: { name: string } | null }, by: GroupBy) =>
  by === 'portfolio' ? (p.portfolio?.name ?? tr('Sans portefeuille')) : ((p.themes ?? []).find((t) => t.is_primary)?.name ?? p.themes?.[0]?.name ?? tr('Sans axe'))

function grouped<T>(items: T[], name: (t: T) => string, row: (t: T) => PlanRow, code?: (t: T) => string | null | undefined): Group[] {
  const map = new Map<string, PlanRow[]>()
  const codes = new Map<string, string | null | undefined>()
  for (const item of items) {
    const n = name(item)
    map.set(n, [...(map.get(n) ?? []), row(item)])
    if (code) codes.set(n, code(item))
  }
  return [...map.entries()]
    .sort(([a], [b]) => (a.startsWith('Sans ') ? 1 : b.startsWith('Sans ') ? -1 : a.localeCompare(b, 'fr')))
    .map(([name, rows]) => ({ name, code: codes.get(name), rows: rows.sort((x, y) => (x.start ?? '9999').localeCompare(y.start ?? '9999')) }))
}

/** Les étages du plan : phares, structurants, puis (au choix) hors plan et préprojets. */
export function sections(view: PlanView, opts: { groupBy: GroupBy; outside: boolean; preprojects: boolean }): Section[] {
  // Un projet hors plan dont un sous-projet est placé : le sous-projet remonte dans son étage
  const placed: Record<string, Project[]> = { flagship: [], structural: [], outside: [] }
  const visit = (p: Project) => {
    if (p.plan_tier) placed[p.plan_tier].push(p)
    else if (p.children.some((c) => c.plan_tier || c.children.length)) {
      const before = placed.flagship.length + placed.structural.length
      const outside = placed.outside.length
      p.children.forEach(visit)
      // Rien de placé dans la branche : elle entre une fois, par sa racine, sans ses sous-programmes
      // déjà ajoutés (P → S → F doublait le total de la section, revue externe B du 15/12)
      if (placed.flagship.length + placed.structural.length === before) {
        placed.outside.length = outside
        placed.outside.push(p)
      }
    } else placed.outside.push(p)
  }
  view.projects.forEach(visit)

  const out: Section[] = []
  const keys: PlanTier[] = ['flagship', 'structural']
  for (const key of [...keys, ...(opts.outside ? (['outside'] as const) : [])]) {
    const groups = grouped(placed[key], (p) => groupName(p, opts.groupBy), (p) => projectRow(p, view), (p) => (opts.groupBy === 'portfolio' ? p.portfolio?.code : null))
    // Un projet en préparation garde sa ligne mais n'entre dans aucun total (règle D-22 ; 0.2.1, C3)
    if (groups.length) out.push({ key, groups, totals: sumYears(groups.flatMap((g) => g.rows.filter((r) => r.status !== 'draft').map((r) => r.budget))) })
  }
  if (opts.preprojects) {
    const dated = view.preprojects.filter((r) => r.start)
    const groups = grouped(
      dated,
      (r) => (opts.groupBy === 'portfolio' ? (r.portfolio?.name ?? tr('Sans portefeuille')) : (r.theme?.name ?? tr('Sans axe'))),
      preprojectRow,
    )
    if (groups.length) out.push({ key: 'preprojects', groups, totals: null })
  }
  return out
}

/** Budget du plan, exercice par exercice, sur les étages placés (phares et structurants). */
export function planTotals(list: Section[], confidential?: PlanView['confidential']): Record<number, number> | null {
  // Les projets confidentiels du plan comptent dans le total, sans jamais former une ligne
  return sumYears([...list.filter((s) => s.key === 'flagship' || s.key === 'structural').map((s) => s.totals), confidential?.budget_by_year ?? {}])
}

/**
 * Confiance de planification d'une ligne du plan, calculée : rien à voir avec l'engagé financier
 * (commandes). « Acté » plutôt qu'« Engagé » : le projet a un planning détaillé et figure dans le
 * dernier arbitrage validé (audit du 30 octobre). La valeur stockée reste `committed`.
 */
export const confidenceDefinition: Record<PlanConfidence, string> = {
  committed: tr('planning détaillé et projet dans le dernier arbitrage validé'),
  planned: tr('dates posées, sans planning détaillé validé'),
  envisaged: tr('préprojet, ou projet sans dates'),
}

export const confidenceLabel: Record<PlanConfidence, string> = {
  committed: tr('Acté'),
  planned: tr('Planifié'),
  envisaged: tr('Envisagé'),
}

/** Part de l'enveloppe ventilée par exercice. Une enveloppe n'est jamais répartie à la place
 *  du responsable : on dit ce qui manque (FUN-006). */
export interface Coverage {
  ventilated: number
  envelope: number
  /** Lignes dont l'enveloppe dépasse la somme ventilée */
  missing: { id: string; code?: string | null; name: string; ventilated: number; envelope: number }[]
}

const yearSum = (b: Record<number, number> | null) => Object.values(b ?? {}).reduce((s, v) => s + v, 0)

export function planCoverage(list: Section[], confidential?: PlanView['confidential']): Coverage | null {
  const rows = list.filter((s) => s.key === 'flagship' || s.key === 'structural').flatMap((s) => s.groups.flatMap((g) => g.rows)).filter((r) => r.status !== 'draft')
  if (rows.some((r) => r.budget === null)) return null
  const missing = rows
    .map((r) => ({ id: r.id, code: r.code, name: r.name, ventilated: yearSum(r.budget), envelope: r.total ?? 0 }))
    .filter((r) => r.envelope - r.ventilated > 1)
  return {
    ventilated: rows.reduce((s, r) => s + yearSum(r.budget), 0) + yearSum(confidential?.budget_by_year ?? null),
    envelope: rows.reduce((s, r) => s + Math.max(r.total ?? 0, yearSum(r.budget)), 0) + Math.max(confidential?.budget_planned ?? 0, yearSum(confidential?.budget_by_year ?? null)),
    missing,
  }
}

export interface Review {
  /** Projets présents aux deux dates */
  compared: number
  /** Projets dont la fin a reculé de plus de sept jours, et le recul moyen en semaines (au
   *  dixième) ; `weeks`, arrondi pour l'affichage seulement */
  slipped: { id: string; name: string; weeks: number }[]
  meanSlip: number
  /** Projets arrivés depuis (absents à la date de comparaison) */
  added: number
  /** Avancement moyen gagné, en points */
  progressGain: number
  /** Évolution du budget prévu, sur les feuilles seulement ; vide si les montants ne sont pas
   *  visibles */
  budgetDelta: number | null
}

const daysBetween = (a: string, b: string) => Math.round((Date.parse(b) - Date.parse(a)) / 864e5)

/** Bilan à une date passée (lot CN) : glissements, avancement gagné, budget, nouveaux projets. */
export function review(list: Section[]): Review {
  const rows: PlanRow[] = []
  const walk = (items: PlanRow[]) =>
    items.forEach((r) => {
      if (r.kind === 'project' && !r.masked) rows.push(r)
      walk(r.children)
    })
  for (const s of list) for (const g of s.groups) walk(g.rows)
  const both = rows.filter((r) => r.then)
  // Glissement compté en jours, plus de sept (B15, revue externe B) ; arrondi à l'affichage
  const late = both
    .map((r) => ({ r, days: r.end && r.then?.end_date ? daysBetween(r.then.end_date, r.end) : 0 }))
    .filter((x) => x.days > 7)
    .sort((a, b) => b.days - a.days)
  const slipped = late.map(({ r, days }) => ({ id: r.id, name: r.name, weeks: Math.round(days / 7) }))
  const gain = both.length ? both.reduce((sum, r) => sum + ((r.progress ?? 0) - (r.then?.progress ?? 0)), 0) / both.length : 0
  // Budget sur les feuilles seulement : la photo d'un programme vaut sa colonne propre, son
  // budget courant est consolidé ; additionner les deux comptait chaque hausse deux fois (B14)
  const leaves = both.filter((r) => !r.children.length)
  const amounts = leaves.every((r) => r.then?.budget_planned !== null && r.total !== null)
  return {
    compared: both.length,
    slipped,
    meanSlip: late.length ? Math.round((10 * late.reduce((a, b) => a + b.days, 0)) / late.length / 7) / 10 : 0,
    added: rows.length - both.length,
    progressGain: Math.round(gain),
    budgetDelta: amounts && leaves.length ? leaves.reduce((sum, r) => sum + ((r.total ?? 0) - (r.then?.budget_planned ?? 0)), 0) : null,
  }
}

/**
 * Revue de fin de cycle (0.8.2, entreprise) et bilan de mi-mandat (public) : le plan comparé à
 * la première photo hebdomadaire du cycle, ou à la plus ancienne s'il n'y en a pas depuis.
 */
export function cycleStart(dates: string[], planStart: string, today: string): string | null {
  const past = dates.filter((d) => d < today).sort()
  return past.find((d) => d >= planStart) ?? past[0] ?? null
}

export const cycleReviewLabel = (sector: 'public' | 'private') => (sector === 'private' ? tr('Revue de fin de cycle') : tr('Bilan de mi-mandat'))

/** Le bilan en une phrase, pour l'en-tête du PDF du plan. */
export function reviewSentence(r: Review, label: string, since: string): string {
  const [y, m, d] = since.split('-')
  const parts = [
    tr('{compared} projets suivis', { compared: r.compared }) + (r.added ? tr(', {added} arrivés depuis', { added: r.added }) : ''),
    tr('avancement moyen {v}{gain} pts', { v: r.progressGain >= 0 ? '+' : '', gain: r.progressGain }),
  ]
  if (r.slipped.length === 1) parts.push(tr('1 fin repoussée (+{meanSlip} sem.)', { meanSlip: r.meanSlip }))
  else if (r.slipped.length) parts.push(tr('{n} fins repoussées (en moyenne +{meanSlip} sem.)', { n: r.slipped.length, meanSlip: r.meanSlip }))
  if (r.budgetDelta !== null && Math.abs(r.budgetDelta) >= 1) parts.push(tr('budget prévu {v}{amount}', { v: r.budgetDelta > 0 ? '+' : '−', amount: shortAmount(Math.abs(r.budgetDelta)) }))
  return tr('{label} depuis le {day} : {parts}', { label, day: `${d}/${m}/${y}`, parts: parts.join(' · ') })
}

/** Position (0 à 1) d'une date sur la frise ; null hors de la frise. */
export function datePosition(d: string, cols: Column[]): number | null {
  if (!cols.length) return null
  const s = span(d, d, cols)
  if (!s) return null
  return s.from / cols.length
}
