import type { KeyboardEvent } from 'react'

/**
 * Navigation par flèches d'un groupe de boutons radio (0.3.1) : ← ↑ reculent, → ↓ avancent, avec
 * retour à l'autre bout ; Début et Fin vont aux extrémités. Renvoie le rang visé, ou null si la
 * touche n'est pas une flèche.
 */
export function nextRadio(key: string, index: number, count: number): number | null {
  if (count <= 0) return null
  if (key === 'ArrowRight' || key === 'ArrowDown') return (index + 1) % count
  if (key === 'ArrowLeft' || key === 'ArrowUp') return (index - 1 + count) % count
  if (key === 'Home') return 0
  if (key === 'End') return count - 1
  return null
}

/**
 * Gestionnaire de touches d'un `role="radiogroup"` : déplace le focus sur le bouton voisin et
 * prévient l'écran (`onMove`), sans valider : Espace ou Entrée valent toujours un clic.
 */
export function radioKeys(onMove?: (index: number, button: HTMLElement) => void) {
  return (e: KeyboardEvent<HTMLElement>) => {
    const radios = Array.from(e.currentTarget.querySelectorAll<HTMLElement>('[role="radio"]'))
    const at = radios.findIndex((r) => r === document.activeElement)
    const to = nextRadio(e.key, at < 0 ? 0 : at, radios.length)
    if (to === null) return
    e.preventDefault()
    radios[to].focus()
    onMove?.(to, radios[to])
  }
}
