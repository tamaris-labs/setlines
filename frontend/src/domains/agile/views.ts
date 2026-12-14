import { tr } from '../../lib/i18n'

export type View = 'sprint' | 'backlog' | 'planning' | 'roadmap' | 'reports' | 'rituals'
/**
 * Vues Scrum (lot CP : six au lieu de huit ; § 12.37, 0.6.5). « Planification » réunit les sprints
 * à venir, l'inter-sprint et la capacité ; « Rapports » garde les métriques et les sprints clos ;
 * le dépôt de code est dans les paramètres du projet. « Prêt et fini » rejoint le backlog.
 */
export const AGILE_VIEWS: [View, string][] = [
  ['sprint', tr('Sprint en cours')],
  ['backlog', tr('Backlog')],
  ['planning', tr('Planification')],
  ['roadmap', tr('Feuille de route')],
  ['reports', tr('Rapports')],
  ['rituals', tr('Rituels')],
]
/** Anciennes adresses (notifications, favoris) : la vue qui les remplace */
export const LEGACY: Record<string, View> = { metrics: 'reports', sprints: 'planning', definitions: 'backlog' }
export const viewOf = (v: string | null): View => (v && LEGACY[v]) || (AGILE_VIEWS.some(([x]) => x === v) ? (v as View) : 'sprint')
