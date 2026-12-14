/**
 * Annonce pressante aux lecteurs d'écran (0.7.2) : la zone des notifications est polie, une
 * erreur ne doit pas passer inaperçue. La zone `#sl-alerte` est posée par `App.tsx`.
 */
export function announceAlert(message: string) {
  const zone = typeof document === 'undefined' ? null : document.getElementById('sl-alerte')
  if (!zone) return
  zone.textContent = ''
  window.setTimeout(() => {
    zone.textContent = message
  }, 50)
}
