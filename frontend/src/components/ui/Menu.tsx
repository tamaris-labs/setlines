import * as Dropdown from '@radix-ui/react-dropdown-menu'
import type { ReactNode } from 'react'

import { cn } from '../../lib/cn'

export const Menu = Dropdown.Root
export const MenuTrigger = Dropdown.Trigger

export function MenuContent({ children }: { children: ReactNode }) {
  return (
    <Dropdown.Portal>
      <Dropdown.Content
        align="end"
        sideOffset={6}
        className="z-80 min-w-56 rounded-ui border border-line bg-surface p-1.5 text-ink shadow-pop"
      >
        {children}
      </Dropdown.Content>
    </Dropdown.Portal>
  )
}

export function MenuLabel({ children }: { children: ReactNode }) {
  return <Dropdown.Label className="px-2.5 pt-2 pb-1 text-[length:var(--sl-text-min)] text-muted">{children}</Dropdown.Label>
}

export function MenuSeparator() {
  return <Dropdown.Separator className="my-1 h-px bg-line" />
}

const itemClass = cn(
  'flex cursor-pointer items-center gap-2 rounded-ui-sm px-2.5 py-1.5 outline-none select-none',
  'data-[highlighted]:bg-sunken',
)

export function MenuItem({ children, onSelect, disabled }: { children: ReactNode; onSelect: () => void; disabled?: boolean }) {
  return (
    <Dropdown.Item className={cn(itemClass, 'data-[disabled]:pointer-events-none data-[disabled]:opacity-50')} disabled={disabled} onSelect={onSelect}>
      {children}
    </Dropdown.Item>
  )
}

export function MenuRadio<T extends string>({
  value,
  options,
  onChange,
}: {
  value: T
  options: readonly (readonly [T, string])[]
  onChange: (value: T) => void
}) {
  return (
    <Dropdown.RadioGroup value={value} onValueChange={(v) => onChange(v as T)}>
      {options.map(([v, text]) => (
        <Dropdown.RadioItem key={v} value={v} className={itemClass}>
          <span className="flex w-4 justify-center text-accent">
            <Dropdown.ItemIndicator>●</Dropdown.ItemIndicator>
          </span>
          {text}
        </Dropdown.RadioItem>
      ))}
    </Dropdown.RadioGroup>
  )
}

/** Case à cocher qui laisse le menu ouvert : plusieurs choix d'affilée (colonnes du tableur, 0.4.0). */
export function MenuCheck({ checked, onChange, children }: { checked: boolean; onChange: () => void; children: ReactNode }) {
  return (
    <Dropdown.CheckboxItem checked={checked} onCheckedChange={onChange} onSelect={(e) => e.preventDefault()} className={itemClass}>
      <span className="flex w-4 justify-center text-accent">
        <Dropdown.ItemIndicator aria-hidden="true">✓</Dropdown.ItemIndicator>
      </span>
      {children}
    </Dropdown.CheckboxItem>
  )
}
