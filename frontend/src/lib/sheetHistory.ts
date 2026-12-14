import { useEffect, useRef } from 'react'

/**
 * Le geste retour du téléphone ferme une feuille de navigation ouverte (0.3.2, PR 4, décision du
 * propriétaire) au lieu de quitter l'écran. L'ouverture ajoute une entrée d'historique à la même
 * adresse ; fermer la feuille autrement la retire. `follow(href)` ferme puis va à l'adresse
 * choisie, sans laisser d'entrée morte derrière soi.
 */
export function useBackCloses(open: boolean, close: () => void): (href: string) => void {
  const pushed = useRef(false)
  const pending = useRef<string | null>(null)
  const closeRef = useRef(close)
  closeRef.current = close
  useEffect(() => {
    if (!open) return
    window.history.pushState({ slSheet: true }, '')
    pushed.current = true
    const onPop = () => {
      pushed.current = false
      closeRef.current()
      const href = pending.current
      pending.current = null
      if (href) window.location.hash = href.startsWith('#') ? href.slice(1) : href
    }
    window.addEventListener('popstate', onPop)
    return () => {
      window.removeEventListener('popstate', onPop)
      // Fermée par Échap, un appui dehors ou « Fermer » : l'entrée ajoutée s'en va aussi
      // Seulement si l'entrée est encore en tête : un démontage après une navigation ne la défait pas.
      // Piège : le double montage du mode strict de React fermerait la feuille (l'app ne l'active pas).
      if (pushed.current && window.history.state?.slSheet) {
        pushed.current = false
        window.history.back()
      }
    }
  }, [open])
  return (href: string) => {
    if (!pushed.current) {
      closeRef.current()
      window.location.hash = href.startsWith('#') ? href.slice(1) : href
      return
    }
    pending.current = href
    window.history.back()
  }
}
