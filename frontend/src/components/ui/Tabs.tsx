import * as RadixTabs from '@radix-ui/react-tabs'
import type { ReactNode } from 'react'

import { cn } from '../../lib/cn'
import { useScrollFade } from '../../lib/scrollFade'

export const Tabs = RadixTabs.Root
export const TabContent = RadixTabs.Content

/** `wrap` : au téléphone, les onglets passent à la ligne au lieu d'être coupés (Réglages, 0.3.1) */
export function TabList({ children, label, wrap }: { children: ReactNode; label: string; wrap?: boolean }) {
  // Onglets coupés au téléphone : un fondu dit qu'il en reste (0.3.0, lot 1)
  const fade = useScrollFade<HTMLDivElement>()
  return (
    <RadixTabs.List
      ref={fade}
      aria-label={label}
      className={cn('inline-flex max-w-full flex-nowrap gap-0.5 overflow-x-auto rounded-ui-sm bg-sunken p-[3px]', wrap && 'max-lg:flex-wrap max-lg:overflow-x-visible')}
    >
      {children}
    </RadixTabs.List>
  )
}

export function Tab({ value, children }: { value: string; children: ReactNode }) {
  return (
    <RadixTabs.Trigger
      value={value}
      className={cn(
        'shrink-0 rounded-[calc(var(--sl-radius-sm)-3px)] px-3 py-1.5 whitespace-nowrap text-muted transition-colors pointer-coarse:min-h-11',
        'data-[state=active]:bg-surface data-[state=active]:font-semibold data-[state=active]:text-ink',
        'hover:text-ink',
      )}
    >
      {children}
    </RadixTabs.Trigger>
  )
}

/**
 * Onglets rangés en groupes (Réglages, 0.3.1) : chaque groupe a son titre et ses onglets, qui
 * passent à la ligne au téléphone au lieu d'être coupés. À poser dans `Tabs`, à la place de `TabList`.
 */
export function TabGrid({ children, label, className }: { children: ReactNode; label: string; className?: string }) {
  return (
    <RadixTabs.List aria-label={label} className={cn('grid gap-x-4 gap-y-3 sm:grid-cols-3', className)}>
      {children}
    </RadixTabs.List>
  )
}

export function TabGroup({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div role="presentation" className="flex min-w-0 flex-col gap-1">
      <span aria-hidden="true" className="text-[length:var(--sl-text-small)] font-semibold text-muted">
        {label}
      </span>
      <div role="presentation" className="sl-tabgroup flex flex-wrap gap-0.5 rounded-ui-sm bg-sunken p-[3px]">{children}</div>
    </div>
  )
}

/** Choix exclusif compact (style, thème, échelle…). */
export function Segmented<T extends string>({
  label,
  value,
  options,
  onChange,
  className,
}: {
  label: string
  value: T
  /** [valeur, texte] ou [valeur, texte, pictogramme] : le pictogramme complète le texte, il ne le remplace pas */
  options: readonly (readonly [T, string] | readonly [T, string, ReactNode])[]
  onChange: (value: T) => void
  className?: string
}) {
  const fade = useScrollFade<HTMLDivElement>()
  return (
    <div ref={fade} role="group" aria-label={label} className={cn('sl-segmented inline-flex max-w-full flex-wrap gap-0.5 rounded-ui-sm bg-sunken p-[3px]', className)}>
      {options.map(([v, text, icon]) => (
        <button
          key={v}
          type="button"
          aria-pressed={value === v}
          onClick={() => onChange(v)}
          className={cn(
            'rounded-[calc(var(--sl-radius-sm)-3px)] px-3 py-1 text-muted transition-colors hover:text-ink pointer-coarse:min-h-11',
            icon && 'inline-flex items-center gap-1.5',
            value === v && 'bg-surface font-semibold text-ink',
          )}
        >
          {icon && <span aria-hidden="true" className="inline-flex">{icon}</span>}
          {text}
        </button>
      ))}
    </div>
  )
}
