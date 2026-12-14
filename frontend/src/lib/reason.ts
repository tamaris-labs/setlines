/**
 * Motif d'un écart à la référence demandé par le serveur (rc.27, options B et C).
 *
 * Pour la fiche, l'écran sait d'avance qu'un motif est utile (`lib/reference.ts`). Pour tout le reste
 * (début, fin et jalons recalculés par le planning, budget prévu recalculé par les lignes), l'écran
 * ne peut pas le deviner : le serveur refuse (422, en-tête `X-Setline-Reason`) sans rien écrire.
 * `api.ts` demande alors le motif une fois, pour toutes les écritures, puis renvoie la même requête.
 * `withReason` sert aux appelants qui veulent garder la main (le Gantt : annuler garde le motif).
 */
import { isDeclined, needsReason, ReasonDeclined } from '../api'

export { isDeclined, ReasonDeclined }

/**
 * Joue `run` ; si le serveur demande un motif, `ask` le demande (null : la personne renonce) et
 * `run` est rejoué avec. `known` : motif déjà donné (annuler un déplacement le garde).
 */
export async function withReason<T>(
  run: (reason?: string) => Promise<T>,
  ask: () => Promise<string | null>,
  known?: string,
): Promise<T> {
  try {
    return await run(known)
  } catch (error) {
    if (known || !needsReason(error)) throw error
    const reason = await ask()
    if (reason === null) throw new ReasonDeclined()
    return run(reason)
  }
}
