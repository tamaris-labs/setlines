import type { Project } from '../api'
import { tr } from './i18n'

/** Taux de marge et alerte d'un projet client (lot PB, rc.20) ; null quand rien n'est saisi. */
export function clientFigures(p: Pick<Project, 'revenue_planned' | 'revenue_actual' | 'margin_planned' | 'margin_actual'>) {
  const rate = (margin?: number | null, revenue?: number | null) => (margin != null && revenue ? Math.round((margin / revenue) * 100) : null)
  const plannedRate = rate(p.margin_planned, p.revenue_planned)
  const actualRate = rate(p.margin_actual, p.revenue_actual)
  let warning: string | null = null
  if (p.margin_actual != null && p.margin_actual < 0) warning = tr('Marge réalisée négative : le projet coûte plus qu’il ne rapporte.')
  else if (actualRate !== null && plannedRate !== null && actualRate < plannedRate - 5)
    warning = tr('Marge en retrait : {actualRate} % réalisés contre {plannedRate} % prévus.', { actualRate, plannedRate })
  return { rate: actualRate ?? plannedRate, plannedRate, actualRate, warning }
}
