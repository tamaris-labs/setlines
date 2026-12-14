import { api, type Project } from '../../api'
import { weatherLabel } from '../../components/WeatherIcon'
import { notifyError } from '../../lib/apiError'
import { csvBlob, download } from '../../lib/download'
import { fileName, stem, toCsv } from '../../lib/exports'
import { localToday } from '../../lib/format'
import { tr } from '../../lib/i18n'
import { methodName } from '../../lib/method'
import { childrenInFilter, type PortfolioFilter } from '../../lib/portfolio'

// Export CSV de la liste des projets, sorti de PortfolioPage.tsx (plafond de taille, 0.9.5)

const statusText: Record<Project['status'], string> = {
  draft: tr('En préparation'),
  active: tr('Actif'),
  suspended: tr('Suspendu'),
  stopped: tr('Arrêté'),
  done: tr('Terminé'),
}

/** Liste des projets en CSV (E3, audit DSI) : la liste filtrée telle qu'on la lit, sous-projets compris. */
export async function exportProjects(projects: Project[], filter: PortfolioFilter) {
  try {
    await api.recordExport('projects-csv')
    const rows: (string | number | null | undefined)[][] = []
    // Projets clients (0.2.1, F7) : chiffre d'affaires et marge, seulement s'il y en a dans la liste
    const all = (list: Project[]): Project[] => list.flatMap((p) => [p, ...all(childrenInFilter(p, filter))])
    const client = all(projects).some((p) => p.revenue_planned != null || p.revenue_actual != null)
    const add = (p: Project, parent: string) => {
      if (p.masked) rows.push([p.rank, null, tr('Projet confidentiel'), parent])
      else
        rows.push([
          p.rank, p.code,
          p.name,
          parent,
          p.portfolio?.org_unit?.name,
          p.portfolio?.name,
          methodName(p.method),
          statusText[p.status],
          p.weather ? weatherLabel[p.weather] : '',
          p.progress,
          p.start_date,
          p.end_date,
          p.manager,
          p.budget_planned,
          p.budget_committed,
          p.budget_spent,
          ...(client ? [p.revenue_planned, p.revenue_actual, p.margin_planned, p.margin_actual] : []),
        ])
      // Sous « Grosse mer », les sous-projets en cause, comme la liste et son compte (0.9.5)
      childrenInFilter(p, filter).forEach((c) => add(c, p.name))
    }
    projects.forEach((p) => add(p, ''))
    const csv = toCsv([
      [tr('Rang'), tr('Code'), tr('Projet'), tr('Programme'), tr('Direction'), tr('Portefeuille'), tr('Méthode'), tr('Statut'), tr('Météo'), tr('Avancement (%)'), tr('Début'), tr('Fin'), tr('Responsable'), tr('Budget prévu (€)'), tr('Engagé (€)'), tr('Facturé (€)'), ...(client ? [tr('Chiffre d’affaires prévu (€)'), tr('Chiffre d’affaires réalisé (€)'), tr('Marge prévue (€)'), tr('Marge réalisée (€)')] : [])],
      ...rows,
    ])
    download(csvBlob(csv), `${fileName(stem('projets'), localToday())}.csv`)
  } catch (e) {
    notifyError(e)
  }
}
