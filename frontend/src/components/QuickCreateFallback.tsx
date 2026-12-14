/**
 * Saisie rapide partout (0.4.1, étude téléphone-action-et-listes, option A et § 5) : un seul
 * composant, deux formes.
 *
 * - Téléphone : sur un écran sans action principale, le bouton flottant devient le « + » de saisie
 *   rapide (`IconPlus`, sans texte, nom accessible « Nouvelle tâche (saisie rapide) »), à la place
 *   et dans l'accent de `Fab`, caché clavier ouvert. Jamais deux boutons flottants : dès qu'un
 *   écran déclare son action, elle prend la place et la saisie rapide passe en dernier dans « … ».
 * - Ordinateur : « + Nouvelle tâche » dans l'en-tête, à la place de l'action principale, avec
 *   l'indice de la touche C.
 *
 * Selon le seul droit de créer une tâche (`useCanQuickCreate`) : lecteur, invité et prestataire ne
 * voient rien, ni personne sur la fiche d'un projet qu'elle lit seulement (1.0.4). Aucune option
 * ne le règle.
 */
import { useSyncExternalStore } from 'react'

import { useMobile } from '../lib/breakpoint'
import { tr } from '../lib/i18n'
import { hasPrimary, subscribePrimary } from '../lib/pageActions'
import { fallbackPage, useCanQuickCreate } from '../lib/quickCreate'
import { useRoute } from '../lib/router'
import { useMe } from '../lib/session'
import { Kbd } from './ui/Badge'
import { Button } from './ui/Button'
import { Fab } from './ui/Fab'

const QUICK_LABEL = tr('Nouvelle tâche (saisie rapide)')

const create = () => window.dispatchEvent(new CustomEvent('setline:create'))

/** L'écran affiché a-t-il déclaré son action principale ? */
function usePrimaryDeclared(): boolean {
  return useSyncExternalStore(subscribePrimary, hasPrimary, hasPrimary)
}

function useFallback(device: 'phone' | 'desktop'): boolean {
  const mobile = useMobile()
  const route = useRoute()
  const declared = usePrimaryDeclared()
  // Membres seulement, comme la touche C : un invité responsable d'un projet n'a pas de « + »
  const member = Boolean(useMe().data?.is_member)
  const wanted = member && mobile === (device === 'phone') && fallbackPage(route.page) && !declared
  // Sur la fiche d'un projet : seulement si la personne peut y créer une tâche (1.0.4)
  return useCanQuickCreate(wanted, route.page.startsWith('project') ? (route.id ?? null) : null)
}

/** Téléphone : le « + » flottant, rendu une fois par la coquille. */
export function QuickCreateFab() {
  if (!useFallback('phone')) return null
  return <Fab action={{ label: QUICK_LABEL, onSelect: create }} short="+" />
}

/** Ordinateur : « + Nouvelle tâche » dans l'en-tête de l'écran, rendu par `PageTitle`. */
export function QuickCreateHeader() {
  if (!useFallback('desktop')) return null
  return (
    <Button variant="primary" aria-label={QUICK_LABEL} title={tr('Nouvelle tâche : touche C depuis n’importe quel écran')} onClick={create}>
      {tr('+ Nouvelle tâche')}
      <Kbd>C</Kbd>
    </Button>
  )
}
