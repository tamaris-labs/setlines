/**
 * Sur quoi reposent les chiffres d'une option (0.5.2, lot 2) : textes tirés de la couverture
 * calculée par le serveur (`arbitrage/coverage.py`). Module pur. Une couverture d'avant la 0.5.2
 * (rejeu d'une ancienne décision) n'a que la charge : le reste ne se dit pas.
 */
import type { PeakCoverage } from '../api'
import { tr } from './i18n'

const THRESHOLD = 80

/** Ce qui manque, dit en une phrase, quand les chiffres sont partiels ; vide sinon. */
export function partialText(c: PeakCoverage | undefined | null): string {
  if (!c?.partial) return ''
  const threshold = c.threshold ?? THRESHOLD
  const parts: string[] = []
  if ((c.budget_share ?? 100) < threshold)
    parts.push(
      tr('Le budget de {n} projets sur {total} n’est pas saisi ({share} %, sous le seuil de {threshold} %) : le besoin par exercice est sous-estimé.', {
        n: c.projects - (c.with_budget ?? c.projects),
        total: c.projects,
        share: c.budget_share ?? 100,
        threshold,
      }),
    )
  if (c.share < threshold)
    parts.push(
      tr('La charge de {n} projets sur {total} n’est pas placée ({share} %, sous le seuil de {threshold} %) : les conflits sont sous-estimés.', {
        n: c.projects - c.with_load,
        total: c.projects,
        share: c.share,
        threshold,
      }),
    )
  return parts.join(' ')
}

/** Les lignes « Sur quoi reposent ces chiffres » : libellé, valeur, et si elle est sous le seuil. */
export function coverageRows(c: PeakCoverage): { label: string; value: string; low: boolean }[] {
  const threshold = c.threshold ?? THRESHOLD
  const rows = [
    { label: tr('Projets comptés'), value: c.hidden ? tr('{n}, dont {hidden} non visibles', { n: c.projects, hidden: c.hidden }) : String(c.projects), low: false },
    { label: tr('avec une charge placée'), value: `${c.with_load} · ${c.share} %`, low: c.share < threshold },
  ]
  if (c.with_budget !== undefined) rows.push({ label: tr('avec un budget'), value: `${c.with_budget} · ${c.budget_share ?? 100} %`, low: (c.budget_share ?? 100) < threshold })
  if (c.with_dates !== undefined) rows.push({ label: tr('avec des dates'), value: `${c.with_dates} · ${c.dates_share ?? 100} %`, low: false })
  return rows
}
