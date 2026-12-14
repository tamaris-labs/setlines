import { useMemo, useRef, useState, type ReactNode } from 'react'

import { cn } from '../../lib/cn'
import { createSwipeController, type SwipeDirection } from '../../lib/swipe'
import { RowMenu, type Action } from './ContextMenu'

export interface SwipeSide {
  /** Mot affiché sous la ligne pendant le geste (jamais la couleur seule) */
  label: string
  icon?: ReactNode
  tone: 'calm' | 'swell' | 'accent'
  onCommit: () => void
}

const toneClass = { calm: 'bg-calm', swell: 'bg-swell', accent: 'bg-accent' } as const

/**
 * Ligne de liste balayable au doigt (lot DJ, mobile MG), téléphone et tablette seulement : le
 * composant appelant ne l'utilise que sous `lg`. Pendant le geste, le fond se colore et nomme
 * l'action ; il prend sa couleur pleine une fois le seuil passé. Le geste double toujours un
 * bouton visible de la ligne (lecteur d'écran, clavier) : le fond est masqué aux technologies
 * d'assistance. Appui long : le menu commun (`RowMenu`) quand des actions sont données.
 *
 * Le défilement vertical reste au navigateur (`touch-action: pan-y`) ; la logique des seuils, du
 * sens et du bord gauche est dans `lib/swipe.ts`.
 */
export function SwipeRow({
  left,
  right,
  menu,
  className,
  children,
  ...rest
}: {
  /** Balayer vers la gauche */
  left?: SwipeSide | null
  /** Balayer vers la droite */
  right?: SwipeSide | null
  menu?: Action[]
  className?: string
  children: ReactNode
} & Record<`data-${string}`, string | boolean | undefined>) {
  const [offset, setOffset] = useState(0)
  const [armed, setArmed] = useState(false)
  const sides = useRef({ left, right })
  sides.current = { left, right }
  const ctl = useMemo(
    () =>
      createSwipeController({
        allowed: () => ({ left: Boolean(sides.current.left), right: Boolean(sides.current.right) }),
        onOffset: (o, a) => {
          setOffset(o)
          setArmed(a)
        },
        onCommit: (dir: SwipeDirection) => (dir === 'left' ? sides.current.left : sides.current.right)?.onCommit(),
      }),
    [],
  )
  const side = offset > 0 ? right : offset < 0 ? left : null
  const content = (
    <div
      className={cn('relative bg-surface', offset === 0 && 'motion-safe:transition-transform motion-safe:duration-150')}
      style={offset ? { transform: `translateX(${offset}px)` } : undefined}
    >
      {children}
    </div>
  )
  return (
    <li
      {...rest}
      className={cn('relative touch-pan-y overflow-hidden', className)}
      data-swipe-row
      data-swipe={side ? (offset > 0 ? 'right' : 'left') : undefined}
      onPointerDown={(e) => {
        if (e.pointerType === 'mouse' || !e.isPrimary) return
        ctl.down(e.clientX, e.clientY, e.timeStamp, e.currentTarget.getBoundingClientRect().width)
      }}
      onPointerMove={(e) => {
        if (e.pointerType === 'mouse') return
        ctl.move(e.clientX, e.clientY, e.timeStamp)
      }}
      onPointerUp={(e) => {
        if (e.pointerType === 'mouse') return
        ctl.up(e.clientX, e.timeStamp)
      }}
      onPointerCancel={() => ctl.cancel()}
      // Une ligne qu'on vient de faire glisser ne s'ouvre pas au lâcher
      onClickCapture={(e) => {
        if (ctl.dragged(e.timeStamp)) {
          e.preventDefault()
          e.stopPropagation()
        }
      }}
    >
      {side && (
        <div
          aria-hidden="true"
          className={cn(
            'absolute inset-0 flex items-center gap-2 px-5 font-semibold',
            offset > 0 ? 'justify-start' : 'justify-end',
            armed ? cn(toneClass[side.tone], 'text-accent-ink') : 'bg-sunken text-ink',
          )}
        >
          {side.icon}
          <span>{side.label}</span>
        </div>
      )}
      {menu ? <RowMenu actions={menu}>{content}</RowMenu> : content}
    </li>
  )
}
