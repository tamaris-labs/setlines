import { useState } from 'react'

/**
 * Focus rendu au bouton d'origine à la fermeture (règle des panneaux, 0.6.5) : Radix ne le rend
 * qu'à un `DialogTrigger` ; une fenêtre ouverte par un état le retrouve ici. Lu au premier rendu,
 * avant qu'un champ `autoFocus` ne prenne le focus. Partagé par `DialogContent`, `FormShell` et
 * `BottomSheet` (cahier 0.7, § 2.4).
 */
const active = () =>
  typeof document !== 'undefined' && document.activeElement instanceof HTMLElement && document.activeElement !== document.body ? document.activeElement : null

/** `open` : pour une fenêtre montée fermée (`BottomSheet`), l'origine se relit à chaque ouverture */
export function useFocusOrigin(open = true) {
  const [seen, setSeen] = useState(() => ({ open, origin: open ? active() : null }))
  if (seen.open !== open) setSeen({ open, origin: open ? active() : seen.origin })
  const origin = seen.origin
  return (e: Event) => {
    if (origin?.isConnected) {
      e.preventDefault()
      origin.focus()
      return
    }
    // Repli (0.7.4) : la ligne d'origine a disparu (tâche déplacée, supprimée) ; le focus revient au
    // contenu de l'écran plutôt qu'au haut de la page
    const main = origin ? document.getElementById('contenu') : null
    if (main) {
      e.preventDefault()
      main.focus({ preventScroll: true })
    }
  }
}

/** Un appui sur une notification (« Annuler ») ne ferme pas la fenêtre */
export const onToaster = (e: Event) => Boolean((e.target as HTMLElement | null)?.closest?.('[data-sonner-toaster]'))
