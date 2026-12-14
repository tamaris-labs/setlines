/**
 * Écrans chargés à la demande (A3.5) : chaque écran est un morceau à part, téléchargé à sa première
 * ouverture, pour que le premier affichage ne porte pas toute l'application.
 *
 * Une nouvelle version publiée pendant qu'un onglet reste ouvert retire les anciens morceaux :
 * le chargement échoue, on recharge alors la page une fois (la nouvelle version arrive). Un second
 * échec de suite remonte, sans boucle de rechargement. `src/lib/lazyPage.test.ts` vérifie que
 * chaque écran déclaré dans `App.tsx` existe sous le nom donné.
 */
import { lazy, type ComponentType } from 'react'

const RELOADED = 'setlines-recharge-ecran'

/** Vrai si le stockage de session a répondu ; refusé (navigation privée stricte) : faux. */
function stockage(lire: (s: Storage) => void): boolean {
  try {
    lire(window.sessionStorage)
    return true
  } catch {
    return false
  }
}

/** Charge un module ; en cas d'échec (version remplacée), recharge la page une seule fois. */
export async function loadOnce<M>(loader: () => Promise<M>): Promise<M> {
  try {
    const module = await loader()
    stockage((s) => s.removeItem(RELOADED))
    return module
  } catch (error) {
    let deja = false
    const note = stockage((s) => {
      deja = s.getItem(RELOADED) === '1'
      if (!deja) s.setItem(RELOADED, '1')
    })
    // Sans trace du rechargement, on ne recharge pas : jamais de boucle
    if (deja || !note) throw error
    window.location.reload()
    return new Promise<M>(() => {})
  }
}

/** Un écran, quelles que soient ses propriétés (celles de chaque écran restent vérifiées). */
// eslint-disable-next-line @typescript-eslint/no-explicit-any
type Screen = ComponentType<any>

/** Écran chargé à la demande : `page(() => import('./domains/arbitrage/PeakPage'), 'PeakPage')`. */
export function page<M extends Record<K, Screen>, K extends keyof M & string>(
  loader: () => Promise<M>,
  name: K,
) {
  return lazy<M[K]>(async () => ({ default: (await loadOnce(loader))[name] }))
}
