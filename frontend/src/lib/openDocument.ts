/**
 * Ouvrir un document (0.8.5, retour du téléphone A1) : une seule façon de le faire, partout.
 *
 * Dans le navigateur, un document s'ouvre dans un nouvel onglet, comme avant. Dans l'application
 * installée (`standalone`), un nouvel onglet reste dans la fenêtre de l'application, sans barre ni
 * retour : on ne pouvait plus la quitter sans fermer l'application. Là, une image s'ouvre dans un
 * aperçu de l'application, qui se ferme par « Fermer » et par le retour du téléphone ; les autres
 * documents (PDF compris : le serveur interdit de les afficher dans un cadre) se téléchargent et
 * s'ouvrent dans l'application du téléphone, d'où le retour ramène ici.
 */
import { standalone } from './pwa'

export interface Doc {
  url: string
  filename: string
}

const IMAGE = /\.(png|jpe?g|gif|webp)$/i

/** Une image : seul type affiché dans l'aperçu de l'application installée. */
const isImage = (filename: string) => IMAGE.test(filename)

/**
 * Seules les adresses de l'API s'ouvrent (panel sécurité de la 0.8.5) : un chemin `/api/…` de
 * l'application, jamais une autre origine ni un `javascript:`. Toutes les adresses de documents
 * viennent aujourd'hui du serveur sous cette forme ; la garde tient si l'une d'elles change.
 */
export const apiUrl = (url: string) => (url.startsWith('/api/') ? url : undefined)

/** Le document s'affiche (onglet, aperçu) ou se télécharge : « Aperçu » n'est juste que dans le premier cas (panel de la 0.8.5). */
export const opensInPlace = (filename: string, installed = standalone()) => !installed || isImage(filename)

let show: ((d: Doc) => void) | null = null

/** Branché par `DocumentViewerHost`, monté une fois dans la coque. */
export function onShowDocument(fn: ((d: Doc) => void) | null) {
  show = fn
}

function download(d: Doc) {
  const a = document.createElement('a')
  a.href = d.url
  a.download = d.filename
  a.rel = 'noopener'
  document.body.appendChild(a)
  a.click()
  a.remove()
}

/** Ouvre un document selon le cadre : nouvel onglet, aperçu de l'application ou téléchargement. */
export function openDocument(d: Doc, installed = standalone()): void {
  if (!apiUrl(d.url)) return
  if (!installed) {
    window.open(d.url, '_blank', 'noopener')
    return
  }
  if (isImage(d.filename) && show) show(d)
  else download(d)
}
