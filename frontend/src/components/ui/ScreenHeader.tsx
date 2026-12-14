import type { ReactNode } from 'react'

import { cn } from '../../lib/cn'
import type { Parent } from '../../lib/router'
import type { ScreenAction } from '../../lib/screenActions'
import { PageActions, stepProps } from './PageActions'
import { PageTitle } from './PageTitle'

type ActionsProps = Parameters<typeof PageActions>[0]

/**
 * En-tête unique des écrans (0.3.1, lot 2) : le titre avec l'étoile et le « ? », à droite un seul
 * bouton plein puis « … » (`primary`, `secondary`), une phrase de tête (`lead`, au jeton
 * `--sl-lead`) ou une simple précision (`note`), puis un filet. Au téléphone, le titre est seul
 * dans la barre du haut et les actions le rejoignent ; la phrase reste sous la barre.
 */
export function ScreenHeader({
  title,
  titleNode,
  step,
  parent,
  sig,
  lead,
  note,
  actions,
  children,
  className,
  ...buttons
}: ActionsProps & {
  title: string
  /** Titre modifiable sur place (`EditableText`) ; `title` reste son nom (survol, onglet) */
  titleNode?: ReactNode
  /** Étape principale de l'écran : verbe court et icône de l'action principale au téléphone */
  step?: ScreenAction | null
  /** Parent que la route ne connaît pas (une séance : son projet) */
  parent?: Parent
  sig?: string
  /** Phrase d'état de l'écran : elle conclut avant les chiffres */
  lead?: ReactNode
  /** Précision plus discrète sous le titre (à défaut de phrase de tête) */
  note?: ReactNode
  /** Actions déjà composées, à la place de `primary` et `secondary` */
  actions?: ReactNode
  /** Ce qui suit la phrase : pastille de scénario, ligne d'état… */
  children?: ReactNode
  className?: string
}) {
  const own = Boolean(buttons.primary) || Boolean(buttons.secondary?.length)
  return (
    <header className={cn('sl-head', className)}>
      <PageTitle title={title} titleNode={titleNode} parent={parent} sig={sig} actions={own ? <PageActions {...stepProps(step)} {...buttons} /> : actions} />
      {lead && <p className="sl-lead sl-keep">{lead}</p>}
      {note && <p className="sl-head-note sl-keep">{note}</p>}
      {children}
    </header>
  )
}
