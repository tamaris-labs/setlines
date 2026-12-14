import * as Context from '@radix-ui/react-context-menu'
import * as Dropdown from '@radix-ui/react-dropdown-menu'
import { useState, type MouseEvent, type ReactElement } from 'react'

import { useMobile } from '../../lib/breakpoint'
import { cn } from '../../lib/cn'
import { tr } from '../../lib/i18n'
import { follow, isChoice, type Action } from '../../lib/pageActions'
import { BottomSheet } from './Sheet'

/**
 * Menu d'actions commun (lot CP, unifié en 0.7.2) : le même contenu au clic droit, à l'appui long
 * (tactile) et derrière le bouton « … » (clavier). Un seul type, `Action`, pour le menu d'un écran
 * comme pour celui d'une ligne. Les actions arrivent déjà filtrées par les droits.
 */
export type { Action }

const panel = 'z-80 min-w-56 rounded-ui border border-line bg-surface p-1.5 text-ink shadow-pop'
const item = cn(
  'flex cursor-pointer items-center gap-2 rounded-ui-sm px-2.5 py-1.5 outline-none select-none',
  'data-[highlighted]:bg-sunken data-[disabled]:cursor-default data-[disabled]:opacity-50',
)

function Items({ actions, kind }: { actions: Action[]; kind: 'context' | 'dropdown' }) {
  const P = kind === 'context' ? Context : Dropdown
  return (
    <>
      {actions.map((a, i) =>
        a === 'separator' ? (
          <P.Separator key={i} className="my-1 h-px bg-line" />
        ) : 'heading' in a ? (
          <P.Label key={i} className="px-2.5 pt-2 pb-1 text-[length:var(--sl-text-min)] text-muted">
            {a.heading}
          </P.Label>
        ) : (
          <P.Item key={i} className={cn(item, a.danger && 'text-danger')} disabled={a.disabled} onSelect={() => follow(a)}>
            <span title={a.title}>{a.label}</span>
          </P.Item>
        ),
      )}
    </>
  )
}

/**
 * Les mêmes actions dans une feuille du bas (téléphone) : intitulés et filets gardés, une cible
 * pleine largeur par action, la feuille se ferme avant d'agir.
 */
function ActionsSheet({ actions, open, onClose, title }: { actions: Action[]; open: boolean; onClose: () => void; title?: string }) {
  return (
    <BottomSheet open={open} onClose={onClose} title={title ?? tr('Autres actions')} fit flush>
      <ul className="m-0 flex list-none flex-col px-4 pt-0 pb-2">
        {actions.map((a, i) =>
          a === 'separator' ? (
            <li key={i} aria-hidden="true" className="border-t border-line-strong" />
          ) : 'heading' in a ? (
            <li key={i} className="pt-3 pb-1 text-[length:var(--sl-text-min)] text-muted">
              {a.heading}
            </li>
          ) : (
            <li key={i}>
              <button
                type="button"
                disabled={a.disabled}
                title={a.title}
                className={cn(
                  'flex min-h-[var(--sl-target-min)] w-full items-center border-b border-line bg-transparent text-left text-ink disabled:opacity-50',
                  a.danger && 'text-danger',
                )}
                onClick={() => {
                  onClose()
                  follow(a)
                }}
              >
                {a.label}
              </button>
            </li>
          ),
        )}
      </ul>
    </BottomSheet>
  )
}

/** Clic droit (et appui long au doigt) sur l'élément enfant ; rien si aucune action. */
export function RowMenu({ actions, children }: { actions: Action[]; children: ReactElement }) {
  if (!actions.some(isChoice)) return children
  return (
    <Context.Root>
      <Context.Trigger asChild>{children}</Context.Trigger>
      <Context.Portal>
        <Context.Content className={panel}>
          <Items actions={actions} kind="context" />
        </Context.Content>
      </Context.Portal>
    </Context.Root>
  )
}

/** Icône des autres actions : « ⋯ », comme sur les lignes (#311, DES-09) */
export function ActionsIcon() {
  return (
    <svg aria-hidden="true" viewBox="0 0 24 24" width="22" height="22" fill="currentColor">
      <circle cx="5" cy="12" r="2" />
      <circle cx="12" cy="12" r="2" />
      <circle cx="19" cy="12" r="2" />
    </svg>
  )
}

/**
 * Bouton « … » qui ouvre les actions (clavier, et sans clic droit) : un menu à l'ordinateur, une
 * feuille du bas au téléphone (0.7.2). `icon` : les trois points dessinés, pour l'en-tête d'un écran.
 */
export function ActionsButton({ actions, label, className, icon }: { actions: Action[]; label: string; className?: string; icon?: boolean }) {
  const mobile = useMobile()
  const [open, setOpen] = useState(false)
  if (!actions.some(isChoice)) return null
  const trigger = cn(
    icon
      ? 'inline-flex h-control w-control shrink-0 items-center justify-center rounded-ui-sm bg-sunken text-ink hover:bg-line'
      : 'inline-flex min-h-11 min-w-11 shrink-0 items-center justify-center rounded-ui-sm px-1.5 text-muted hover:bg-sunken hover:text-ink',
    className,
  )
  const face = icon ? <ActionsIcon /> : '…'
  const button = (onClick: (e: MouseEvent) => void) => (
    <button type="button" aria-label={label} aria-haspopup={mobile ? 'dialog' : undefined} onClick={onClick} className={trigger}>
      {face}
    </button>
  )
  if (mobile)
    return (
      <>
        {button((e) => {
          e.stopPropagation()
          setOpen(true)
        })}
        <ActionsSheet actions={actions} open={open} onClose={() => setOpen(false)} />
      </>
    )
  return (
    <Dropdown.Root>
      <Dropdown.Trigger asChild>{button((e) => e.stopPropagation())}</Dropdown.Trigger>
      <Dropdown.Portal>
        <Dropdown.Content align="end" sideOffset={6} className={panel}>
          <Items actions={actions} kind="dropdown" />
        </Dropdown.Content>
      </Dropdown.Portal>
    </Dropdown.Root>
  )
}
