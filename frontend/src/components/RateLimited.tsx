import { useEffect, useState } from 'react'

import { tooManyRequests } from '../lib/rateLimit'
import { tr } from '../lib/i18n'

/**
 * Écran de la réponse 429 (rc.25, B-04) : trop de demandes depuis cette adresse, ce n'est pas une
 * panne. Compte à rebours d'après `Retry-After`, puis « Réessayer » s'active.
 */
export function RateLimited({ seconds, onRetry }: { seconds: number | null; onRetry: () => void }) {
  const [left, setLeft] = useState(seconds)
  useEffect(() => {
    setLeft(seconds)
    if (!seconds) return
    const timer = window.setInterval(() => setLeft((s) => (s && s > 1 ? s - 1 : 0)), 1000)
    return () => window.clearInterval(timer)
  }, [seconds])
  const waiting = Boolean(left)
  return (
    <main className="mx-auto flex min-h-screen max-w-md flex-col items-center justify-center gap-3 p-8 text-center">
      <h1 className="m-0 text-[length:var(--sl-page-title)] font-display-style">{tr('Trop de demandes')}</h1>
      <p role="status" className="m-0 text-muted">
        {seconds === null || waiting ? tooManyRequests(left) : tr('Vous pouvez réessayer.')}
      </p>
      <button
        type="button"
        disabled={waiting}
        className="rounded-ui-sm bg-accent px-4 py-2 font-semibold text-accent-ink disabled:opacity-50"
        onClick={onRetry}
      >{tr('Réessayer')}</button>
    </main>
  )
}
