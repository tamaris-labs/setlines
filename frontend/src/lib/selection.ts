import { useCallback, useEffect, useRef, useState } from 'react'

import type { BatchOut } from '../api/core'
import { tr } from './i18n'

/**
 * Sélection de lignes (actions groupées, 0.8.0 ; étude `actions-groupees.md` § 3.3) : un état
 * commun au tableau commun (`DataTable`, option `selection`) et aux listes propres à un écran
 * (projets, tâches). Des clés de ligne seulement : ce qu'on peut faire de la sélection reste au
 * serveur, qui vérifie chaque objet.
 */
export interface RowSelection {
  selected: ReadonlySet<string>
  onChange: (selected: ReadonlySet<string>) => void
}

/** Un lot est plafonné côté serveur (`MAX_BATCH`) */
export const MAX_BATCH = 200

/**
 * Coche ou décoche `key`. Avec `range` (Maj et clic), tout l'intervalle depuis `anchor`, dans
 * l'ordre affiché `order`, prend l'état de la ligne touchée.
 */
export function toggleKey(selected: ReadonlySet<string>, key: string, order: readonly string[], anchor: string | null, range: boolean): Set<string> {
  const next = new Set(selected)
  const on = !selected.has(key)
  const from = anchor === null ? -1 : order.indexOf(anchor)
  const to = order.indexOf(key)
  const keys = range && from >= 0 && to >= 0 ? order.slice(Math.min(from, to), Math.max(from, to) + 1) : [key]
  for (const k of keys) {
    if (on) next.add(k)
    else next.delete(k)
  }
  return next
}

/** La case d'en-tête : toutes les lignes affichées cochées, aucune, ou une partie */
export function headState(selected: ReadonlySet<string>, shown: readonly string[]): 'all' | 'none' | 'some' {
  const n = shown.filter((k) => selected.has(k)).length
  return n === 0 ? 'none' : n === shown.length ? 'all' : 'some'
}

/** Cocher ou décocher les lignes affichées (filtre compris), jamais celles hors de l'écran */
export function toggleShown(selected: ReadonlySet<string>, shown: readonly string[]): Set<string> {
  const next = new Set(selected)
  if (headState(selected, shown) === 'all') shown.forEach((k) => next.delete(k))
  else shown.forEach((k) => next.add(k))
  return next
}

/** « 3 projets », « 1 tâche » : le nom vient de l'écran */
export function countLabel(n: number, one: string, many: string) {
  return tr('{n} {what}', { n, what: n > 1 ? many : one })
}

/**
 * L'état d'une sélection, vidé quand `scope` change (filtre, page) : la barre le dit, par
 * `cleared`, qu'un écran lecteur annonce.
 */
export function useSelection(scope: string) {
  const [state, setState] = useState<{ selected: ReadonlySet<string>; cleared: boolean }>(() => ({ selected: new Set(), cleared: false }))
  const last = useRef(scope)
  useEffect(() => {
    if (last.current === scope) return
    last.current = scope
    setState((st) => ({ selected: new Set(), cleared: st.selected.size > 0 }))
  }, [scope])
  const onChange = useCallback((selected: ReadonlySet<string>) => setState({ selected, cleared: false }), [])
  const clear = useCallback(() => onChange(new Set()), [onChange])
  return { selected: state.selected, onChange, clear, cleared: state.cleared }
}

/**
 * Le résultat d'un lot, dit en une phrase (étude § 3.1) : « 8 tâches modifiées, 2 refusées : vos
 * droits… ». La première raison de refus suffit ; rien n'est dit d'un objet invisible.
 */
export function batchSummary(out: BatchOut, done: (n: number) => string) {
  const refused = out.refused.length
  if (!refused) return done(out.done.length)
  const reason = out.refused[0]?.reason ?? ''
  const vars = { done: done(out.done.length), n: refused, reason }
  return refused > 1 ? tr('{done}, {n} refusés : {reason}', vars) : tr('{done}, {n} refusé : {reason}', vars)
}
