import { isValidElement, useRef, type MouseEvent, type ReactNode } from 'react'

import { useMobile } from '../../lib/breakpoint'
import { cn } from '../../lib/cn'
import { labelColon, tr } from '../../lib/i18n'
import { MAX_BATCH, headState, toggleKey, toggleShown, type RowSelection } from '../../lib/selection'
import { ActionsButton, type Action } from './ContextMenu'
import { EmptyState } from './EmptyState'
import { RowCheck } from './SelectionBar'

/** Une colonne du tableau commun (cahier 0.7, § 10) */
export interface Column<T> {
  key: string
  header: ReactNode
  cell: (row: T) => ReactNode
  /** `end` pour les nombres et les montants */
  align?: 'start' | 'end'
  /** Jamais de pixels : `narrow` se serre sur son contenu, `wide` prend la place */
  width?: 'auto' | 'narrow' | 'wide'
  /** Colonne qui nomme la ligne : en-tête de ligne, et titre de la carte au téléphone */
  primary?: boolean
  /** Laissée de côté au téléphone */
  secondary?: boolean
}

export interface DataTableProps<T> {
  /** Nom du tableau, lu par les lecteurs d'écran ; visible ou non */
  caption: string
  captionHidden?: boolean
  columns: Column<T>[]
  rows: readonly T[]
  rowKey: (row: T) => string
  density?: 'normal' | 'compact'
  /** Rendu quand il n'y a aucune ligne : un EmptyState de taille block (un texte y est mis) */
  empty: ReactNode
  /** Ouvre la ligne : le nom de la ligne devient un bouton, et un clic sur la ligne l'ouvre aussi */
  onRowOpen?: (row: T) => void
  /** Actions d'une ligne, dans le menu « … » en bout de ligne */
  rowActions?: (row: T) => Action[]
  /**
   * Au téléphone : une ligne dense par objet (par défaut), une carte à libellés quand la ligne
   * n'est faite que de chiffres sans nom (budget, capacité), ou le tableau qui défile
   */
  phone?: 'rows' | 'cards' | 'scroll'
  /** Sous le tableau : total, lien « Tout voir »… */
  footer?: ReactNode
  /**
   * Cases de sélection (actions groupées, 0.8.0 ; cahier 0.7, § 10) : une colonne de cases, une
   * case d'en-tête pour les lignes affichées, Maj et clic pour un intervalle. La barre d'actions
   * (`SelectionBar`) est posée par l'écran. Au téléphone, l'écran ne passe l'option qu'en mode
   * « Sélectionner ».
   */
  selection?: RowSelection & {
    /** Ligne non cochable (rien à y faire pour la personne) */
    disabled?: (row: T) => boolean
  }
}

/** Nom d'une ligne pour sa case : le texte de la colonne qui la nomme, s'il en est un */
function checkLabel(name: ReactNode) {
  return typeof name === 'string' || typeof name === 'number' ? tr('Sélectionner : {name}', { name: String(name) }) : tr('Sélectionner la ligne')
}


/** Un clic venu d'un bouton, d'un lien ou d'un champ de la ligne n'ouvre pas la ligne */
const fromControl = (e: MouseEvent) => (e.target as Element).closest('button, a, input, select, textarea, label, [role="menuitem"]') !== null

/** Nom de la ligne pour le menu « … » : le texte de la colonne qui la nomme, s'il en est un */
function actionsLabel(name: ReactNode) {
  return typeof name === 'string' || typeof name === 'number' ? tr('Actions : {name}', { name: String(name) }) : tr('Actions de la ligne')
}

const align = (c: { align?: 'start' | 'end' }) => (c.align === 'end' ? 'sl-table-end' : undefined)
const width = (c: { width?: 'auto' | 'narrow' | 'wide' }) => (c.width === 'narrow' ? 'sl-table-narrow' : c.width === 'wide' ? 'sl-table-wide' : undefined)

/**
 * Tableau commun (0.7.2, lot 5 ; cahier 0.7, § 10). Habillé par `.sl-table` seul (`gabarit.css`) :
 * en-tête discret, filet sous chaque ligne, ni zébrure ni couleur, deux densités par jeton local.
 * - Ordinateur : vraie table, en-têtes de colonne `scope="col"`, colonne `primary` en en-tête de
 *   ligne `scope="row"` (RGAA 5.6 et 5.7), dans une zone qui défile nommée et atteignable au clavier.
 * - Mobile (sous 1 024 px, `useMobile`) : par défaut une ligne dense par objet, comme la liste des
 *   projets (titre de la colonne `primary`, puis les valeurs sur une ligne, montants à droite, leur
 *   libellé lu par les lecteurs d'écran seulement ; filet entre les lignes, sans cadre) ; une carte
 *   à libellés visibles (`phone="cards"`) quand les valeurs ne se comprennent pas seules (une suite
 *   de montants) ; ou la table qui défile (`phone="scroll"`). Retour du propriétaire au téléphone,
 *   0.7.3. Les colonnes `secondary` y sont laissées de côté. Jamais de table en
 *   `display:block`, qui perd ses en-têtes.
 * Le composant n'affiche que ce qu'il reçoit : montants et colonnes sensibles restent filtrés par le
 * serveur selon le rôle. Ni tri (décision 15) ; la sélection de lignes arrive en 0.8.0 (`selection`).
 */
export function DataTable<T>({
  caption,
  captionHidden,
  columns,
  rows,
  rowKey,
  density = 'normal',
  empty,
  onRowOpen,
  rowActions,
  phone = 'rows',
  footer,
  selection,
}: DataTableProps<T>) {
  const mobile = useMobile()
  const anchor = useRef<string | null>(null)
  const shown = mobile ? columns.filter((c) => !c.secondary) : columns
  const primary = shown.find((c) => c.primary) ?? shown[0]
  const foot = footer ? <div className="sl-table-footer">{footer}</div> : null

  if (rows.length === 0)
    return (
      <div className="flex flex-col gap-1">
        {!captionHidden && <p className="sl-table-caption m-0">{caption}</p>}
        {isValidElement(empty) && empty.type === EmptyState ? empty : <EmptyState size="block">{empty}</EmptyState>}
        {foot}
      </div>
    )

  /** Le nom de la ligne : un bouton qui l'ouvre, ou le texte seul */
  const name = (row: T, stretched = false) => {
    const content = primary?.cell(row)
    return onRowOpen ? (
      <button type="button" className={cn('sl-table-open', stretched && 'after:absolute after:inset-0')} onClick={() => onRowOpen(row)}>
        {content}
      </button>
    ) : (
      content
    )
  }
  const selectable = selection ? rows.filter((r) => !selection.disabled?.(r)).map(rowKey) : []
  const check = (row: T) => {
    if (!selection) return null
    const key = rowKey(row)
    return (
      <RowCheck
        checked={selection.selected.has(key)}
        disabled={selection.disabled?.(row)}
        label={checkLabel(primary?.cell(row))}
        onToggle={(range) => {
          // Sans ligne cochée, l'ancre d'avant ne compte plus (« Désélectionner », filtre changé)
          const from = selection.selected.size > 0 ? anchor.current : null
          const next = toggleKey(selection.selected, key, selectable, from, range)
          // Le serveur refuse un lot de plus de 200 objets : la case ne va pas au-delà
          if (next.size <= MAX_BATCH) selection.onChange(next)
          anchor.current = key
        }}
      />
    )
  }
  const head = selection ? (
    <RowCheck
      checked={headState(selection.selected, selectable) === 'all'}
      mixed={headState(selection.selected, selectable) === 'some'}
      disabled={selectable.length === 0 || selectable.length > MAX_BATCH}
      label={tr('Sélectionner les lignes affichées')}
      onToggle={() => {
        const next = toggleShown(selection.selected, selectable)
        if (next.size <= MAX_BATCH) selection.onChange(next)
      }}
    />
  ) : null
  const menu = (row: T) => (rowActions ? <ActionsButton actions={rowActions(row)} label={actionsLabel(primary?.cell(row))} /> : null)

  if (mobile && phone === 'rows') {
    const rest = shown.filter((c) => c !== primary)
    // Montants et nombres à droite du titre, comme une liste de messagerie ; le reste dessous
    const ends = rest.filter((c) => c.align === 'end')
    const values = rest.filter((c) => c.align !== 'end')
    const labelled = (c: Column<T>, row: T) => (
      <span key={c.key} className={cn('inline-flex min-w-0 items-center', align(c))}>
        <span className="sr-only">{typeof c.header === 'string' ? labelColon(c.header) : <>{c.header}{labelColon('')}</>}</span>
        {c.cell(row)}
      </span>
    )
    return (
      <div className={cn('sl-table sl-table-rows flex flex-col gap-1', density === 'compact' && 'sl-table-compact')}>
        {/* La liste porte le nom (0.7.4) : la légende visible n'est pas lue une seconde fois */}
        {!captionHidden && <p className="sl-table-caption m-0" aria-hidden="true">{caption}</p>}
        <ul className="m-0 flex list-none flex-col p-0" aria-label={caption}>
          {rows.map((row) => (
            <li key={rowKey(row)} className="sl-table-line relative">
              <div className="flex items-start justify-between gap-2">
                {selection && <div className="relative z-1 -my-2">{check(row)}</div>}
                <div className="sl-table-line-title min-w-0 flex-1">{name(row, true)}</div>
                {ends.length > 0 && <div className="sl-table-line-values flex shrink-0 flex-col items-end">{ends.map((c) => labelled(c, row))}</div>}
                {rowActions && <div className="relative z-1">{menu(row)}</div>}
              </div>
              {values.length > 0 && (
                <p className="sl-table-line-values m-0 flex flex-wrap items-center gap-x-3 gap-y-1">{values.map((c) => labelled(c, row))}</p>
              )}
            </li>
          ))}
        </ul>
        {foot}
      </div>
    )
  }

  if (mobile && phone === 'cards')
    return (
      <div className={cn('sl-table sl-table-cards flex flex-col gap-2', density === 'compact' && 'sl-table-compact')}>
        {/* La liste porte le nom (0.7.4) : la légende visible n'est pas lue une seconde fois */}
        {!captionHidden && <p className="sl-table-caption m-0" aria-hidden="true">{caption}</p>}
        <ul className="m-0 flex list-none flex-col gap-2 p-0" aria-label={caption}>
          {rows.map((row) => (
            <li key={rowKey(row)} className="sl-table-card relative">
              <div className="flex items-start justify-between gap-2">
                {selection && <div className="relative z-1 -my-2">{check(row)}</div>}
                <p className="sl-table-card-title m-0 min-w-0 flex-1">{name(row, true)}</p>
                {rowActions && <div className="relative z-1">{menu(row)}</div>}
              </div>
              <dl className="m-0 grid grid-cols-[auto_1fr] gap-x-3">
                {shown
                  .filter((c) => c !== primary)
                  .map((c) => (
                    <div key={c.key} className="contents">
                      <dt className="text-muted">{c.header}</dt>
                      <dd className={cn('m-0 min-w-0', align(c))}>{c.cell(row)}</dd>
                    </div>
                  ))}
              </dl>
            </li>
          ))}
        </ul>
        {foot}
      </div>
    )

  return (
    <div className="flex flex-col gap-1">
      <div className="overflow-x-auto" role="region" tabIndex={0} aria-label={caption}>
        <table className={cn('sl-table sl-table-ui w-full border-collapse', density === 'compact' && 'sl-table-compact')}>
          <caption className={captionHidden ? 'sr-only' : 'sl-table-caption'}>{caption}</caption>
          <thead>
            <tr>
              {selection && (
                <th scope="col" className="sl-table-narrow">
                  {head}
                </th>
              )}
              {shown.map((c) => (
                <th key={c.key} scope="col" className={cn(align(c), width(c))}>
                  {c.header}
                </th>
              ))}
              {rowActions && (
                <th scope="col" className="sl-table-narrow">
                  <span className="sr-only">{tr('Actions')}</span>
                </th>
              )}
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr
                key={rowKey(row)}
                className={onRowOpen ? 'sl-table-row-open' : undefined}
                onClick={onRowOpen ? (e) => !fromControl(e) && onRowOpen(row) : undefined}
              >
                {selection && <td className="sl-table-narrow">{check(row)}</td>}
                {shown.map((c) =>
                  c === primary && c.primary ? (
                    <th key={c.key} scope="row" className={cn(align(c), width(c))}>
                      {name(row)}
                    </th>
                  ) : (
                    <td key={c.key} className={cn(align(c), width(c))}>
                      {c === primary && onRowOpen ? name(row) : c.cell(row)}
                    </td>
                  ),
                )}
                {rowActions && <td className="sl-table-narrow sl-table-end">{menu(row)}</td>}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {foot}
    </div>
  )
}
