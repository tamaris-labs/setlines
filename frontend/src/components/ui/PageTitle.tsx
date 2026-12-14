import { createContext, useContext, useEffect, type ReactNode } from 'react'
import { createPortal } from 'react-dom'

import { FavoriteStar } from './FavoriteStar'
import { QuickCreateHeader } from '../QuickCreateFallback'
import { useMobile } from '../../lib/breakpoint'
import { helpHref } from '../../lib/helpLink'
import { cn } from '../../lib/cn'
import { tr } from '../../lib/i18n'
import { parentOf, useRoute, type Parent } from '../../lib/router'
import { backToParent } from './BackLink'

/** Emplacement de l'en-tête de 48 px des écrans globaux, fourni par la coquille (lot CQ). */
export const ScreenBarSlot = createContext<HTMLElement | null>(null)

/** Parent donné par l'écran quand la route ne le dit pas (une séance : son projet), pour la barre
 *  du haut du téléphone ; fourni par la coquille (0.7.2) */
export const ParentSlot = createContext<((parent: Parent | null) => void) | null>(null)

/** Emplacement des actions de l'écran dans la barre du haut du téléphone, sur la ligne du titre. */
export const MobileBarSlot = createContext<HTMLElement | null>(null)

/**
 * Titre d'écran : la fonction en titre, la signature surf à côté en petites capitales
 * (arbitrage A5, option B). Le titre reprend le libellé du menu : un seul nom par écran.
 *
 * Lot CQ : le titre se place dans l'en-tête unique de 48 px, fixé au défilement, au même
 * endroit sur tous les écrans, avec l'étoile de favori. Sans coquille (tests), il reste en place.
 */
export function PageTitle({ title, titleNode, sig, actions, parent: given }: { title: string; titleNode?: ReactNode; sig?: string; size?: 'lg' | 'md'; actions?: ReactNode; parent?: Parent }) {
  const slot = useContext(ScreenBarSlot)
  const mobileSlot = useContext(MobileBarSlot)
  const route = useRoute()
  const mobile = useMobile()
  // Écran de détail (0.7.2, option A du propriétaire) : le fil « Demandes › titre » dans la barre,
  // comme un projet ; au téléphone, la barre du haut porte « ‹ Demandes » et le titre entier est
  // dans la page
  const parent = given ?? (route.page.startsWith('project') ? null : parentOf(route))
  const tell = useContext(ParentSlot)
  const href = given?.href
  const label = given?.label
  useEffect(() => {
    if (!tell || !href || !label) return
    tell({ href, label })
    return () => tell(null)
  }, [tell, href, label])
  const heading = (
    <h1
      className={cn(
        'm-0 flex min-w-0 items-baseline gap-2 font-display-style text-ink print:not-sr-only',
        parent ? 'text-[length:var(--sl-text)] font-semibold max-lg:text-[length:var(--sl-page-title)] max-lg:leading-tight' : 'text-[length:var(--sl-page-title)] max-lg:sr-only',
      )}
    >
      <span className={cn('min-w-0', parent ? 'truncate max-lg:whitespace-normal' : 'truncate')} title={title}>{titleNode ?? title}</span>
      {sig && (
        <span className="sl-sig shrink-0 text-[length:var(--sl-text-min)] font-semibold tracking-[0.12em] text-accent uppercase">
          <span className="sr-only"> · </span>
          {sig}
        </span>
      )}
    </h1>
  )
  const content = (
    <>
      {/* Au téléphone (rc.8), le titre d'un écran du menu est déjà dans la barre du haut : celui-ci
          reste pour les lecteurs d'écran, et l'en-tête n'apparaît que s'il porte des actions */}
      {parent ? (
        <nav aria-label={tr('Fil d\'Ariane')} className="flex min-w-0 flex-1 items-center">
          <ol className="m-0 flex min-w-0 list-none items-center gap-1.5 p-0">
            <li className="shrink-0 max-lg:hidden">
              <a href={parent.href} onClick={(e) => backToParent(e, parent.href)} className="text-muted no-underline hover:text-ink hover:underline">
                {parent.label}
              </a>
            </li>
            <li aria-hidden="true" className="shrink-0 text-muted max-lg:hidden">›</li>
            <li aria-current="page" className="min-w-0">
              {heading}
            </li>
          </ol>
        </nav>
      ) : (
        heading
      )}
      {!route.id && <span className="contents max-lg:hidden print:hidden"><FavoriteStar projectId={null} view={route.page} label={title} /></span>}
      {helpHref(route.page) && (
        <a
          href={helpHref(route.page) ?? undefined}
          aria-label={tr('Aide sur cet écran')}
          title={tr('Aide sur cet écran')}
          className="inline-flex size-6 shrink-0 items-center justify-center rounded-full border border-line-strong text-[length:var(--sl-text-min)] font-semibold text-muted no-underline hover:bg-sunken hover:text-ink max-lg:hidden print:hidden"
        >
          ?
        </a>
      )}
      {/* Saisie rapide (0.4.1) : à l'ordinateur, « + Nouvelle tâche » à la place de l'action principale
          quand l'écran n'en a pas */}
      {(actions || !mobile) && !(mobile && mobileSlot) && (
        <div className="ml-auto flex shrink-0 flex-wrap items-center gap-2 empty:hidden max-lg:ml-0">
          {actions}
          {!mobile && <QuickCreateHeader />}
        </div>
      )}
      {actions && mobile && mobileSlot && createPortal(actions, mobileSlot)}
    </>
  )
  return slot ? createPortal(content, slot) : <div className="flex items-center gap-2">{content}</div>
}
