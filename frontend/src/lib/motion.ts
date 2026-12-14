// Mouvement sobre (0.3.1, lot 4) : ce qui s'anime en JavaScript. Les animations de feuille de style
// (frise, mer, état vide) sont dans styles/motion.css ; toutes respectent prefers-reduced-motion,
// et les compteurs ci-dessous le testent eux aussi, puisque la règle globale n'arrête pas un script.
import { useEffect, useState } from 'react'

/** Durées en millisecondes ; les mêmes valeurs sont en jetons (`--sl-motion-*`, tokens.css). */
export const MOTION = { counter: 500, minCounter: 10, stagger: 25, staggerMax: 600 } as const

/** La personne a demandé moins de mouvement (réglage du système). */
function reducedMotion(): boolean {
  return typeof window !== 'undefined' && Boolean(window.matchMedia?.('(prefers-reduced-motion: reduce)').matches)
}

/** Défilement animé, sauf en mouvement réduit : la seule façon d'écrire `behavior` (0.7.3). */
export function scrollBehavior(): ScrollBehavior {
  return reducedMotion() ? 'auto' : 'smooth'
}

const KEY = 'setline.motion'
const played = new Set<string>()

/** Vrai la première fois qu'une animation d'arrivée se joue dans la session, faux ensuite. */
export function firstArrival(name: string): boolean {
  if (played.has(name)) return false
  played.add(name)
  try {
    const seen = new Set<string>(JSON.parse(sessionStorage.getItem(KEY) ?? '[]'))
    const first = !seen.has(name)
    if (first) sessionStorage.setItem(KEY, JSON.stringify([...seen, name]))
    return first
  } catch {
    return true
  }
}

/** Un compteur ne défile que s'il dépasse 10 : en dessous, le chiffre se lit d'un coup. */
export function countsUp(target: number, reduced: boolean): boolean {
  return Number.isFinite(target) && target > MOTION.minCounter && !reduced
}

/** Valeur affichée `elapsed` ms après le départ : décélération douce, jamais au-delà de la cible. */
export function counterValue(target: number, elapsed: number, duration: number = MOTION.counter): number {
  if (elapsed >= duration) return target
  const t = Math.max(0, elapsed) / duration
  return Math.round(target * (1 - (1 - t) ** 3))
}

/** Retard d'allumage du n-ième carré de la mer : 25 ms d'écart, 600 ms au plus. */
export function staggerDelay(index: number): number {
  return Math.min(index * MOTION.stagger, MOTION.staggerMax)
}

/**
 * Chiffre qui défile jusqu'à `target` en 500 ms, une fois par session et par nom ; plus de 10
 * seulement ; sans mouvement demandé ou sans animation disponible, la valeur arrive d'un coup.
 */
export function useCountUp(target: number, name: string): number {
  const [animate] = useState(() => countsUp(target, reducedMotion()) && firstArrival(`count:${name}`))
  const [value, setValue] = useState(animate ? 0 : target)
  useEffect(() => {
    if (!animate || typeof requestAnimationFrame === 'undefined') {
      setValue(target)
      return
    }
    const start = performance.now()
    let frame = 0
    const step = (now: number) => {
      setValue(counterValue(target, now - start))
      if (now - start < MOTION.counter) frame = requestAnimationFrame(step)
    }
    frame = requestAnimationFrame(step)
    return () => cancelAnimationFrame(frame)
  }, [animate, target])
  return value
}
