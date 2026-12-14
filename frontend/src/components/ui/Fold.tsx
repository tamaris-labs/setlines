import { useEffect, useId, useRef, useState, type ReactNode } from 'react'

import { Button } from './Button'
import { useMobile } from '../../lib/breakpoint'
import { FOLD_LIMIT, foldList, moreLabel } from '../../lib/fold'
import { tr } from '../../lib/i18n'

/**
 * Liste repliée au téléphone et sur tablette (sous lg) : ses `limit` premiers éléments, puis
 * « Voir les N autres ». Sur ordinateur, la liste entière, comme avant. `unfolded` déplie la liste
 * sans toucher à son état : le pli revient tel qu'il était quand on le relâche (mode
 * « Sélectionner » de Mon travail, 0.8.5).
 */
export function useFold<T>(items: readonly T[], limit = FOLD_LIMIT, desktopLimit?: number, unfolded = false) {
  const mobile = useMobile()
  const [open, setOpen] = useState(false)
  // Sur ordinateur, une liste ne se replie que si on lui donne sa propre limite
  const max = mobile ? limit : (desktopLimit ?? Infinity)
  if (unfolded) return { shown: items, rest: 0, toggle: () => undefined, canClose: false }
  const { shown, rest } = foldList(items, open, max)
  const canClose = open && items.length > max + 1
  return { shown, rest, toggle: () => setOpen(!open), canClose }
}

export function FoldButton({ rest, canClose, toggle }: { rest: number; canClose: boolean; toggle: () => void }) {
  if (!rest && !canClose) return null
  return (
    <button
      type="button"
      aria-expanded={canClose}
      onClick={toggle}
      className="flex min-h-[var(--sl-target-min)] w-full items-center justify-center border-t border-line bg-transparent px-4 font-medium text-accent hover:bg-sunken"
    >
      {canClose ? tr('Réduire') : moreLabel(rest)}
    </button>
  )
}

/** Une liste `<ul>` repliée au téléphone ; `row` rend un élément (avec sa clé). */
export function FoldList<T>({ items, row, limit, desktopLimit, unfolded, className = 'm-0 list-none p-0' }: { items: readonly T[]; row: (item: T, index: number) => ReactNode; limit?: number; desktopLimit?: number; unfolded?: boolean; className?: string }) {
  const f = useFold(items, limit, desktopLimit, unfolded)
  return (
    <>
      <ul className={className}>{f.shown.map(row)}</ul>
      <FoldButton {...f} />
    </>
  )
}

/**
 * Texte replié à deux lignes (0.8.5, fiche projet : description et objectif). « Voir » n'apparaît
 * que si le texte dépasse (mesure refaite au redimensionnement) ; le texte entier reste dans le
 * DOM. Le repli porte sur un conteneur autour du rendu, jamais sur l'éditeur : un champ qui prend
 * le focus déplie le texte. « Voir » et « Réduire » sont hors de la zone qui ouvre l'édition.
 * La hauteur du pli (`--sl-fold-two-lines`, 3,3 em) vaut deux lignes à l'interligne `leading-relaxed` de l'appelant.
 */
export function FoldText({ label, children, className }: { /** Nom de ce qui est replié, annoncé avec le bouton */ label: string; children: ReactNode; className?: string }) {
  const id = useId()
  const box = useRef<HTMLDivElement>(null)
  const [open, setOpen] = useState(false)
  const [overflows, setOverflows] = useState(false)
  useEffect(() => {
    const el = box.current
    if (!el || open) return
    const measure = () => setOverflows(el.scrollHeight > el.clientHeight + 1)
    measure()
    const observer = typeof ResizeObserver === 'undefined' ? null : new ResizeObserver(measure)
    observer?.observe(el)
    window.addEventListener('resize', measure)
    return () => {
      observer?.disconnect()
      window.removeEventListener('resize', measure)
    }
  }, [open, children])
  return (
    <div className={className}>
      <div
        id={`${id}-texte`}
        ref={box}
        className={open ? undefined : 'max-h-[var(--sl-fold-two-lines)] overflow-hidden'}
        onFocusCapture={(e) => {
          // Un champ, ou un lien du texte caché sous le pli, qui prend le focus : le texte se déplie
          if ((e.target as HTMLElement).matches('textarea, input, [contenteditable="true"], a, button')) setOpen(true)
        }}
      >
        {children}
      </div>
      <span id={`${id}-nom`} className="sr-only">{label}</span>
      {(overflows || open) && (
        <Button variant="link" size="word" className="-ml-2" aria-expanded={open} aria-controls={`${id}-texte`} aria-describedby={`${id}-nom`} onClick={() => setOpen(!open)}>
          {open ? tr('Réduire') : tr('Voir')}
        </Button>
      )}
    </div>
  )
}
