/**
 * Écran de démarrage (#448) : posé dans index.html. `public/demarrage.js` le prépare avant le
 * code de l'application (langue, thème, mention « Démonstration » ou « Essai »). À la première
 * visite de la session, l'animation se joue dès la première image et reste au moins
 * `MIN_JOUE` ms (choix du propriétaire, 24/11) ; ensuite, le logo fixe n'apparaît qu'au-delà de
 * 400 ms de chargement. Ce module le retire quand l'application a de quoi s'afficher (App.tsx).
 */
const ID = 'sl-demarrage'
/** Durée minimale de l'animation à la première visite de la session */
export const MIN_JOUE = 1200
/** Au téléphone, l'animation est ralentie (×1,8, index.html) pour être vue : elle reste jusqu'au bout */
export const MIN_JOUE_TELEPHONE = 2300
const TELEPHONE = '(width < 64rem), (pointer: coarse)'

/** Durée minimale selon l'appareil : plus longue au téléphone (retour du propriétaire, 0.3.1) */
export function minJoue(win?: Pick<Window, 'matchMedia'>): number {
  return win?.matchMedia?.(TELEPHONE).matches ? MIN_JOUE_TELEPHONE : MIN_JOUE
}

/** L'application peut s'afficher : l'écran s'efface (aussitôt s'il n'était pas encore visible). */
export function finDemarrage(doc: Document = document, now: () => number = Date.now) {
  const ecran = doc.getElementById(ID)
  if (!ecran) return
  if (ecran.classList.contains('sl-dem-joue')) {
    const reste = minJoue(doc.defaultView ?? undefined) - (now() - Number(ecran.dataset.debut || 0))
    if (reste > 0) {
      setTimeout(() => efface(ecran), reste)
      return
    }
    return efface(ecran)
  }
  // Rien n'était encore dessiné (moins de 400 ms) : le fond du même thème part sans fondu
  const contenu = ecran.querySelector('.sl-dem-contenu')
  if (!contenu || getComputedStyle(contenu).visibility !== 'visible') return ecran.remove()
  efface(ecran)
}

function efface(ecran: HTMLElement) {
  ecran.classList.add('sl-dem-fin')
  setTimeout(() => ecran.remove(), 220)
}
