/**
 * Synthèse de la Vue d'ensemble (#303, #307) : chiffres et frise, sans interface, testés.
 * Les comptes suivent `consolidate` (mêmes projets que la carte) ; une ligne confidentielle masquée
 * compte dans les nombres et les montants, jamais dans la météo ni les risques.
 */
import type { MapProject, Weather } from '../api'
import { consolidate, disclosed } from './indicators'
import { zoneOf } from './risks'
import { monthsShort } from './i18n'

export interface Synthesis {
  count: number
  masked: number
  rough: number
  swell: number
  protectedRisk: number
  /** Projets dont l'engagé dépasse le prévu */
  overBudget: number
  /** Projets à risque ouvert fort ou critique, modéré ; `risksVisible` faux si aucun risque n'est lisible */
  risksHigh: number
  risksModerate: number
  risksVisible: boolean
}

export function synthesis(leaves: MapProject[], _today?: string): Synthesis {
  const open = disclosed(leaves)
  const ind = consolidate(leaves)
  const withRisk = open.filter((p) => p.risk_max != null)
  return {
    count: ind.count,
    masked: leaves.length - open.length,
    rough: open.filter((p) => p.weather === 'rough').length,
    swell: open.filter((p) => p.weather === 'swell').length,
    protectedRisk: ind.protectedRisk,
    overBudget: open.filter((p) => p.budget_planned != null && p.budget_committed != null && p.budget_committed > p.budget_planned).length,
    risksHigh: withRisk.filter((p) => ['high', 'critical'].includes(zoneOf(p.risk_max as number))).length,
    risksModerate: withRisk.filter((p) => zoneOf(p.risk_max as number) === 'moderate').length,
    risksVisible: withRisk.length > 0 || open.some((p) => p.risk_max === 0),
  }
}

export interface TimelineWindow {
  /** Libellés des mois affichés, le premier étant le mois en cours */
  months: string[]
  /** Position d'aujourd'hui dans la fenêtre (0–1) */
  todayAt: number
}

export interface TimelineRow {
  id: string
  code?: string | null
  rank: number | null
  name: string
  masked: boolean
  protectedRisk: boolean
  look: Weather | 'masked'
  progress: number
  /** Position de la barre dans la fenêtre (0–1) ; vide sans dates ou pour une ligne masquée */
  bar: { from: number; to: number } | null
  label: string
  window: TimelineWindow
}

const MONTHS = 14
const ROWS = 10
const day = (iso: string) => Date.UTC(+iso.slice(0, 4), +iso.slice(5, 7) - 1, +iso.slice(8, 10))

/** Fenêtre de la frise : du premier jour du mois en cours, sur quatorze mois. */
export function timelineWindow(today: string): { start: number; end: number; window: TimelineWindow } {
  const y = +today.slice(0, 4)
  const m = +today.slice(5, 7) - 1
  const start = Date.UTC(y, m, 1)
  const end = Date.UTC(y, m + MONTHS, 1)
  const names = monthsShort()
  const months = Array.from({ length: MONTHS }, (_, i) => {
    const month = (m + i) % 12
    const year = y + Math.floor((m + i) / 12)
    return month === 0 || i === 0 ? `${names[month]} ${String(year).slice(2)}` : names[month]
  })
  return { start, end, window: { months, todayAt: (day(today) - start) / (end - start) } }
}

/** Les premiers projets par rang, placés dans la fenêtre ; le passé et l'au-delà sont rognés. */
export function timeline(leaves: MapProject[], today: string, rows = ROWS): TimelineRow[] {
  const { start, end, window } = timelineWindow(today)
  const span = end - start
  const pos = (iso: string) => Math.min(1, Math.max(0, (day(iso) - start) / span))
  return leaves
    .filter((p) => p.status === 'active' || p.masked)
    .sort((a, b) => (a.rank ?? 9999) - (b.rank ?? 9999) || a.name.localeCompare(b.name))
    .slice(0, rows)
    .map((p) => {
      const dated = !p.masked && p.start_date && p.end_date && day(p.end_date) >= start && day(p.start_date) < end
      return {
        id: p.id,
        code: p.code,
        rank: p.rank,
        name: p.name,
        masked: p.masked,
        protectedRisk: !p.masked && p.protected_risk,
        look: p.masked || !p.weather ? 'masked' : p.weather,
        progress: Math.max(0, Math.min(100, p.progress ?? 0)),
        bar: dated ? { from: pos(p.start_date as string), to: pos(p.end_date as string) } : null,
        label: p.start_date && p.end_date ? `${p.start_date} → ${p.end_date}` : '',
        window,
      }
    })
}
