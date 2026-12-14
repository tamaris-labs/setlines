import type { ReactNode } from 'react'

import { cn } from '../../lib/cn'
import { useCountUp } from '../../lib/motion'
import { useScrollFade } from '../../lib/scrollFade'

type Tone = 'calm' | 'swell' | 'rough'

const toneText: Record<Tone, string> = { calm: 'text-calm', swell: 'text-swell', rough: 'text-rough' }

/**
 * Relevé de chiffres d'un écran : une ligne entre filets dans le style Registre, des tuiles sinon ;
 * `variant="tiles"` garde les tuiles dans tous les styles (0.7.3).
 */
export function Metrics({ label, children, className, variant }: { label: string; children: ReactNode; className?: string; variant?: 'tiles' }) {
  // Un relevé qui déborde (tuiles d'un autre style) dit par un fondu qu'il continue (0.3.0, lot 1) ;
  // au téléphone, le style Registre le range sur deux colonnes (0.8.0)
  const fade = useScrollFade<HTMLElement>()
  return (
    <section role="region" tabIndex={0} aria-label={label} ref={fade} data-variant={variant} className={cn('sl-metrics', className)}>
      {children}
    </section>
  )
}

/** Chiffre entier de plus de 10 : il défile en 500 ms, une fois par session (lot 4, 0.3.1). */
function Counted({ label, n, text }: { label: string; n: number; text: string }) {
  const v = useCountUp(n, label)
  // Le chiffre final reste celui que lisent les lecteurs d'écran ; seul le rendu à l'œil défile
  if (v === n) return <>{text}</>
  return (
    <>
      <span aria-hidden="true">{v}</span>
      <span className="sr-only">{text}</span>
    </>
  )
}

/** Valeur d'un chiffre : un entier devient compteur, le reste s'affiche tel quel */
function shown(label: string, value: ReactNode): ReactNode {
  const text = typeof value === 'number' ? String(value) : typeof value === 'string' ? value : null
  return text !== null && /^\d+$/.test(text) ? <Counted label={label} n={Number(text)} text={text} /> : value
}

export function Metric({
  label,
  short,
  value,
  note,
  tone,
  noteClass,
  href,
  hrefTitle,
}: {
  label: string
  /** Libellé court au téléphone. */
  short?: string
  value: ReactNode
  /** Précision sous le chiffre ; à l'ordinateur seulement dans le style Registre. */
  note?: ReactNode
  tone?: Tone
  noteClass?: string
  /** P12 (0.1.20) : un clic sur le chiffre ouvre la liste qu'il compte, déjà filtrée */
  href?: string
  hrefTitle?: string
}) {
  return (
    <div className="sl-metric">
      {href ? (
        <a href={href} title={hrefTitle} className={cn('sl-metric-value text-inherit no-underline hover:underline', tone && toneText[tone])}>{shown(label, value)}</a>
      ) : (
        <span className={cn('sl-metric-value', tone && toneText[tone])}>{shown(label, value)}</span>
      )}
      {short ? (
        <span className="sl-metric-label">
          <span className="max-lg:hidden">{label}</span>
          <span className="lg:hidden">{short}</span>
        </span>
      ) : (
        <span className="sl-metric-label">{label}</span>
      )}
      {note && <span className={cn('sl-metric-note', noteClass)}>{note}</span>}
    </div>
  )
}
