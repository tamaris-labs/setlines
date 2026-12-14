import { forwardRef, useId, type ButtonHTMLAttributes, type MouseEvent, type ReactNode } from 'react'

import { cn } from '../../lib/cn'

/*
 * Règle d'emploi des variantes (cahier des composants 0.7, § 3.1), tenue par
 * `lib/primaryButtons.test.ts` et `lib/buttonLabels.test.ts` :
 * - primary : l'action principale d'une zone (écran, fenêtre, formulaire), verbe et objet
 *   (« Créer le risque ») ; jamais deux dans la même zone, jamais dans l'en-tête d'une carte ;
 * - secondary : les autres actions d'un écran, d'un en-tête de carte, d'une barre d'outils ;
 *   jamais pour « Annuler » ;
 * - ghost : « Annuler », « Fermer », les actions d'une ligne, les icônes ;
 * - danger : l'irréversible et le retrait d'un accès (une suppression qui va à la corbeille,
 *   dans une ligne, reste un ghost) ;
 * - link : l'action d'une section, en un mot (« + Risque »).
 * Tailles : md dans l'en-tête d'un écran et le pied d'une fenêtre ; sm dans une carte, une ligne,
 * une barre d'outils ; icon et word par IconButton et SectionAction.
 * Un bouton n'est jamais grisé sans motif : busy pendant un envoi, blocked avec sa raison, ou
 * actif et l'envoi montre ce qui manque ; disabled seulement quand rien n'est à expliquer.
 */

type Variant = 'primary' | 'secondary' | 'ghost' | 'danger' | 'link'
type Size = 'md' | 'sm' | 'icon' | 'word'

export interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: Variant
  size?: Size
  /** Envoi en cours : le bouton garde son libellé et sa largeur, montre qu'il travaille */
  busy?: boolean
  /** Libellé pendant l'envoi, seulement quand il doit changer (« Import en cours… ») */
  busyLabel?: string
  /** Pourquoi l'action est bloquée pour l'instant : la phrase s'affiche, visible au doigt */
  blocked?: string
  /** La raison de `blocked` à côté du bouton (en-tête) plutôt que dessous (pied, formulaire) */
  reasonBeside?: boolean
}

const variants: Record<Variant, string> = {
  primary: 'bg-accent text-accent-ink hover:bg-accent-hover font-semibold disabled:border disabled:border-line disabled:bg-sunken disabled:text-muted aria-disabled:not-data-busy:border aria-disabled:not-data-busy:border-line aria-disabled:not-data-busy:bg-sunken aria-disabled:not-data-busy:text-muted',
  secondary: 'bg-surface text-ink border border-line-strong hover:bg-sunken disabled:border-line disabled:text-muted data-blocked:border-line data-blocked:text-muted',
  ghost: 'bg-transparent text-ink hover:bg-sunken disabled:opacity-50 data-blocked:text-muted',
  danger: 'bg-transparent text-danger border border-danger/40 hover:bg-danger/10 disabled:opacity-50 data-blocked:border-line data-blocked:text-muted',
  /** Action de section (rc.18, lot RK) : un mot en couleur, sans cadre ; contraste vérifié dans registre.test.ts */
  link: 'bg-transparent text-accent hover:bg-sunken font-semibold disabled:opacity-50 data-blocked:text-muted',
}

const sizes: Record<Size, string> = {
  md: 'h-control px-4 gap-2',
  sm: 'h-[max(var(--sl-target-min),calc(var(--sl-control-h)-8px))] px-3 gap-1.5 text-[length:var(--sl-text-small)]',
  icon: 'h-control w-control justify-center',
  /** Un mot : 32 px à l'ordinateur, la cible tactile (44 px) au téléphone */
  word: 'min-h-[max(var(--sl-target-min),2rem)] px-2 gap-1.5 text-[length:var(--sl-text-small)]',
}

/** Indicateur discret d'un envoi : immobile si le système demande moins de mouvement */
function Spinner() {
  return <span aria-hidden="true" className="sl-busy size-[1em] shrink-0 animate-spin rounded-full border-2 border-current border-r-transparent motion-reduce:animate-none" />
}

export const Button = forwardRef<HTMLButtonElement, ButtonProps>(function Button(
  { variant = 'secondary', size = 'md', className, type = 'button', busy = false, busyLabel, blocked, reasonBeside = false, onClick, children, ...props },
  ref,
) {
  const reasonId = useId()
  const inert = busy || Boolean(blocked)
  // Un bouton en cours ou bloqué garde le focus et ignore le clic (et l'envoi du formulaire)
  const click = (e: MouseEvent<HTMLButtonElement>) => {
    if (inert) {
      e.preventDefault()
      return
    }
    onClick?.(e)
  }
  const describedBy = [props['aria-describedby'], blocked ? reasonId : undefined].filter(Boolean).join(' ') || undefined
  const button = (
    <button
      ref={ref}
      type={type}
      className={cn(
        'inline-flex shrink-0 items-center justify-center rounded-ui-sm whitespace-nowrap transition-colors',
        'disabled:pointer-events-none data-blocked:cursor-not-allowed data-busy:cursor-progress',
        variants[variant],
        sizes[size],
        className,
      )}
      {...props}
      aria-busy={busy || undefined}
      aria-disabled={inert || props['aria-disabled'] || undefined}
      aria-describedby={describedBy}
      data-busy={busy || undefined}
      data-blocked={blocked ? true : undefined}
      onClick={click}
    >
      {busy && <Spinner />}
      {busy && busyLabel ? busyLabel : children}
    </button>
  )
  if (!blocked) return button
  return (
    <span className={cn('inline-flex max-w-full gap-1', reasonBeside ? 'flex-row flex-wrap items-center gap-x-2 max-sm:[&>.sl-blocked-reason]:basis-full' : 'flex-col items-end max-sm:items-start')}>
      {button}
      <span id={reasonId} className="sl-blocked-reason text-[length:var(--sl-text-small)] text-muted whitespace-normal">{blocked}</span>
    </span>
  )
})

/**
 * Bouton icône (cahier 0.7, § 3.3) : il remplace les « × », « ✕ », « ‹ », « › » et « + » écrits
 * en caractères. `label` est le nom accessible et la bulle : le geste entier, « Supprimer le risque ».
 */
export const IconButton = forwardRef<HTMLButtonElement, {
  label: string
  icon: ReactNode
  variant?: 'ghost' | 'secondary' | 'danger'
  size?: 'md' | 'sm'
} & Omit<ButtonHTMLAttributes<HTMLButtonElement>, 'aria-label' | 'children'>>(function IconButton(
  { label, icon, variant = 'ghost', size = 'md', className, ...props },
  ref,
) {
  return (
    <Button
      ref={ref}
      variant={variant}
      size="icon"
      aria-label={label}
      title={props.title ?? label}
      className={cn('min-h-[var(--sl-target-min)] min-w-[var(--sl-target-min)] p-0 [&_svg]:size-5', size === 'sm' && 'h-[max(var(--sl-target-min),2rem)] w-[max(var(--sl-target-min),2rem)]', className)}
      {...props}
    >
      <span aria-hidden="true" className="inline-flex items-center justify-center">{icon}</span>
    </Button>
  )
})

/**
 * Bascule d'affichage (revue du design, 0.1.18) : le bouton plein reste à l'action principale de
 * l'écran. Une bascule active se lit à sa coche et à son cadre, pas à la couleur d'action.
 */
export function ToggleButton({ pressed, className, children, ...props }: Omit<ButtonProps, 'variant' | 'size'> & { pressed: boolean }) {
  return (
    <Button size="sm" variant="secondary" aria-pressed={pressed} className={cn(pressed && 'border-ink bg-sunken font-semibold', className)} {...props}>
      {pressed && <span aria-hidden="true">✓</span>}
      {children}
    </Button>
  )
}

/** Lien présenté comme un bouton (navigation) : jamais de bouton dans un lien. */
export function linkButton(variant: Variant = 'secondary', size: Size = 'md') {
  return cn(
    'inline-flex shrink-0 items-center rounded-ui-sm whitespace-nowrap no-underline transition-colors',
    variants[variant],
    sizes[size],
  )
}

/**
 * Action d'une section, sur la ligne de son titre : « + Risque » (rc.18, lot RK, règle 3). Le nom
 * accessible dit le geste entier (« Ajouter un risque ») et contient le mot affiché.
 */
export function SectionAction({ word, full, onClick, disabled }: { word: string; full: string; onClick: () => void; disabled?: boolean }) {
  return (
    <Button variant="link" size="word" aria-label={full} title={full} disabled={disabled} onClick={onClick}>
      <span aria-hidden="true">+</span>
      {word}
    </Button>
  )
}
