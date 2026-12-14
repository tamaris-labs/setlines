import { useEffect, useState } from 'react'

import { scrollBehavior } from './motion'

/** Un champ où l'on tape : le clavier du téléphone s'ouvre (une case ou un bouton, non). */
function opensKeyboard(el: Element | null): boolean {
  if (!el) return false
  if (el instanceof HTMLTextAreaElement || (el as HTMLElement).isContentEditable) return true
  if (el instanceof HTMLSelectElement) return false
  if (!(el instanceof HTMLInputElement)) return false
  return !['checkbox', 'radio', 'button', 'submit', 'reset', 'range', 'color', 'file', 'image'].includes(el.type)
}

/**
 * Clavier ouvert au téléphone (0.3.2, PR 4) : un champ de saisie a le focus. L'action flottante se
 * cache alors, pour ne pas couvrir le champ ni les boutons de la fenêtre au-dessus du clavier.
 */
export function useKeyboardOpen(enabled = true): boolean {
  const [open, setOpen] = useState(false)
  useEffect(() => {
    if (!enabled) return
    const update = () => setOpen(opensKeyboard(document.activeElement))
    document.addEventListener('focusin', update)
    // Au départ d'un champ, le focus passe ailleurs juste après : lire alors le nouveau
    let timer = 0
    const later = () => {
      window.clearTimeout(timer)
      timer = window.setTimeout(update, 0)
    }
    document.addEventListener('focusout', later)
    update()
    return () => {
      window.clearTimeout(timer)
      document.removeEventListener('focusin', update)
      document.removeEventListener('focusout', later)
    }
  }, [enabled])
  return open
}

/** Ce que l'on sait de la partie visible de la page (`window.visualViewport`). */
export interface VisualArea {
  height: number
  offsetTop: number
}

/**
 * Hauteur cachée par le clavier du téléphone, sous la partie visible de la page (0.7.3). Juste
 * sur Chrome pour Android, où `innerHeight` rétrécit déjà avec le clavier
 * (`interactive-widget=resizes-content`), comme sur Safari pour iPhone, où il ne bouge pas.
 * Sous 80 px, c'est une barre du navigateur qui bouge, pas un clavier : 0.
 */
export function keyboardInset(innerHeight: number, area: VisualArea | null | undefined): number {
  if (!area) return 0
  const hidden = Math.round(innerHeight - (area.height + area.offsetTop))
  return hidden >= 80 ? hidden : 0
}

/** Le champ sort de la partie visible (8 px de marge) : il faut le ramener. */
export function outOfView(rect: { top: number; bottom: number }, area: VisualArea): boolean {
  return rect.bottom > area.offsetTop + area.height - 8 || rect.top < area.offsetTop
}

const ROOT_VARS = ['--sl-keyboard-inset', '--sl-visual-h', '--sl-visual-top'] as const

/**
 * Champ visible au-dessus du clavier (demande du propriétaire, 04/12), une fois pour toute
 * l'application : monté par le cadre au téléphone. Il écrit à la racine
 * `--sl-keyboard-inset` (hauteur du clavier), `--sl-visual-h` et `--sl-visual-top` (partie
 * visible), que lisent les feuilles, les fenêtres et l'assistant ; et, quand un champ prend le
 * focus, il le ramène dans la vue une seule fois, après l'ouverture du clavier. Seul ce fichier
 * lit `visualViewport` (test de source).
 */
export function useKeyboardInset(enabled = true): void {
  useEffect(() => {
    const area = typeof window === 'undefined' ? null : window.visualViewport
    if (!enabled || !area) return
    const root = document.documentElement.style
    let pending: HTMLElement | null = null
    let timer = 0
    const reveal = () => {
      window.clearTimeout(timer)
      const el = pending
      pending = null
      if (!el || !el.isConnected || document.activeElement !== el) return
      if (!outOfView(el.getBoundingClientRect(), area)) return
      el.scrollIntoView?.({ block: 'nearest', behavior: scrollBehavior() })
    }
    const update = () => {
      const inset = keyboardInset(window.innerHeight, area)
      if (inset > 0) {
        root.setProperty('--sl-keyboard-inset', `${inset}px`)
        root.setProperty('--sl-visual-h', `${Math.round(area.height)}px`)
        root.setProperty('--sl-visual-top', `${Math.round(area.offsetTop)}px`)
      } else for (const v of ROOT_VARS) root.removeProperty(v)
      // Le clavier a fini de s'ouvrir : le champ qui l'a ouvert se montre
      if (pending) window.requestAnimationFrame(reveal)
    }
    const focus = (e: FocusEvent) => {
      const el = e.target as HTMLElement | null
      if (!opensKeyboard(el)) return
      pending = el
      // Clavier déjà ouvert (un autre champ), ou navigateur sans événement : on vérifie quand même
      window.clearTimeout(timer)
      timer = window.setTimeout(reveal, 400)
    }
    area.addEventListener('resize', update)
    area.addEventListener('scroll', update)
    document.addEventListener('focusin', focus)
    update()
    return () => {
      window.clearTimeout(timer)
      area.removeEventListener('resize', update)
      area.removeEventListener('scroll', update)
      document.removeEventListener('focusin', focus)
      for (const v of ROOT_VARS) root.removeProperty(v)
    }
  }, [enabled])
}
