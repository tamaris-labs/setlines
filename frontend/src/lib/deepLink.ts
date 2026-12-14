/**
 * Lien profond après connexion (audit équipe de développement, D16) : l'adresse ouverte sans
 * session (« #/projets/…/sprints ») est retenue le temps de se connecter, par le lien reçu par
 * courriel, le code du second facteur, le choix de l'organisation ou un profil de démonstration ;
 * l'arrivée (« #/?accueil ») y mène au lieu de l'accueil. Retenue dans ce navigateur seulement,
 * une heure au plus, et oubliée dès qu'elle a servi.
 */
const KEY = 'sl-apres-connexion'
const MAX_AGE_MS = 60 * 60 * 1000

/** Adresse qui vaut d'être retrouvée : un écran de l'application, pas l'accueil ni la connexion. */
export function worthKeeping(hash: string): boolean {
  const screen = (hash || '#/').split('?')[0]
  return screen.startsWith('#/') && screen !== '#/' && !screen.startsWith('#/connexion')
}

export function rememberRequested(hash = window.location.hash, now = Date.now()): void {
  if (!worthKeeping(hash)) return
  try {
    localStorage.setItem(KEY, JSON.stringify({ hash, at: now }))
  } catch {
    // Stockage refusé (navigation privée) : on arrivera sur l'accueil, comme avant
  }
}

/** L'adresse retenue, si elle a moins d'une heure ; elle est oubliée dans tous les cas. */
export function takeRequested(now = Date.now()): string | null {
  try {
    const raw = localStorage.getItem(KEY)
    localStorage.removeItem(KEY)
    if (!raw) return null
    const { hash, at } = JSON.parse(raw) as { hash?: unknown; at?: unknown }
    if (typeof hash !== 'string' || typeof at !== 'number' || now - at > MAX_AGE_MS) return null
    return worthKeeping(hash) ? hash : null
  } catch {
    return null
  }
}

/**
 * Arrivée par l'adresse nue (P10, 0.1.20) : ouvrir l'application sans écran demandé (« / »,
 * « #/ ») mène à l'accueil de son profil, comme après la connexion ; un lien vers la liste des
 * projets avec un filtre (« #/?meteo=rough ») ou une vue la garde.
 */
export function bareArrival(hash: string): boolean {
  return hash === '' || hash === '#' || hash === '#/' || hash === '#/?'
}

/** Adresse au chargement de l'application, avant toute navigation */
export const startHash = typeof window === 'undefined' ? '' : window.location.hash
