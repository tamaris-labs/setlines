import { createContext, useContext, useId, useState, type HTMLAttributes, type ReactNode } from 'react'

import { cn } from '../../lib/cn'
import { tr } from '../../lib/i18n'

/**
 * Carte (0.7.3, variantes fermées) : `box`, un cadre au rayon commun (`--sl-radius`) ; `plain`,
 * sans cadre ni fond, comme le style Registre partout. `pad="md"` pose la marge commune, que
 * Registre aplatit comme les autres : une carte ne pose plus ses marges à la main.
 */
/**
 * Classes de la carte quand l'élément n'est pas un `div` (section, liste, pli) : le même cadre que
 * `Card`, aplati en Registre (0.7.3). Une carte ne recopie plus son cadre à la main.
 */
export const cardBox = 'sl-card rounded-ui border border-line bg-surface'

/**
 * Petite carte d'un élément dans une liste ou un tableau (carte du Kanban, quadrant, ligne d'une
 * séance) : rayon court, jamais aplatie, car elle se distingue de ses voisines (0.7.3).
 */
export const itemBox = 'rounded-ui-sm border border-line bg-surface'

export function Card({
  className,
  variant = 'box',
  pad,
  ...props
}: HTMLAttributes<HTMLDivElement> & { variant?: 'box' | 'plain'; pad?: 'none' | 'md' }) {
  return (
    <div
      data-variant={variant === 'plain' ? 'plain' : undefined}
      className={cn(variant === 'box' ? cardBox : 'sl-card border-0 bg-transparent', pad === 'md' && 'sl-card-pad p-4', className)}
      {...props}
    />
  )
}

/**
 * Aide sur demande (revue du design, 0.1.18, règle 8) : sous un titre, un résultat ; le mode de
 * calcul et les gestes passent derrière « ? ». Le texte s'ouvre sous le titre, sans fenêtre.
 */
export function HelpHint({ label, children, className }: { label: string; children: ReactNode; className?: string }) {
  const [open, setOpen] = useState(false)
  const id = useId()
  return (
    <>
      <button
        type="button"
        aria-expanded={open}
        aria-controls={id}
        aria-label={tr('Aide : {label}', { label })}
        onClick={() => setOpen((v) => !v)}
        className={cn(
          'sl-help-hint inline-flex h-[max(1.25rem,var(--sl-target-min))] min-w-5 items-center justify-center bg-transparent p-0 text-muted hover:text-ink',
          className,
        )}
      >
        <span aria-hidden="true" className={cn('inline-flex h-5 w-5 items-center justify-center rounded-full border text-[length:var(--sl-text-min)] font-semibold', open ? 'border-ink text-ink' : 'border-line-strong')}>
          ?
        </span>
      </button>
      {open && (
        <p id={id} className="sl-help-text m-0 basis-full text-[length:var(--sl-text-small)] text-muted">
          {children}
        </p>
      )}
    </>
  )
}

/**
 * Vrai dans un pli dont le résumé porte déjà le titre et le compte (accueil, 0.5.4) : la carte ne
 * les répète pas, seules ses actions restent.
 */
export const InFold = createContext(false)

/**
 * En-tête de carte. Au téléphone et sur tablette (retour du 1er novembre), le sous-titre explicatif
 * disparaît sauf `mobileSubtitle` : le titre et son nombre suffisent, l'écran reste court.
 */
export function CardHeader({
  title,
  subtitle,
  help,
  actions,
  count,
  mobileSubtitle,
  mobileHidden,
}: {
  title: string
  subtitle?: ReactNode
  /** Explication (calcul, geste) : derrière « ? », à côté du titre, sur tous les écrans. */
  help?: ReactNode
  actions?: React.ReactNode
  /** Nombre d'éléments de la carte, à côté du titre. */
  count?: number
  /** Garder le sous-titre au téléphone : il porte une information, pas une explication. */
  mobileSubtitle?: boolean
  /** Pas de titre au téléphone : l'onglet actif le dit déjà. */
  mobileHidden?: boolean
}) {
  const folded = useContext(InFold)
  if (folded) {
    if (!actions && !help && !subtitle) return null
    return (
      <div className={cn('sl-card-header flex flex-wrap items-start justify-between gap-3 border-b border-line px-5 py-2', !actions && !help && !mobileSubtitle && 'max-lg:hidden')}>
        <h2 className="sr-only">{title}</h2>
        {subtitle && <p className={cn('m-0 text-muted', !mobileSubtitle && 'max-lg:hidden')}>{subtitle}</p>}
        {help && <HelpHint label={title}>{help}</HelpHint>}
        {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
      </div>
    )
  }
  return (
    <div className={cn('sl-card-header flex flex-wrap items-start justify-between gap-3 border-b border-line px-5 py-4 max-lg:py-3', mobileHidden && 'max-lg:hidden')}>
      <div className="flex min-w-0 flex-col gap-0.5">
        <h2 className="m-0 flex flex-wrap items-center gap-x-2 text-[length:var(--sl-card-title)] font-display-style">
          <span className="flex items-baseline gap-2">
            {title}
            {count !== undefined && <span className="font-data text-[length:var(--sl-text-min)] font-normal text-muted">{count}</span>}
          </span>
          {help && <HelpHint label={title} className="font-normal">{help}</HelpHint>}
        </h2>
        {subtitle && <p className={cn('m-0 text-muted', !mobileSubtitle && 'max-lg:hidden')}>{subtitle}</p>}
      </div>
      {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
    </div>
  )
}
