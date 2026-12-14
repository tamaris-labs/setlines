import type { HTMLAttributes, ReactNode } from 'react'

import { cn } from '../../lib/cn'

/** Cinq tons et un contour (0.7.3, variantes fermées) ; le mot reste toujours écrit */
type Tone = 'neutral' | 'accent' | 'calm' | 'swell' | 'rough' | 'outline'

const tones: Record<Tone, string> = {
  neutral: 'bg-sunken text-ink',
  accent: 'bg-accent-soft text-accent',
  calm: 'bg-calm/12 text-calm',
  swell: 'bg-swell/12 text-swell',
  rough: 'bg-rough/12 text-rough',
  outline: 'border border-line-strong bg-transparent text-ink',
}

/**
 * Signe de forme de l'état de la mer (question 6, 0.7.3) : en Registre, la pastille n'est plus
 * qu'un mot en couleur ; un signe de forme distincte le précède pour qui ne voit pas la teinte.
 * Caché au lecteur d'écran (le mot suffit) et hors Registre (`registre.css`).
 */
const signs: Partial<Record<Tone, string>> = { calm: '●', swell: '▲', rough: '■' }

export function Badge({
  tone = 'neutral',
  children,
  className,
  title,
  sign = true,
}: {
  tone?: Tone
  children: ReactNode
  className?: string
  title?: string
  /** Sans signe : la pastille porte déjà un pictogramme (météo) */
  sign?: boolean
}) {
  return (
    <span
      title={title}
      className={cn('sl-badge inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-[length:var(--sl-text-small)] font-medium', tones[tone], className)}
    >
      {sign && signs[tone] && (
        <span aria-hidden="true" className="sl-badge-sign">
          {signs[tone]}
        </span>
      )}
      {children}
    </span>
  )
}

/** Compteur (non lus, messages d'une tâche) : un nombre dans un rond, sur une icône ou un onglet (0.7.3) */
const countTones = {
  alert: 'bg-rough text-accent-ink font-semibold',
  accent: 'bg-accent-soft text-accent font-data',
  /** Le ton vient de l'appelant (onglet actif ou non) */
  plain: '',
}

/** `md` : le rond de la barre du bas ; `wide` : le compteur d'un onglet ou d'une tâche, plus large */
const countSizes = { sm: 'min-w-4 px-1', md: 'min-w-5 px-1 leading-5', wide: 'min-w-4 px-1.5' }

export function Count({
  tone = 'alert',
  size = 'sm',
  className,
  ...props
}: HTMLAttributes<HTMLSpanElement> & { tone?: keyof typeof countTones; size?: keyof typeof countSizes }) {
  return <span className={cn('sl-count rounded-full text-center text-[length:var(--sl-text-min)]', countSizes[size], countTones[tone], className)} {...props} />
}

export function Kbd({ children }: { children: ReactNode }) {
  return (
    <kbd className="rounded-ui-xs border border-line-strong bg-surface px-1.5 py-px font-data text-[length:var(--sl-text-min)] text-muted">
      {children}
    </kbd>
  )
}
