import { cn } from '../../lib/cn'

/** Deux lettres d'un nom : prénom et nom (« Julie Bernard » → « JB ») ; une seule pour un mot. */
export function initialsOf(name: string | null | undefined): string {
  const words = (name ?? '').replace(/\(.*?\)/g, ' ').trim().split(/[\s\-']+/).filter((w) => /\p{L}/u.test(w))
  if (!words.length) return ''
  const first = words[0][0]
  const last = words.length > 1 ? words[words.length - 1][0] : ''
  return (first + last).toLocaleUpperCase('fr')
}

/** Teinte de l'avatar (A1) : la même pour un même nom, d'un écran et d'une session à l'autre. */
export function avatarTone(name: string | null | undefined): number {
  let h = 0
  for (const c of (name ?? '').trim().toLocaleLowerCase('fr')) h = (h * 31 + c.codePointAt(0)!) >>> 0
  return (h % 6) + 1
}

/**
 * Initiales d'une personne dans un cercle teinté (#311, A1) : décoratives, le nom est
 * toujours écrit à côté ou porté par le titre.
 */
export function Initials({ name, size = 22, className }: { name: string | null | undefined; size?: number; className?: string }) {
  const text = initialsOf(name)
  const tone = avatarTone(name)
  if (!text) return null
  return (
    <span
      aria-hidden="true"
      title={name ?? undefined}
      className={cn('inline-flex shrink-0 items-center justify-center rounded-full font-semibold leading-none', className)}
      style={{
        width: size,
        height: size,
        fontSize: Math.max(10, Math.round(size * 0.42)),
        background: `var(--sl-avatar-${tone}-bg)`,
        color: `var(--sl-avatar-${tone}-ink)`,
      }}
    >
      {text}
    </span>
  )
}
