import { useEffect, useState } from 'react'

/**
 * Barres qui s'effacent au défilement (téléphone et tablette, rc.8) : en descendant dans la page,
 * les barres du haut et du bas se retirent pour laisser l'écran au contenu ; elles reviennent dès
 * qu'on remonte, près du haut de la page, ou en bas de page (comme Chrome ou Safari au téléphone).
 */
export function barsHiddenAfter(prev: number, next: number, max: number, hidden: boolean): boolean {
  if (next <= 64 || next >= max - 8) return false
  const delta = next - prev
  if (delta > 6) return true
  if (delta < -6) return false
  return hidden
}

export function useScrollHiddenBars(enabled: boolean): boolean {
  const [hidden, setHidden] = useState(false)
  useEffect(() => {
    if (!enabled) {
      setHidden(false)
      return
    }
    let last = window.scrollY
    let frame = 0
    const onScroll = () => {
      cancelAnimationFrame(frame)
      frame = requestAnimationFrame(() => {
        const y = window.scrollY
        const max = document.documentElement.scrollHeight - window.innerHeight
        setHidden((h) => barsHiddenAfter(last, y, max, h))
        last = y
      })
    }
    // Changer d'écran ramène les barres
    const reset = () => {
      last = window.scrollY
      setHidden(false)
    }
    window.addEventListener('scroll', onScroll, { passive: true })
    window.addEventListener('hashchange', reset)
    return () => {
      cancelAnimationFrame(frame)
      window.removeEventListener('scroll', onScroll)
      window.removeEventListener('hashchange', reset)
    }
  }, [enabled])
  return hidden
}
