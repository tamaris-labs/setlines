/**
 * Agile à l'échelle (0.6.6) : ce que l'onglet Incréments du programme calcule lui-même, sans
 * interface et testé à part. Le serveur place les sprints sur les itérations et dit qui est
 * « non aligné » ; ici, seulement les libellés et le choix des itérations montrées au téléphone.
 */
import type { CellOut, IterationOut, TeamOut } from '../api/agile'
import { addDays, day } from './format'
import { tr } from './i18n'

/** Sprint d'une équipe sur l'itération `n` (le premier, s'il y en a deux). */
export const cellAt = (team: Pick<TeamOut, 'cells'>, n: number): CellOut | undefined => (team.cells ?? []).find((c) => c.iteration === n)

/** État d'une cellule : points livrés (un sprint clos ne se recale plus, sans alerte), puis
 * « non aligné », qui l'emporte et alerte, puis en cours, à venir. */
export function cellState(c: CellOut): { text: string; warn: boolean } {
  if (c.status === 'closed') return { text: c.done_points != null ? tr('{n} pts livrés', { n: c.done_points }) : tr('terminé'), warn: false }
  if (!c.aligned) return { text: tr('non aligné : finit le {date}', { date: day(c.end, false) }), warn: true }
  if (c.status === 'active') return { text: tr('en cours'), warn: false }
  return { text: tr('à venir'), warn: false }
}

/** « 5–16 janv. » dans un même mois, sinon « 26 janv. – 6 févr. ». */
export function spanLabel(start: string, end: string): string {
  if (start.slice(0, 7) === end.slice(0, 7)) return `${day(start, false).split(' ')[0]}–${day(end, false)}`
  return `${day(start, false)} – ${day(end, false)}`
}

/** Nom d'une itération : son numéro, ou « Innovation et planification ». */
export const iterationName = (it: Pick<IterationOut, 'number' | 'ip'>) => (it.ip ? tr('Innovation et planification') : tr('Itération {n}', { n: it.number }))

/**
 * Itérations d'une carte d'équipe au téléphone (maquette « Incrément au téléphone ») : la
 * précédente, celle en cours et la suivante. Un sprint non aligné plus loin prend la place de la
 * précédente, pour que l'alerte reste visible. Avant l'incrément, les trois premières ; après, ou
 * pendant l'itération d'innovation et planification, les trois dernières.
 */
export function phoneIterations(iterations: IterationOut[], team: Pick<TeamOut, 'cells'>, today: string): number[] {
  const regular = iterations.filter((it) => !it.ip)
  if (regular.length <= 3) return regular.map((it) => it.number)
  let at = regular.findIndex((it) => it.start <= today && today <= it.end)
  if (at < 0) at = today < regular[0].start ? 0 : regular.length - 1
  const from = Math.max(0, Math.min(at - 1, regular.length - 3))
  let shown = regular.slice(from, from + 3).map((it) => it.number)
  const late = (team.cells ?? []).filter((c) => !c.aligned && c.iteration > shown[2]).map((c) => c.iteration)
  if (late.length && shown[0] < regular[at].number) shown = [...shown.slice(1), Math.min(...late)]
  return shown
}

/** Ligne de synthèse : « 41 stories et 12 éléments de flux terminés · 3 sprints en cours ». */
export function summaryParts(s: { stories_done: number; flow_done: number; active_sprints: number }, withFlow: boolean): string[] {
  const parts: string[] = []
  const many = s.stories_done > 1
  if (withFlow) {
    const stories = many ? tr('{n} stories', { n: s.stories_done }) : tr('{n} story', { n: s.stories_done })
    parts.push(tr('{stories} et {n} éléments de flux terminés', { stories, n: s.flow_done }))
  } else parts.push(many ? tr('{n} stories terminées', { n: s.stories_done }) : tr('{n} story terminée', { n: s.stories_done }))
  parts.push(s.active_sprints > 1 ? tr('{n} sprints en cours', { n: s.active_sprints }) : tr('{n} sprint en cours', { n: s.active_sprints }))
  return parts
}

/** « 1 sprint non aligné », « 2 sprints non alignés » ; rien sans écart. */
export const misalignedLabel = (n: number) => (n ? (n > 1 ? tr('{n} sprints non alignés', { n }) : tr('{n} sprint non aligné', { n })) : '')

/** Libellé court d'une méthode d'équipe. */
export const teamMethod = (method: string) => (method === 'scrum' ? 'Scrum' : method === 'kanban' ? 'Kanban' : tr('cycle en V'))

/** Dernier jour d'un incrément, comme le serveur (`cadence.increment_end`) : pour l'annoncer avant d'activer. */
export const incrementEnd = (start: string, count: number, weeks: number, ip: boolean) => addDays(start, weeks * 7 * (count + (ip ? 1 : 0)) - 1)
