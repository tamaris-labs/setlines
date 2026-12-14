import type { CrossRisk, PortfolioRisk, Risk, RiskCategory, RiskCell, RiskState, RiskStrategy, RiskZone } from '../api'
import { tr } from './i18n'

/**
 * Risques (rc.7, lots R1 et R3, étude docs/etudes/risques.md). Logique sans interface :
 * échelle 4 × 4, zones, filtres de la matrice et déplacements au clavier. Mêmes règles que
 * l'API (`backend/app/risks/risk_matrix.py`) : la criticité est probabilité × impact.
 */
export const SCALE = 4
export const LEVELS = [1, 2, 3, 4] as const

export const criticality = (probability: number, impact: number) => probability * impact

export function zoneOf(value: number): RiskZone {
  if (value >= 12) return 'critical'
  if (value >= 9) return 'high'
  if (value >= 4) return 'moderate'
  return 'low'
}

export const ZONES: RiskZone[] = ['low', 'moderate', 'high', 'critical']
/** Le mot écrit à côté de la couleur : jamais la couleur seule */
export const zoneLabel: Record<RiskZone, string> = { low: tr('Faible'), moderate: tr('Modérée'), high: tr('Forte'), critical: tr('Critique') }
export const zoneRange: Record<RiskZone, string> = { low: tr('{a} à {b}', { a: 1, b: 3 }), moderate: tr('{a} à {b}', { a: 4, b: 8 }), high: tr('{a} à {b}', { a: 9, b: 11 }), critical: tr('{a} à {b}', { a: 12, b: 16 }) }
/** Teinte de l'état de la mer : calme, houle, grosse mer (la critique, plus appuyée) */
const zoneTone: Record<RiskZone, 'calm' | 'swell' | 'rough'> = { low: 'calm', moderate: 'swell', high: 'rough', critical: 'rough' }

export const probabilityLabel: Record<number, string> = { 1: tr('Peu probable'), 2: tr('Possible'), 3: tr('Probable'), 4: tr('Très probable') }
export const impactLabel: Record<number, string> = { 1: tr('Limité'), 2: tr('Sensible'), 3: tr('Important'), 4: tr('Majeur') }

export const categoryLabel: Record<RiskCategory, string> = {
  planning: tr('Planning'),
  budget: tr('Budget'),
  technical: tr('Technique'),
  vendor: tr('Prestataire'),
  legal: tr('Juridique'),
  security: tr('Sécurité'),
  organisation: tr('Organisation'),
}
export const strategyLabel: Record<RiskStrategy, string> = { reduce: tr('Réduire le risque'), avoid: tr('Éviter'), transfer: tr('Transférer'), accept: tr('Accepter') }
export const stateLabel: Record<RiskState, string> = {
  identified: tr('Identifié'),
  treating: tr('En traitement'),
  controlled: tr('Maîtrisé'),
  occurred: tr('Survenu'),
}

/**
 * À compléter (P2, 0.6.5, § 12.35) : un risque ouvert dont la stratégie est encore « À décider »,
 * ou dont l'action n'a pas d'échéance (sauf risque accepté, qui n'appelle pas d'action).
 */
export function riskGaps(r: Pick<Risk, 'closed' | 'state' | 'strategy' | 'due_date'>): string[] {
  if (r.closed || r.state === 'controlled' || r.state === 'occurred') return []
  const gaps: string[] = []
  if (!r.strategy) gaps.push('Stratégie')
  if (r.strategy !== 'accept' && !r.due_date) gaps.push('Échéance')
  return gaps
}

export const place = (p: number, i: number) => `P${p} × I${i}`

/** « Probable × Important : criticité 9, forte » */
export function placeSentence(p: number, i: number): string {
  const c = criticality(p, i)
  return tr('{probabilityLabel} × {impactLabel} : criticité {c}, {toLowerCase}', { probabilityLabel: probabilityLabel[p], impactLabel: impactLabel[i], c, toLowerCase: zoneLabel[zoneOf(c)].toLowerCase() })
}

export interface Cell {
  probability: number
  impact: number
}

/** Les seize cases, de haut en bas (probabilité 4 → 1) et de gauche à droite (impact 1 → 4). */
export function grid(): Cell[] {
  const out: Cell[] = []
  for (let p = SCALE; p >= 1; p--) for (let i = 1; i <= SCALE; i++) out.push({ probability: p, impact: i })
  return out
}

export const sameCell = (a: Cell | null, b: Cell) => Boolean(a && a.probability === b.probability && a.impact === b.impact)

/** Déplacement au clavier : ↑ plus probable, → plus d'impact ; bloqué au bord de la grille. */
export function moved(cell: Cell, key: string): Cell | null {
  const clamp = (v: number) => Math.max(1, Math.min(SCALE, v))
  const delta: Record<string, [number, number]> = { ArrowUp: [1, 0], ArrowDown: [-1, 0], ArrowRight: [0, 1], ArrowLeft: [0, -1] }
  const d = delta[key]
  if (!d) return null
  const next = { probability: clamp(cell.probability + d[0]), impact: clamp(cell.impact + d[1]) }
  return sameCell(cell, next) ? null : next
}

export interface RiskFilter {
  cell: Cell | null
  zone: RiskZone | null
  category: RiskCategory | null
  closed: boolean
}
export const NO_FILTER: RiskFilter = { cell: null, zone: null, category: null, closed: false }

/** Liste filtrée : ouverts d'abord (sauf demande), puis par criticité décroissante. */
export function filtered(risks: Risk[], f: RiskFilter): Risk[] {
  return risks
    .filter((r) => f.closed || !r.closed)
    .filter((r) => !f.cell || sameCell(f.cell, r))
    .filter((r) => !f.zone || r.zone === f.zone)
    .filter((r) => !f.category || r.category === f.category)
    .sort((a, b) => Number(a.closed) - Number(b.closed) || b.criticality - a.criticality || a.label.localeCompare(b.label, 'fr'))
}

/** Risques ouverts par case (la matrice du projet ne compte que les ouverts). */
export function countsByCell(risks: Risk[], category: RiskCategory | null = null): Map<string, Risk[]> {
  const out = new Map<string, Risk[]>()
  for (const r of risks) {
    if (r.closed || (category && r.category !== category)) continue
    const key = place(r.probability, r.impact)
    out.set(key, [...(out.get(key) ?? []), r])
  }
  return out
}

/** Compteurs par zone : la matrice résumée du téléphone. */
export function countsByZone(items: { zone: RiskZone; count?: number }[]): Record<RiskZone, number> {
  const out: Record<RiskZone, number> = { low: 0, moderate: 0, high: 0, critical: 0 }
  for (const x of items) out[x.zone] += x.count ?? 1
  return out
}

/** Échéance d'action passée, pour un risque encore ouvert. */
export const actionOverdue = (r: Pick<Risk, 'closed' | 'due_date'>, today: string) => !r.closed && Boolean(r.due_date && r.due_date < today)

/** « À traiter » : risques critiques ouverts, et ceux dont l'échéance d'action est passée. */
export function risksToHandle(risks: Risk[], today: string): { risk: Risk; why: 'critical' | 'overdue' }[] {
  return risks
    .filter((r) => !r.closed && (r.zone === 'critical' || actionOverdue(r, today)))
    .sort((a, b) => b.criticality - a.criticality)
    .map((risk) => ({ risk, why: risk.zone === 'critical' ? 'critical' : 'overdue' }))
}

/** Résiduel saisi et différent du brut : la flèche brut → résiduel a un sens. */
export const hasResidual = (r: Risk) => r.residual_probability !== null && r.residual_impact !== null

/** Portefeuille : les risques listés d'une case (ceux d'un projet confidentiel ne le sont pas). */
export function inCell(risks: PortfolioRisk[], cell: Cell | null): PortfolioRisk[] {
  return cell ? risks.filter((r) => sameCell(cell, r)) : risks
}

export function cellAt(cells: RiskCell[], cell: Cell): RiskCell | undefined {
  return cells.find((c) => sameCell(cell, c))
}

/** Teinte Spot : pire criticité ouverte ; neutre si les risques ne sont pas visibles. */
export function riskTone(max: number | null): 'calm' | 'swell' | 'rough' | 'neutral' {
  if (max === null) return 'neutral'
  return zoneTone[zoneOf(Math.max(1, max))]
}

/**
 * Spot (rc.12) : les risques transverses qui concernent le niveau affiché. À la racine, tous ceux
 * que la personne voit ; plus bas, ceux d'un portefeuille de ses projets ou d'une direction qui
 * les contient (la direction du projet ou une direction au-dessus). Du plus critique au moins.
 */
export function crossRisksFor(
  risks: CrossRisk[],
  leaves: { portfolio_id: string | null; org_unit_id: string | null }[],
  units: { id: string; parent_id: string | null }[],
  root: boolean,
): CrossRisk[] {
  const open = risks.filter((r) => !r.closed)
  const sorted = (list: CrossRisk[]) => [...list].sort((a, b) => b.criticality - a.criticality || a.label.localeCompare(b.label, 'fr'))
  if (root) return sorted(open)
  const parent = new Map(units.map((u) => [u.id, u.parent_id]))
  const portfolios = new Set(leaves.map((l) => l.portfolio_id).filter(Boolean))
  const above = new Set<string>()
  for (const l of leaves) {
    let id = l.org_unit_id
    while (id && !above.has(id)) {
      above.add(id)
      id = parent.get(id) ?? null
    }
  }
  return sorted(open.filter((r) => (r.scope === 'portfolio' ? portfolios.has(r.target_id) : above.has(r.target_id))))
}
