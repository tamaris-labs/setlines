import type { ReactNode } from 'react'
import { createPortal } from 'react-dom'
import { IconPlus } from '@tabler/icons-react'

import { cn } from '../../lib/cn'
import { useKeyboardOpen } from '../../lib/keyboard'
import type { PageAction } from '../../lib/pageActions'
import { useScrollHiddenBars } from '../../lib/scrollBars'
import { toast } from './toast'

/**
 * Action principale d'un écran au téléphone (0.3.2, PR 4, règle validée par l'ergonome et le
 * directeur artistique) : une seule, flottante, en bas à droite au-dessus de la barre du bas.
 * Une création : le « + » rond (libellé court commençant par « + ») ; sinon un bouton allongé,
 * une icône parlante et un verbe court. Le nom accessible est le libellé complet, ou `ariaLabel`
 * quand le libellé porte un compte (« Décider · 3 », 0.8.3).
 * Elle s'efface en descendant, revient en remontant, se cache clavier ouvert. La marge du bas qui
 * la loge est réservée une fois par la coquille (`--sl-fab-space`). L'ordinateur ne l'affiche pas.
 * Désactivée avec un motif (`title`) : elle reste touchable et le toucher dit ce motif, que le
 * survol seul ne montrait pas au doigt (#470, 1.2.0) ; `aria-disabled` l'annonce désactivée.
 */
export function Fab({ action, short, icon }: { action: PageAction; short?: string; icon?: ReactNode }) {
  const away = useScrollHiddenBars(true)
  const typing = useKeyboardOpen()
  const round = short?.startsWith('+') ?? false
  const text = round ? null : (short ?? action.label)
  const content = round ? (
    <IconPlus size={26} stroke={2} aria-hidden="true" />
  ) : (
    <>
      {icon}
      <span>{text}</span>
    </>
  )
  const className = cn(
    'sl-fab fixed right-[var(--sl-fab-inset)] bottom-[var(--sl-fab-bottom)] z-30 flex h-[var(--sl-fab-size)] items-center justify-center gap-2 rounded-full bg-accent font-semibold text-accent-ink no-underline shadow-pop transition-[transform,translate,visibility] duration-200 ease-out hover:bg-accent-hover disabled:bg-sunken disabled:text-muted disabled:shadow-none disabled:ring-1 disabled:ring-line-strong aria-disabled:bg-sunken aria-disabled:text-muted aria-disabled:shadow-none aria-disabled:ring-1 aria-disabled:ring-line-strong motion-reduce:transition-none lg:hidden print:hidden',
    round ? 'w-[var(--sl-fab-size)]' : 'min-w-[var(--sl-fab-size)] px-5',
    away && 'pointer-events-none invisible translate-y-48',
    typing && 'hidden',
  )
  const link = (action.href || action.download) && !action.disabled
  const reason = action.disabled ? action.title : undefined
  const node = link ? (
    <a href={action.download ?? action.href} download={action.download ? '' : undefined} aria-label={action.ariaLabel ?? action.label} title={action.title ?? action.label} className={className} data-fab data-round={round || undefined}>
      {content}
    </a>
  ) : (
    <>
    <button
      type="button"
      aria-label={action.ariaLabel ?? action.label}
      title={action.title ?? action.label}
      disabled={action.disabled && !reason}
      aria-disabled={reason ? true : undefined}
      aria-describedby={reason ? 'sl-fab-reason' : undefined}
      onClick={reason ? () => toast.info(reason) : action.onSelect}
      className={className}
      data-fab
      data-round={round || undefined}
    >
      {content}
    </button>
    {/* Motif lu par le lecteur d'écran, hors du bouton : son texte reste le verbe seul */}
    {reason && <span id="sl-fab-reason" className="sr-only">{reason}</span>}
    </>
  )
  return typeof document === 'undefined' ? node : createPortal(node, document.body)
}
