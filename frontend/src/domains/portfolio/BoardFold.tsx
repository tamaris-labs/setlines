import type { ReactNode } from 'react'

import { InFold } from '../../components/ui/Card'

/** Projet d'une séance, à dire sous son titre, sauf si le titre le nomme déjà (0.5.4). */
export function meetingProject(m: { title: string; project?: string | null }): string | null {
  const p = m.project?.trim()
  return p && !m.title.includes(p) ? p : null
}

/** Bloc replié du « point du jour » : son contenu reste monté (la fiche d'une tâche s'ouvre depuis la file). */
export function BoardFold({ title, count, id, children }: { title: string; count?: number; id?: string; children: ReactNode }) {
  return (
    <details id={id} className="sl-board-fold">
      <summary className="flex min-h-[var(--sl-target-min)] cursor-pointer list-none items-center gap-2 border-t border-line py-2 font-medium">
        <span aria-hidden="true" className="sl-board-fold-mark text-muted">›</span>
        {title}
        {count !== undefined && <span className="font-data text-[length:var(--sl-text-min)] font-normal text-muted">{count}</span>}
      </summary>
      <div className="pt-2 pb-4">
        <InFold.Provider value={true}>{children}</InFold.Provider>
      </div>
    </details>
  )
}

/** Ouvre un pli du tableau de bord et y porte le focus (1.0.0 : « Sélectionner » de Mon travail
 * restait caché dans le pli « Toutes mes tâches »). */
export function openFold(id: string) {
  const fold = document.getElementById(id)
  if (!(fold instanceof HTMLDetailsElement)) return
  fold.open = true
  fold.scrollIntoView({ block: 'start' })
  fold.querySelector('summary')?.focus()
}
