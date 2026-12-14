import { useEffect, useRef, useState, type AnchorHTMLAttributes, type ReactNode } from 'react'

import { Dialog, DialogContent } from './ui/Dialog'
import { apiUrl, openDocument, onShowDocument, type Doc } from '../lib/openDocument'
import { standalone } from '../lib/pwa'
import { NewTabHint } from './ui/NewTabHint'

/**
 * Lien vers un document (0.8.5, A1) : seul endroit où un document s'ouvre par `target="_blank"`
 * (test de garde de `DocumentLink.test.tsx`), et seulement vers l'API (`apiUrl`). Dans
 * l'application installée, le clic passe par `openDocument` : aperçu ou téléchargement, jamais
 * une fenêtre sans retour.
 */
export function DocumentLink({
  url,
  filename,
  children,
  ...props
}: Doc & { children: ReactNode } & Omit<AnchorHTMLAttributes<HTMLAnchorElement>, 'href' | 'target' | 'rel'>) {
  return (
    <a
      {...props}
      href={apiUrl(url)}
      target="_blank"
      rel="noopener noreferrer"
      onClick={(e) => {
        props.onClick?.(e)
        if (e.defaultPrevented || !standalone()) return
        e.preventDefault()
        openDocument({ url, filename }, true)
      }}
    >
      {children}
      {!standalone() && <NewTabHint />}
    </a>
  )
}

/**
 * Aperçu d'une image dans l'application installée. Ouvrir pose une entrée d'historique : le retour
 * du téléphone ferme l'aperçu sans quitter l'écran ; « Fermer », Échap et le clic dehors reviennent
 * aussi en arrière, pour ne pas laisser d'entrée orpheline. Pendant ce retour, une autre image
 * n'ouvre rien : le `popstate` attendu la fermerait aussitôt (panel front de la 0.8.5) ; sans
 * `popstate` sous une seconde, l'aperçu se ferme quand même.
 */
export function DocumentViewerHost() {
  const [doc, setDoc] = useState<Doc | null>(null)
  const pushed = useRef(false)
  const closing = useRef<number | null>(null)

  useEffect(() => {
    onShowDocument((d) => {
      if (closing.current !== null) return
      window.history.pushState({ ...(window.history.state ?? {}), slDocument: true }, '')
      pushed.current = true
      setDoc(d)
    })
    const back = () => {
      if (closing.current !== null) window.clearTimeout(closing.current)
      closing.current = null
      if (!pushed.current) return
      pushed.current = false
      setDoc(null)
    }
    window.addEventListener('popstate', back)
    return () => {
      onShowDocument(null)
      window.removeEventListener('popstate', back)
      if (closing.current !== null) window.clearTimeout(closing.current)
    }
  }, [])

  return (
    <Dialog
      open={doc !== null}
      onOpenChange={(open) => {
        if (open) return
        if (!pushed.current) setDoc(null)
        else if (closing.current === null) {
          window.history.back()
          closing.current = window.setTimeout(() => {
            closing.current = null
            pushed.current = false
            setDoc(null)
          }, 1000)
        }
      }}
    >
      {doc && (
        <DialogContent title={doc.filename}>
          <img src={doc.url} alt={doc.filename} className="mx-auto block max-h-[var(--sl-viewer-max-h)] max-w-full object-contain" />
        </DialogContent>
      )}
    </Dialog>
  )
}
