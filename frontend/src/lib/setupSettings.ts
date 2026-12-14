import { tr } from './i18n'

/**
 * Réglages repliés (P6, 0.7.3) : les réglages avancés des Réglages restent fermés sous un pli
 * « Avancé », mais la palette de commandes les trouve et l'adresse les ouvre
 * (`#/parametrage?onglet=ia&reglage=experts`). Chaque entrée a son pli `id="reglage-<id>"` dans
 * `SetupPage` (test `setupSettings.test.ts`).
 */
export const FOLDED_SETTINGS = [
  { id: 'experts', tab: 'ia', label: tr('Experts de l’assistant'), words: 'experts assistant consignes documents outils' },
  { id: 'formation', tab: 'donnees', label: tr('Comptes de formation'), words: 'formation stagiaires session comptes' },
] as const

export type FoldedSetting = (typeof FOLDED_SETTINGS)[number]

export const settingHref = (s: FoldedSetting) => `#/parametrage?onglet=${s.tab}&reglage=${s.id}`

/**
 * Onglets entiers que la palette propose aussi : « API et assistants » (1.0.8, rangement des
 * Réglages), sorti du pli « Avancé » de l'onglet Intelligence artificielle.
 */
export const SETTING_TABS = [
  { id: 'api', label: tr('API et assistants'), words: 'api jeton clé accès application extérieure assistant mcp oauth' },
] as const

export const tabHref = (id: string) => `#/parametrage?onglet=${id}`

/**
 * Onglet demandé par l'adresse : l'ancienne adresse du pli de l'API
 * (`onglet=ia&reglage=api`, favoris et liens d'avant la 1.0.8) mène au nouvel onglet.
 */
export function askedTab(onglet: string | null, reglage: string | null): string | null {
  if (onglet === 'ia' && reglage === 'api') return 'api'
  return onglet
}

/** L'identifiant du pli désigné par l'adresse, s'il en est un connu pour cet onglet. */
export function settingTarget(tab: string, reglage: string | null): string | null {
  const s = FOLDED_SETTINGS.find((x) => x.id === reglage && x.tab === tab)
  return s ? `reglage-${s.id}` : null
}
