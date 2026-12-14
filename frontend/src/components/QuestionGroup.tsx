import { useEffect, useState, type ReactNode } from 'react'

import { cn } from '../lib/cn'
import { QUESTIONS, readClosed, toggleClosed, type Question } from '../lib/groups'
import { targetsOf } from '../lib/hashTarget'

let shared: Set<string> | null = null

const aimed = () => targetsOf(window.location.hash).length > 0

/**
 * Groupe d'un écran, qui répond à une question (« Ce qui coince », « Où en est-on »…) : il occupe
 * toute la largeur, et ses blocs se partagent la rangée à hauteur égale (`grid` sans
 * `items-start` : plus de trou sous un bloc court). `className` donne les colonnes sur ordinateur.
 *
 * Retour du 12 novembre : une adresse qui désigne un élément (`?arbitrage=…`) ouvre les groupes
 * repliés, le temps de la visite ; sinon l'élément n'était pas rendu et le lien semblait mener
 * ailleurs (un arbitrage ouvrait sur les séances).
 */
export function QuestionGroup({ screen, question, className, children }: { screen: string; question: Question; className?: string; children: ReactNode }) {
  const id = `${screen}.${question}`
  const [closed, setClosed] = useState(() => (shared ??= readClosed()))
  const [forced, setForced] = useState(aimed)
  useEffect(() => {
    const follow = () => setForced(aimed())
    window.addEventListener('hashchange', follow)
    return () => window.removeEventListener('hashchange', follow)
  }, [])
  const open = forced || !closed.has(id)
  const title = QUESTIONS[question]
  return (
    <section aria-label={title} className="sl-group flex flex-col gap-3">
      <h2 className="m-0">
        <button
          type="button"
          aria-expanded={open}
          onClick={() => {
            if (forced) {
              setForced(false)
              if (!closed.has(id)) setClosed((shared = toggleClosed(closed, id)))
              return
            }
            setClosed((shared = toggleClosed(closed, id)))
          }}
          className="sl-group-title flex min-h-[var(--sl-target-min)] items-center gap-2 bg-transparent p-0 text-[length:var(--sl-text-min)] font-semibold tracking-wide text-muted uppercase hover:text-ink"
        >
          <span aria-hidden="true" className={cn('inline-block transition-transform', open ? 'rotate-90' : '')}>
            ›
          </span>
          {title}
        </button>
      </h2>
      {open && <div className={cn('grid grid-cols-1 gap-6 [&>*]:min-w-0', className)}>{children}</div>}
    </section>
  )
}
