/**
 * Règle unique de comptage du portefeuille (décision D-22, #302), jumelle de
 * `backend/app/portfolio/portfolio_count.py` : les projets en cours (lancés ou suspendus), hors programmes,
 * confidentiels compris. Le reste est dit à côté du chiffre, jamais caché.
 */
import { tr } from './i18n'

const IN_PROGRESS = new Set(['active', 'suspended'])

export const inProgress = (p: { status?: string | null }) => IN_PROGRESS.has(p.status ?? 'active')

export interface Aside {
  masked?: number
  /** Projets en cours que ne lit pas qui lit toute l'organisation : total partiel (P5) */
  hidden?: number
  preparing?: number
  closed?: number
}

/** « dont 1 confidentiel · et 1 en préparation, 1 terminé » : ce que le chiffre laisse de côté. */
export function asideText({ masked = 0, hidden = 0, preparing = 0, closed = 0 }: Aside): string {
  const parts: string[] = []
  if (hidden) parts.push(tr(hidden > 1 ? 'total partiel : {n} projets que vous ne lisez pas' : 'total partiel : {n} projet que vous ne lisez pas', { n: hidden }))
  if (masked) parts.push(tr(masked > 1 ? 'dont {n} confidentiels' : 'dont {n} confidentiel', { n: masked }))
  const left: string[] = []
  if (preparing) left.push(tr('{n} en préparation', { n: preparing }))
  if (closed) left.push(tr(closed > 1 ? '{n} terminés' : '{n} terminé', { n: closed }))
  if (left.length) parts.push(tr('et {list}', { list: left.join(', ') }))
  return parts.join(' · ')
}

/** Chiffres d'une direction de la Vue d'ensemble : même règle « en cours » que l'en-tête (N7). */
export function groupCount<T extends { status?: string | null; masked?: boolean }>(leaves: T[]): { current: T[]; aside: Aside } {
  return { current: leaves.filter(inProgress), aside: asideOf(leaves) }
}

/** Ce que la Vue d'ensemble laisse de côté parmi les feuilles de la carte. */
export function asideOf(leaves: { status?: string | null; masked?: boolean }[]): Aside {
  return {
    masked: leaves.filter((p) => inProgress(p) && p.masked).length,
    preparing: leaves.filter((p) => p.status === 'draft').length,
    closed: leaves.filter((p) => p.status === 'done' || p.status === 'stopped').length,
  }
}
