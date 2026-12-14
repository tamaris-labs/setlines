import { useEffect, useState } from 'react'

import { hashParam } from './router'
import { tr } from './i18n'

/**
 * Vue d'un écran de travail portée par l'adresse (« ?vue=analyse ») : la barre latérale la
 * propose comme sous-entrée (lot CP), le retour arrière la suit, et l'écran ne garde plus de
 * bascule à lui sur grand écran.
 */
export function useSubView<T extends string>(allowed: readonly T[], fallback: T, base: string): [T, (v: T) => void] {
  const read = () => {
    const v = hashParam('vue') as T | null
    return v && allowed.includes(v) ? v : fallback
  }
  const [view, setView] = useState<T>(read)
  useEffect(() => {
    const sync = () => setView(read())
    window.addEventListener('hashchange', sync)
    return () => window.removeEventListener('hashchange', sync)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])
  const pick = (v: T) => {
    setView(v)
    window.history.replaceState(null, '', viewHref(base, v, fallback))
    window.dispatchEvent(new Event('setline-subview'))
  }
  return [view, pick]
}

/** Adresse d'une vue : la première n'ajoute rien ; « ?vue= » ou « &vue= » selon la base (0.3.2). */
export function viewHref(base: string, view: string, first: string): string {
  return view === first ? base : `${base}${base.includes('?') ? '&' : '?'}vue=${view}`
}

/** Sous-vues des espaces de travail Kanban et Lots, telles que la barre les propose. */
export const WORK_VIEWS = [
  ['travail', tr('Travail')],
  ['analyse', tr('Analyse')],
] as const
export type WorkView = (typeof WORK_VIEWS)[number][0]
