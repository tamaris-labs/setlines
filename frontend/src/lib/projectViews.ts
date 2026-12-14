import type { ProjectDetail } from '../api'
import { tr } from './i18n'
import { projectPath } from './router'

/**
 * Vues des pages d'un projet portées par l'adresse (0.3.2, PR 4, décision du propriétaire) :
 * Budget › Commandes, Gouvernance › Risques… La feuille « Aller à » du téléphone les propose sous
 * leur section, et l'ordinateur garde ses boutons de vue, lus et écrits par l'adresse.
 */

export type BudgetView = 'synthese' | 'lignes' | 'commandes' | 'financements' | 'apcp'
export const BUDGET_VIEW_IDS: readonly BudgetView[] = ['synthese', 'lignes', 'commandes', 'financements', 'apcp']

/**
 * Vues du budget telles que la feuille les nomme (les compteurs restent dans la page). AP/CP, ou
 * Enveloppe en privé, seulement si une autorisation existe (P8, 0.6.5), comme les onglets.
 */
export function budgetViews(publicSector: boolean, hasAp = false): (readonly [BudgetView, string])[] {
  return [
    ['synthese', tr('Synthèse')],
    ['lignes', tr('Prévu')],
    ['commandes', tr('Commandes')],
    ['financements', tr('Recettes et subventions')],
    ...(hasAp ? ([['apcp', publicSector ? 'AP/CP' : tr('Enveloppe')]] as const) : []),
  ]
}

export type GovernanceView = 'risques' | 'instances' | 'equipe'
export const GOVERNANCE_VIEW_IDS: readonly GovernanceView[] = ['risques', 'instances', 'equipe']

type GovProject = Pick<ProjectDetail, 'access'>

/**
 * Vues de la gouvernance, dans les droits : Risques (et arbitrages), Instances (et météo dans le
 * temps), Équipe (et temps, activité). Sans droit sur les risques ni instances, la première vue
 * dit ce qu'elle montre.
 */
export function governanceViews(p: GovProject, hidden: Set<string>): (readonly [GovernanceView, string])[] {
  const instances = !hidden.has('instances')
  const out: (readonly [GovernanceView, string])[] = []
  if (p.access.can_see_risks) out.push(['risques', tr('Risques')])
  else if (instances) out.push(['risques', tr('Arbitrages')])
  out.push(['instances', instances ? tr('Instances') : tr('Météo dans le temps')])
  out.push(['equipe', tr('Équipe')])
  return out
}

export const budgetBase = (id: string) => `${projectPath(id)}?onglet=budget`
export const governanceBase = (id: string) => `${projectPath(id)}?onglet=gouvernance`

/** Anciennes adresses de la gouvernance (notifications, liens) : « ?onglet=risques » ouvre la vue. */
const GOVERNANCE_LEGACY: Record<string, GovernanceView> = { risques: 'risques', arbitrages: 'risques', instances: 'instances' }

/** Vue de gouvernance demandée par l'adresse : « ?vue= », sinon l'ancien onglet, sinon rien. */
export function askedGovernanceView(hash = window.location.hash): GovernanceView | null {
  const query = new URLSearchParams(hash.split('?')[1] ?? '')
  const vue = query.get('vue') as GovernanceView | null
  if (vue && GOVERNANCE_VIEW_IDS.includes(vue)) return vue
  return GOVERNANCE_LEGACY[query.get('onglet') ?? ''] ?? null
}
