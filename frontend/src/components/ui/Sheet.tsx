import * as RadixDialog from '@radix-ui/react-dialog'
import { useRef, useState, type ReactNode } from 'react'

import { cn } from '../../lib/cn'
import { tr } from '../../lib/i18n'
import { DIALOG_CLOSE } from './dialogClasses'
import { onToaster, useFocusOrigin } from './focusOrigin'

/**
 * Feuille du bas, téléphone et tablette seulement. Elle s'ouvre d'emblée à sa taille finale
 * (demande du propriétaire, 04/12 : « pourquoi pas agrandit d entree ? ») : plus de cran moyen ni
 * de hauteur animée, la feuille monte du bas par `transform` seul (`.sl-sheet`, registre.css).
 * La poignée sert au geste : tirée vers le bas, elle ferme. Fermer reste possible par la croix,
 * Échap ou un appui dehors. Au-dessus du clavier, elle suit `--sl-keyboard-inset` (lib/keyboard).
 * Sur ordinateur, les écrans gardent leur fenêtre (`DialogContent`), inchangée.
 */
export function BottomSheet({
  open,
  onClose,
  title,
  description,
  children,
  fit = false,
  flush = false,
}: {
  open: boolean
  onClose: () => void
  title: string
  description?: ReactNode
  children: ReactNode
  /** Feuille à la hauteur de son contenu (une courte liste), au plus la grande taille */
  fit?: boolean
  /** Contenu bord à bord (listes, sections à filet) : la feuille ne pose pas sa marge. Sinon
   *  elle pose elle-même la marge du contenu, une fois pour tous les appelants (0.6.9) */
  flush?: boolean
}) {
  // Focus rendu au bouton d'origine à la fermeture (cahier 0.7, § 2.4)
  const restoreFocus = useFocusOrigin(open)
  const [drag, setDrag] = useState(0)
  const start = useRef<{ y: number; t: number } | null>(null)
  const sheet = useRef<HTMLDivElement>(null)
  const release = (y: number) => {
    const from = start.current
    start.current = null
    setDrag(0)
    if (!from) return
    if (shouldClose(y - from.y, performance.now() - from.t, sheet.current?.offsetHeight ?? 0)) onClose()
  }
  return (
    <RadixDialog.Root open={open} onOpenChange={(o) => !o && onClose()}>
      <RadixDialog.Portal>
        <RadixDialog.Overlay className="sl-overlay fixed inset-0 z-60 bg-overlay" />
        <RadixDialog.Content
          ref={sheet}
          data-sheet={fit ? 'fit' : 'large'}
          // Un appui sur une notification (« Annuler ») ne ferme pas la feuille
          onPointerDownOutside={(e) => {
            if (onToaster(e)) e.preventDefault()
          }}
          onInteractOutside={(e) => {
            if (onToaster(e)) e.preventDefault()
          }}
          onCloseAutoFocus={restoreFocus}
          style={drag > 0 ? { transform: `translateY(${drag}px)` } : undefined}
          className={cn(
            'sl-sheet fixed inset-x-0 bottom-[var(--sl-keyboard-inset,0px)] z-70 flex flex-col rounded-t-ui border-t border-line bg-surface text-ink shadow-pop',
            fit ? 'max-h-[var(--sl-sheet-h)]' : 'h-[var(--sl-sheet-h)]',
          )}
        >
          {/* La poignée ne sert qu'au geste : la croix est le seul bouton pour fermer */}
          <div
            aria-hidden="true"
            data-sheet-handle=""
            onPointerDown={(e) => {
              start.current = { y: e.clientY, t: performance.now() }
              e.currentTarget.setPointerCapture?.(e.pointerId)
            }}
            onPointerMove={(e) => start.current && setDrag(Math.max(0, e.clientY - start.current.y))}
            onPointerUp={(e) => release(e.clientY)}
            onPointerCancel={() => ((start.current = null), setDrag(0))}
            className="flex h-[var(--sl-target-min)] w-full shrink-0 touch-none items-center justify-center"
          >
            <span className="h-1 w-10 rounded-full bg-line-strong" />
          </div>
          <div className="flex shrink-0 items-start gap-2 border-b border-line px-4 pb-3">
            <div className="flex min-w-0 flex-1 flex-col gap-1">
              <RadixDialog.Title className="m-0 text-[length:var(--sl-dialog-title)] leading-tight font-display-style">{title}</RadixDialog.Title>
              {description ? (
                <RadixDialog.Description className="m-0 text-[length:var(--sl-text-min)] text-muted">{description}</RadixDialog.Description>
              ) : (
                <RadixDialog.Description className="sr-only">{title}</RadixDialog.Description>
              )}
            </div>
            {/* Fermer : une croix de 44 px, comme les fenêtres (cahier 0.7, § 2.4) */}
            <RadixDialog.Close aria-label={tr('Fermer')} className={DIALOG_CLOSE.replace('-mt-2.5 -mr-3.5', '-mt-2 -mr-2')}>
              <svg aria-hidden="true" viewBox="0 0 16 16" width="16" height="16" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round">
                <path d="M4 4l8 8M12 4l-8 8" />
              </svg>
            </RadixDialog.Close>
          </div>
          <div className="min-h-0 flex-1 overflow-y-auto overscroll-contain pb-[var(--sl-safe-bottom)]">
            {flush ? children : <div className="px-4 py-4">{children}</div>}
          </div>
        </RadixDialog.Content>
      </RadixDialog.Portal>
    </RadixDialog.Root>
  )
}

/** Tirée vers le bas au-delà de 30 % de sa hauteur, ou d'un geste rapide, la feuille se ferme. */
export function shouldClose(dy: number, ms: number, height: number): boolean {
  if (dy <= 8) return false
  return dy > Math.max(60, height * 0.3) || dy / Math.max(ms, 1) > 0.5
}
