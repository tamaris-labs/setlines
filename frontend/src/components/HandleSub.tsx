import { Fragment } from 'react'
import type { HandleItem } from '../lib/attention'
import { CodeMark } from './ui/CodeMark'

/**
 * Précisions d'une ligne « À traiter » (synthèse du projet, aperçu du portefeuille) : porteur,
 * sous-projet d'un programme avec son code en gris (règle des codes courts, 1.2.1), date.
 */
export function HandleSub({ item }: { item: HandleItem }) {
  const parts = [
    ...item.meta,
    item.project && (
      <>
        <CodeMark code={item.project.code} />
        {item.project.name}
      </>
    ),
    item.when,
  ].filter(Boolean)
  if (!parts.length) return null
  return (
    <span className="sl-row-sub">
      {parts.map((part, n) => (
        <Fragment key={n}>
          {n > 0 && ' · '}
          {part}
        </Fragment>
      ))}
    </span>
  )
}
