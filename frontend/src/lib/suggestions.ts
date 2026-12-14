/**
 * Fonctions avancées proposées quand le besoin apparaît (0.3.1). Le serveur dit quelles fonctions
 * masquées l'usage rend utiles (`/admin/suggestions`) ; ici, ce que la personne a déjà refusé
 * (« Plus tard »), gardé dans son navigateur, et la phrase de chaque proposition.
 */
import type { ModuleSuggestion } from '../api'
import { tr } from './i18n'

const KEY = 'setlines.suggestions.dismissed'

export function dismissedSuggestions(user: string): Set<string> {
  try {
    const all = JSON.parse(localStorage.getItem(KEY) ?? '{}') as Record<string, string[]>
    return new Set(all[user] ?? [])
  } catch {
    return new Set()
  }
}

export function dismissSuggestion(user: string, module: string) {
  try {
    const all = JSON.parse(localStorage.getItem(KEY) ?? '{}') as Record<string, string[]>
    all[user] = [...new Set([...(all[user] ?? []), module])]
    localStorage.setItem(KEY, JSON.stringify(all))
  } catch {
    /* navigation privée : le refus ne dure que la page */
  }
}

/** La première proposition que la personne n'a pas refusée, s'il y en a une */
export function nextSuggestion(list: ModuleSuggestion[], dismissed: Set<string>): ModuleSuggestion | null {
  return list.find((s) => !dismissed.has(s.module)) ?? null
}

/** La phrase d'une proposition : ce qu'on a remarqué, et ce que la fonction apporte */
export function suggestionText(s: ModuleSuggestion): { name: string; text: string } {
  switch (s.module) {
    case 'map':
      return { name: tr('Panorama'), text: tr('Vous suivez {count} projets : le Panorama les réunit sur une carte et montre lesquels demandent votre attention.', { count: s.count }) }
    case 'peak':
      return { name: tr('Arbitrage'), text: tr('{count} projets en même temps : l’Arbitrage compare la charge des équipes à ce qui leur est demandé.', { count: s.count }) }
    case 'budget_detail':
      return { name: tr('Budget détaillé'), text: tr('Une première ligne de budget est saisie : le budget détaillé suit les commandes et les factures.') }
    case 'scoring':
      return { name: tr('Notation des demandes'), text: tr('{count} demandes déjà : la notation les classe selon vos critères.', { count: s.count }) }
    case 'teams':
      return { name: tr('Équipes'), text: s.count > 1 ? tr('{count} personnes travaillent sur plusieurs projets au-delà de leur capacité : la charge par personne montre qui est surchargé, semaine par semaine.', { count: s.count }) : tr('Une personne travaille sur plusieurs projets au-delà de sa capacité : la charge par personne montre qui est surchargé, semaine par semaine.') }
    case 'planning_multi':
      return { name: tr('Gantt multi-projets'), text: tr('{count} projets ont un planning : le Gantt multi-projets les montre sur une même frise, avec leurs phases, leurs jalons et les liens entre eux.', { count: s.count }) }
    default:
      return { name: s.module, text: tr('Cette fonction peut vous servir.') }
  }
}
