/**
 * Gantt multi-projets (0.4.1, plan § 4, lot 3), sans écran : lignes à dessiner, tranche visible
 * (défilement virtualisé), tracé des liens entre projets, fenêtre de dates. La vue est en lecture :
 * un appui ouvre le Gantt du projet.
 */
import type { MultiItem, MultiPlan, MultiProject } from '../api/planning'
import type { Project } from '../api/projects'
import type { ComboOption } from './combobox'
import { tr } from './i18n'

export interface MultiRow {
  /** Clé unique de la ligne */
  key: string
  kind: 'project' | 'phase' | 'task' | 'milestone'
  id: string
  projectId: string
  /** Code en gris devant le nom (règle des codes courts, 1.2.1) */
  code?: string | null
  name: string
  start: string | null
  end: string | null
  progress: number
  /** Retrait : 0 projet, 1 sous-projet ou phase, 2 tâche d'une phase */
  depth: number
  project?: MultiProject
  /** Jalons dessinés sur la ligne (projet replié, ou phase) */
  milestones: MultiItem[]
  done?: boolean
}

/** Projets dans l'ordre de la vue : chaque programme lu suivi de ses sous-projets lus. */
function ordered(projects: MultiProject[]): [MultiProject, number][] {
  const ids = new Set(projects.map((p) => p.id))
  const kids = new Map<string, MultiProject[]>()
  for (const p of projects) if (p.parent_id && ids.has(p.parent_id)) kids.set(p.parent_id, [...(kids.get(p.parent_id) ?? []), p])
  const out: [MultiProject, number][] = []
  const walk = (p: MultiProject, depth: number) => {
    out.push([p, depth])
    for (const k of kids.get(p.id) ?? []) walk(k, depth + 1)
  }
  for (const p of projects) if (!p.parent_id || !ids.has(p.parent_id)) walk(p, 0)
  return out
}

/** Lignes de la vue : un projet replié tient sur une ligne (sa barre et ses jalons) ; déplié, ses
 *  phases, puis les tâches et jalons de chacune, puis ce qui est hors phase. */
export function multiRows(plan: MultiPlan, expanded: ReadonlySet<string>): MultiRow[] {
  const byProject = new Map<string, MultiItem[]>()
  for (const i of plan.items) byProject.set(i.project_id, [...(byProject.get(i.project_id) ?? []), i])
  const rows: MultiRow[] = []
  for (const [p, depth] of ordered(plan.projects)) {
    const items = byProject.get(p.id) ?? []
    const open = expanded.has(p.id)
    rows.push({
      key: p.id,
      kind: 'project',
      id: p.id,
      projectId: p.id,
      code: p.code,
      name: p.name,
      start: p.start_date,
      end: p.end_date,
      progress: p.progress,
      depth,
      project: p,
      milestones: open ? [] : items.filter((i) => i.kind === 'milestone'),
    })
    if (!open) continue
    const item = (i: MultiItem, d: number): MultiRow => ({
      key: i.id,
      kind: i.kind,
      id: i.id,
      projectId: p.id,
      code: i.code,
      name: i.name,
      start: i.start_date,
      end: i.end_date,
      progress: i.progress,
      depth: d,
      milestones: i.kind === 'milestone' ? [i] : [],
      done: i.done,
    })
    for (const phase of items.filter((i) => i.kind === 'phase')) {
      rows.push(item(phase, depth + 1))
      for (const child of items.filter((i) => i.parent_id === phase.id)) rows.push(item(child, depth + 2))
    }
    const phases = new Set(items.filter((i) => i.kind === 'phase').map((i) => i.id))
    for (const loose of items.filter((i) => i.kind !== 'phase' && !(i.parent_id && phases.has(i.parent_id)))) rows.push(item(loose, depth + 1))
  }
  return rows
}

/** Tranche de lignes à rendre pour un défilement donné, avec une marge de chaque côté. */
export function visibleSlice(count: number, scrollTop: number, viewport: number, rowHeight: number, overscan = 8): [number, number] {
  const first = Math.max(0, Math.floor(scrollTop / rowHeight) - overscan)
  const last = Math.min(count, Math.ceil((scrollTop + viewport) / rowHeight) + overscan)
  return [first, Math.max(first, last)]
}

export interface LinkPath {
  key: string
  /** Ligne et position (%) de la fin du prédécesseur */
  fromRow: number
  fromAt: number
  /** Ligne et position (%) du début du successeur */
  toRow: number
  toAt: number
}

/** Liens fin → début entre projets montrés, d'une ligne de projet à l'autre. Un bout absent (projet
 *  non lu, ou hors de la fenêtre) : pas de lien. */
export function linkPaths(rows: MultiRow[], links: MultiPlan['links'], place: (iso: string, endOfDay?: boolean) => number): LinkPath[] {
  const at = new Map(rows.map((r, i) => [r.kind === 'project' ? r.id : '', i] as const))
  const out: LinkPath[] = []
  for (const l of links) {
    const a = at.get(l.predecessor_id)
    const b = at.get(l.successor_id)
    if (a === undefined || b === undefined) continue
    const from = rows[a]
    const to = rows[b]
    if (!from.end || !to.start) continue
    out.push({ key: `${l.predecessor_id}-${l.successor_id}`, fromRow: a, fromAt: place(from.end, true), toRow: b, toAt: place(to.start) })
  }
  return out
}

const DAY = 86_400_000
const iso = (ms: number) => new Date(ms).toISOString().slice(0, 10)

/** Fenêtre de dates : six mois de part et d'autre d'un jour, décalée de `steps` fois six mois. */
export function windowAround(today: string, steps = 0): { start: string; end: string } {
  const d = new Date(Date.parse(today.slice(0, 10)))
  const center = Date.UTC(d.getUTCFullYear(), d.getUTCMonth() + 6 * steps, 1)
  const c = new Date(center)
  const start = Date.UTC(c.getUTCFullYear(), c.getUTCMonth() - 6, 1)
  const end = Date.UTC(c.getUTCFullYear(), c.getUTCMonth() + 6, 1) - DAY
  return { start: iso(start), end: iso(end) }
}

/** Proposer la vue : trois projets planifiés au moins, liés ou non (décision du 26/11, 0.4.2). */
export function worthMulti(plan: Pick<MultiPlan, 'projects'> | undefined): boolean {
  return Boolean(plan && plan.projects.filter((p) => p.has_plan).length >= 3)
}

/** Noms des projets dont celui-ci attend la fin (liens fin → début), dans l'ordre des liens. */
export function waitsFor(plan: Pick<MultiPlan, 'projects' | 'links'>, id: string): string[] {
  const names = new Map(plan.projects.map((p) => [p.id, p.name]))
  return plan.links.filter((l) => l.successor_id === id).flatMap((l) => names.get(l.predecessor_id) ?? [])
}

/**
 * Périmètre de la vue (0.4.2, lot 7) : « programme:<id> », « portefeuille:<id> », ou vide pour
 * tous les projets lus. Il vient de l'adresse (`#/planning?programme=…`) ou du filtre.
 */
export function scopeFromHash(params: { programme?: string | null; portefeuille?: string | null }): string {
  if (params.programme) return `programme:${params.programme}`
  if (params.portefeuille) return `portefeuille:${params.portefeuille}`
  return ''
}

/** Paramètres de `GET /planning/multi` pour un périmètre. */
export function scopeParams(scope: string): { program_id?: string; portfolio_id?: string } {
  const [kind, id] = scope.split(':')
  if (kind === 'programme' && id) return { program_id: id }
  if (kind === 'portefeuille' && id) return { portfolio_id: id }
  return {}
}

/** Choix du filtre : tous les projets, puis les programmes et les portefeuilles que la personne lit. */
export function scopeOptions(projects: Project[]): ComboOption[] {
  const programmes: ComboOption[] = []
  const portfolios = new Map<string, ComboOption>()
  const walk = (p: Project) => {
    if (p.kind === 'program') programmes.push({ id: `programme:${p.id}`, label: p.name, group: tr('Programmes') })
    if (p.portfolio && !portfolios.has(p.portfolio.id)) portfolios.set(p.portfolio.id, { id: `portefeuille:${p.portfolio.id}`, label: p.portfolio.name, hint: p.portfolio.org_unit?.name, group: tr('Portefeuilles') })
    p.children.forEach(walk)
  }
  projects.forEach(walk)
  const byName = (a: ComboOption, b: ComboOption) => a.label.localeCompare(b.label)
  return [{ id: '', label: tr('Tous les projets') }, ...programmes.sort(byName), ...[...portfolios.values()].sort(byName)]
}
