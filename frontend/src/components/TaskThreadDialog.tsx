import { Count } from './ui/Badge'

/** Pastille « 2 · 1 » : messages et documents, si l'objet en a. */
/** Nombre affiché par la pastille, à reprendre dans le nom d'un bouton qui la contient (WCAG 2.5.3) */
export function threadTotal(counts?: { comments: number; attachments: number }): string {
  const n = counts ? counts.comments + counts.attachments : 0
  return n ? ` : ${n}` : ''
}

export function ThreadBadge({ counts }: { counts?: { comments: number; attachments: number } }) {
  if (!counts || counts.comments + counts.attachments === 0) return null
  const label = [counts.comments ? `${counts.comments} message${counts.comments > 1 ? 's' : ''}` : '', counts.attachments ? `${counts.attachments} document${counts.attachments > 1 ? 's' : ''}` : ''].filter(Boolean).join(', ')
  return (
    <Count tone="accent" size="wide" title={label} aria-label={label} className="shrink-0">
      {counts.comments + counts.attachments}
    </Count>
  )
}
