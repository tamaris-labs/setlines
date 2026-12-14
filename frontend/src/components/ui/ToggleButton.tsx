import type { ReactNode } from 'react'

import { cn } from '../../lib/cn'

/**
 * Bouton à deux états, enfoncé ou non (0.7.2, lot 3, cahier § 10) : une option qu'on active ou
 * coupe, un filtre qu'on ajoute (`aria-pressed`). Pour changer de vue, `Segmented` ; pour des
 * rubriques à panneaux, `TabList`.
 * - `chip` (défaut) : pastille de filtre, pleine quand elle est enfoncée ;
 * - `tile` : une tuile (chiffre clé, carte) qui garde sa mise en page, donnée par `className` ;
 *   seuls l'état enfoncé et la cible minimale viennent d'ici.
 */
export function ToggleButton({
  pressed,
  onPressedChange,
  children,
  variant = 'chip',
  className,
  disabled,
  blocked,
  title,
  label,
  describedBy,
}: {
  pressed: boolean
  onPressedChange: (pressed: boolean) => void
  children: ReactNode
  variant?: 'chip' | 'tile'
  className?: string
  disabled?: boolean
  /**
   * Choix qu'on ne peut pas faire ici, mais qu'on doit pouvoir lire (revue des parcours 0.9.2 :
   * réglage figé en démonstration) : texte à pleine encre, `aria-disabled`, le clic ne fait rien.
   * `disabled` grise au contraire tout le contenu.
   */
  blocked?: boolean
  title?: string
  /** Nom accessible quand le contenu ne suffit pas (une icône seule) */
  label?: string
  /** Id du texte qui explique un choix figé (`blocked`), relié par `aria-describedby` (0.9.2) */
  describedBy?: string
}) {
  return (
    <button
      type="button"
      aria-pressed={pressed}
      aria-label={label}
      title={title}
      disabled={disabled}
      aria-disabled={blocked || undefined}
      aria-describedby={describedBy}
      data-pressed={pressed || undefined}
      onClick={() => {
        if (!blocked) onPressedChange(!pressed)
      }}
      className={cn(
        'min-h-[var(--sl-target-min)] disabled:opacity-50',
        blocked && 'cursor-not-allowed',
        variant === 'chip' &&
          cn(
            'inline-flex shrink-0 items-center gap-1.5 rounded-full border px-3 py-1 whitespace-nowrap transition-colors',
            pressed ? 'border-accent bg-accent text-accent-ink' : 'border-line bg-surface text-ink hover:border-line-strong',
          ),
        className,
      )}
    >
      {children}
    </button>
  )
}
