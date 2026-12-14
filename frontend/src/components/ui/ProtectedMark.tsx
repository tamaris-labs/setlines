import { cn } from '../../lib/cn'

/**
 * Date protégée : un losange d'encre, pas une couleur (#311, DES-02). L'orangé reste à la houle ;
 * une date protégée menacée garde son losange rouge.
 */
export function ProtectedMark({ label, className }: { label?: string; className?: string }) {
  return (
    <span className={cn('inline-flex shrink-0 items-center gap-1 text-[length:var(--sl-text-min)] font-medium text-ink', className)}>
      <span aria-hidden="true" className="inline-block size-2 rotate-45 border-[1.5px] border-ink bg-bg" />
      {label}
    </span>
  )
}
