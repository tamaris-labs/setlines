import * as RadixDialog from '@radix-ui/react-dialog'
import { type ReactNode } from 'react'

import { cn } from '../../lib/cn'
import { tr } from '../../lib/i18n'
import { CodedName } from './CodeMark'
import { CENTERED_DIALOG, DIALOG_CLOSE, DIALOG_FOOTER, SIDE_DIALOG } from './dialogClasses'
import { onToaster, useFocusOrigin } from './focusOrigin'

export const Dialog = RadixDialog.Root
export const DialogTrigger = RadixDialog.Trigger
export const DialogClose = RadixDialog.Close

export function DialogContent({
  title,
  description,
  children,
  className,
  side = false,
  flush = false,
  wide = false,
  code,
}: {
  title: string
  /** Code court de l'objet de la fiche (1.2.0) : devant le titre, sur deux lignes au plus */
  code?: string | null
  description?: ReactNode
  children: ReactNode
  className?: string
  /** Panneau à droite (fiche de travail) : l'écran d'origine reste visible à côté */
  side?: boolean
  /** Fiche faite de sections bord à bord (tâche) : ni marge intérieure, ni marge sous l'en-tête */
  flush?: boolean
  /** Fenêtre centrée large (aperçu d'un import, tableau) : la largeur d'un formulaire de page */
  wide?: boolean
}) {
  // Focus rendu au bouton d'origine (règle des panneaux, 0.6.5), utilitaire partagé avec la coque
  const restoreFocus = useFocusOrigin()
  return (
    <RadixDialog.Portal>
      {/* Au-dessus de l'en-tête mobile (z-50) et du volet de navigation */}
      <RadixDialog.Overlay className={cn('sl-overlay fixed inset-0 z-60', side ? 'bg-overlay/40' : 'bg-overlay')} />
      <RadixDialog.Content
        // Un clic sur une notification (« Annuler ») ne ferme pas la fenêtre
        onPointerDownOutside={(e) => {
          if (onToaster(e)) e.preventDefault()
        }}
        onCloseAutoFocus={restoreFocus}
        // Un bouton marqué `data-autofocus` (« Garder » d'une garde) prend le focus à l'ouverture,
        // même sur une fenêtre empilée, dont le piège reprendrait l'autoFocus de React
        onOpenAutoFocus={(e) => {
          const own = (e.currentTarget as HTMLElement | null)?.querySelector<HTMLElement>('[data-autofocus]')
          if (own) {
            e.preventDefault()
            own.focus()
          }
        }}
        onInteractOutside={(e) => {
          if (onToaster(e)) e.preventDefault()
        }}
        className={cn(
          side
            ? SIDE_DIALOG
            : CENTERED_DIALOG,
          flush && 'p-0',
          wide && !side && 'w-[min(var(--sl-form-max),calc(100vw-32px))]',
          className,
        )}
      >
        {/* En-tête fixé (cahier 0.7, § 2.4) : le titre reste visible quand le contenu défile ;
            la croix, 44 px pour le doigt, est alignée sur sa première ligne */}
        <div className={cn('sl-dialog-head sticky top-0 z-20 flex items-start gap-2 bg-surface px-5 pt-5 pb-2', flush ? 'border-b border-line' : '-mx-5 -mt-5 mb-4')}>
          <div className="flex min-w-0 flex-1 flex-col gap-1">
            <RadixDialog.Title className="m-0 text-[length:var(--sl-dialog-title)] leading-tight font-display-style">{code ? <CodedName code={code} name={title} lines={2} /> : title}</RadixDialog.Title>
            {description ? (
              <RadixDialog.Description className="m-0 text-muted">{description}</RadixDialog.Description>
            ) : (
              <RadixDialog.Description className="sr-only">{title}</RadixDialog.Description>
            )}
          </div>
          {/* Fermer, visible et assez grand pour le doigt (Échap et le clic dehors restent possibles) */}
          <RadixDialog.Close
            aria-label={tr('Fermer')}
            className={DIALOG_CLOSE}
          >
            <svg aria-hidden="true" viewBox="0 0 16 16" width="16" height="16" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round">
              <path d="M4 4l8 8M12 4l-8 8" />
            </svg>
          </RadixDialog.Close>
        </div>
        {children}
      </RadixDialog.Content>
    </RadixDialog.Portal>
  )
}

/**
 * Pied d'un panneau ou d'une fenêtre (règle des panneaux, 0.6.5) : collé en bas, il garde le
 * bouton plein visible quand le formulaire défile.
 */
export function DialogFooter({ children, className }: { children: ReactNode; className?: string }) {
  return <div className={cn(DIALOG_FOOTER, className)}>{children}</div>
}
