import { createContext, useContext } from 'react'

import type { Issue } from '../../lib/apiError'

/**
 * Erreurs en cours dans une coque de fenêtre (`FormShell`, cahier 0.7, § 2.1) : `Field` y lit
 * celle de son champ. Hors coque, rien.
 */
export interface FormIssues {
  issues: readonly Issue[]
  /** Un champ affiché se déclare : une erreur qui le vise n'ira pas au bandeau */
  register: (name: string) => () => void
}

export const FormIssuesContext = createContext<FormIssues | null>(null)

/** Erreur du serveur ou de l'écran en cours dans la coque, pour un champ */
export function useFormIssue(name: string | undefined): string | undefined {
  const ctx = useContext(FormIssuesContext)
  if (!ctx || !name) return undefined
  return ctx.issues.find((i) => i.field === name)?.text
}
