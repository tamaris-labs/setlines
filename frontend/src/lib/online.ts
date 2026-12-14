import { useSyncExternalStore } from 'react'

/**
 * Connexion du navigateur (lot DC, mobile, § 3.4 de l'étude) : sert au bandeau « Hors
 * connexion ». Rien n'est stocké sur l'appareil ; les requêtes en échec restent en erreur.
 */
function subscribe(onChange: () => void) {
  window.addEventListener('online', onChange)
  window.addEventListener('offline', onChange)
  return () => {
    window.removeEventListener('online', onChange)
    window.removeEventListener('offline', onChange)
  }
}

export const useOnline = () =>
  useSyncExternalStore(
    subscribe,
    () => navigator.onLine,
    () => true,
  )
