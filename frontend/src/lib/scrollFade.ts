import { useCallback, useEffect, useRef } from 'react'

/**
 * Rangée qui défile sans signe (passe de design 0.3.0, lot 1 et C1) : onglets, pastilles et
 * sélecteurs coupés au téléphone. `data-fade` dit de quel côté il reste à lire ; la feuille de
 * style (`[data-fade]`, styles/index.css) y pose un fondu. Rien quand tout tient.
 */
export type FadeSide = '' | 'start' | 'end' | 'both'

export function fadeSide(scrollLeft: number, scrollWidth: number, clientWidth: number): FadeSide {
  const max = scrollWidth - clientWidth
  if (max <= 1) return ''
  // Écriture de droite à gauche : scrollLeft est négatif ; on ne lit que sa distance au début
  const at = Math.abs(scrollLeft)
  if (at <= 1) return 'end'
  if (at >= max - 1) return 'start'
  return 'both'
}

export function useScrollFade<T extends HTMLElement>() {
  const node = useRef<T | null>(null)
  const cleanup = useRef<(() => void) | null>(null)
  // Référence par fonction : la rangée peut paraître après le premier rendu (onglet, chargement)
  const ref = useCallback((el: T | null) => {
    cleanup.current?.()
    cleanup.current = null
    node.current = el
    if (!el) return
    const update = () => measure(el)
    update()
    el.addEventListener('scroll', update, { passive: true })
    const observer = typeof ResizeObserver === 'undefined' ? null : new ResizeObserver(update)
    observer?.observe(el)
    cleanup.current = () => {
      el.removeEventListener('scroll', update)
      observer?.disconnect()
    }
  }, [])
  // Le contenu change sans que la rangée change de taille : on remesure à chaque rendu
  useEffect(() => {
    if (node.current) measure(node.current)
  })
  useEffect(() => () => cleanup.current?.(), [])
  return ref
}

function measure(el: HTMLElement) {
  const side = fadeSide(el.scrollLeft, el.scrollWidth, el.clientWidth)
  if ((el.dataset.fade ?? '') !== side) el.dataset.fade = side
}
