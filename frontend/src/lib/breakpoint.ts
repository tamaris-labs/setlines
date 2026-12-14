import { useSyncExternalStore } from 'react'
import { tr } from './i18n'

/**
 * Téléphone et tablette : sous le point de rupture `lg` de Tailwind v4 (64rem, 1 024 px), la même
 * requête que les variantes `max-lg:` et que le bloc tactile de `tokens.css` (lot DC, mobile).
 * Au-dessus, rien ne change : l'écran d'ordinateur garde exactement son rendu (décision du
 * 31 octobre).
 */
export const MOBILE_QUERY = tr('(width < 64rem)')
/** Téléphone seul (sous `sm`, 640 px) : le Gantt y laisse la place à une liste de jalons. */
const PHONE_QUERY = tr('(width < 40rem)')
/**
 * Gantt au doigt (retour du 1er novembre) : téléphone en portrait ou en paysage (peu de hauteur),
 * pas la tablette, qui garde le glisser des barres.
 */
/**
 * Fenêtre centrée en plein écran (question 5, 0.7.3) : sous `md` (768 px), tablette en portrait
 * comprise, où le clavier laisserait une fenêtre flottante trop courte. Le focus automatique de
 * `FormShell` suit le même seuil : en dessous, le titre le reçoit et le clavier ne s'ouvre pas seul.
 */
export const FULL_SCREEN_FORM_QUERY = tr('(width < 48rem)')
export const COMPACT_GANTT_QUERY = tr('(width < 48rem), (height < 30rem) and (width < 64rem)')
/**
 * Téléphone en paysage (0.7.4, puis retour du 07/12, 0.9.3) : peu de hauteur. Même requête que le bloc
 * de `navigation.css` qui masque le « + » et décolle le sélecteur de rubrique ; le planning s'y ouvre
 * en plein écran.
 */
export const LANDSCAPE_PHONE_QUERY = tr('(orientation: landscape) and (height < 31.25rem)')

/**
 * Plein écran du planning en tournant le téléphone : il s'ouvre au passage en paysage, et se referme
 * au retour en portrait s'il s'était ouvert ainsi. Fermé à la main, il attend la rotation suivante.
 * `canOpen` : faux quand il est déjà ouvert (par le bouton, il le reste au retour en portrait) ou
 * qu'il n'y a pas de Gantt à montrer.
 */
export function rotationStep(was: boolean, now: boolean, openedByTurn: boolean, canOpen = true): 'open' | 'close' | null {
  if (!was && now) return canOpen ? 'open' : null
  if (was && !now && openedByTurn) return 'close'
  return null
}

function subscribe(query: string) {
  return (onChange: () => void) => {
    if (typeof window === 'undefined' || !window.matchMedia) return () => undefined
    const m = window.matchMedia(query)
    m.addEventListener('change', onChange)
    return () => m.removeEventListener('change', onChange)
  }
}

export function matches(query: string): boolean {
  return typeof window !== 'undefined' && Boolean(window.matchMedia?.(query).matches)
}

const subs = new Map<string, (onChange: () => void) => () => void>()

export function useMediaQuery(query: string): boolean {
  let sub = subs.get(query)
  if (!sub) {
    sub = subscribe(query)
    subs.set(query, sub)
  }
  return useSyncExternalStore(
    sub,
    () => matches(query),
    () => false,
  )
}

/** Vrai sous `lg` : rendu mobile (barre du bas, feuilles, synthèse en trois blocs). */
export const useMobile = () => useMediaQuery(MOBILE_QUERY)
/** Vrai sous `sm` : téléphone en portrait. */
export const usePhone = () => useMediaQuery(PHONE_QUERY)
/** Vrai au téléphone, en portrait comme en paysage : Gantt en lecture au doigt. */
export const useCompactGantt = () => useMediaQuery(COMPACT_GANTT_QUERY)
