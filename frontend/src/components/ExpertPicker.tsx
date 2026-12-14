import { useEffect, useRef, useState, type KeyboardEvent } from 'react'

import type { AiExpert } from '../api'
import { matchExperts } from '../lib/assistant'
import { cn } from '../lib/cn'
import { tr } from '../lib/i18n'

const GENERAL = { id: '', name: tr('Assistant général'), description: tr('Vos données, sans référentiel') }

/**
 * Choix de l'expert (rc.17) : quelques lettres suffisent, sur le nom ou le sujet (« wifi » trouve
 * Réseau), les flèches et Entrée évitent la souris.
 */
export function ExpertPicker({ experts, value, onChange }: { experts: AiExpert[]; value: string; onChange: (id: string) => void }) {
  const [open, setOpen] = useState(false)
  const [query, setQuery] = useState('')
  const [active, setActive] = useState(0)
  const root = useRef<HTMLDivElement>(null)
  const button = useRef<HTMLButtonElement>(null)
  const search = useRef<HTMLInputElement>(null)
  const chosen = experts.find((e) => e.id === value)
  const found = matchExperts(experts, query)
  const options = query.trim() ? found : [GENERAL, ...found]

  useEffect(() => {
    if (open) search.current?.focus()
  }, [open])

  useEffect(() => {
    if (!open) return
    const outside = (e: PointerEvent) => {
      if (!root.current?.contains(e.target as Node)) setOpen(false)
    }
    document.addEventListener('pointerdown', outside)
    return () => document.removeEventListener('pointerdown', outside)
  }, [open])

  const close = () => {
    setOpen(false)
    setQuery('')
    setActive(0)
    button.current?.focus()
  }
  const pick = (id: string) => {
    onChange(id)
    close()
  }
  const onKey = (e: KeyboardEvent) => {
    if (e.key === 'Escape') {
      e.preventDefault()
      e.stopPropagation()
      close()
    } else if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
      e.preventDefault()
      const step = e.key === 'ArrowDown' ? 1 : -1
      setActive((i) => (i + step + options.length) % Math.max(options.length, 1))
    } else if (e.key === 'Enter' && options[active]) {
      e.preventDefault()
      pick(options[active].id)
    }
  }

  return (
    <div ref={root} className="relative border-b border-line px-4 py-2 text-[length:var(--sl-text-small)]">
      <button
        ref={button}
        type="button"
        aria-haspopup="listbox"
        aria-expanded={open}
        onClick={() => (open ? close() : setOpen(true))}
        className="flex min-h-9 w-full items-center gap-2 rounded-ui-sm border border-line px-2 py-1 text-left text-ink"
      >
        <span className="shrink-0 text-muted">{tr('Expert')}</span>
        <span className="min-w-0 flex-1 truncate font-semibold">{chosen?.name ?? GENERAL.name}</span>
        <span aria-hidden="true" className="text-muted">▾</span>
      </button>
      {open && (
        <div className="absolute inset-x-4 top-full z-10 -mt-1 flex max-h-80 flex-col rounded-ui-sm border border-line bg-surface shadow-pop">
          <input
            ref={search}
            type="search"
            role="combobox"
            aria-expanded="true"
            aria-controls="expert-options"
            aria-activedescendant={options[active] ? `expert-option-${active}` : undefined}
            aria-label={tr('Chercher un expert')}
            placeholder={tr('Chercher : wifi, marché, budget…')}
            value={query}
            onChange={(e) => {
              setQuery(e.target.value)
              setActive(0)
            }}
            onKeyDown={onKey}
            className="min-h-9 w-full border-0 border-b border-line bg-transparent px-3 py-2 text-ink outline-none"
          />
          <ul id="expert-options" role="listbox" aria-label={tr('Experts')} className="m-0 min-h-0 flex-1 list-none overflow-y-auto p-1">
            {options.map((e, i) => (
              <li
                key={e.id || 'general'}
                id={`expert-option-${i}`}
                role="option"
                aria-selected={e.id === value}
                onClick={() => pick(e.id)}
                onPointerMove={() => setActive(i)}
                className={cn('cursor-pointer rounded-ui-sm px-2 py-1.5', i === active && 'bg-sunken')}
              >
                <div className={cn('text-ink', e.id === value && 'font-semibold')}>{e.name}</div>
                <div className="truncate text-[length:var(--sl-text-small)] text-muted" title={e.description}>{e.description}</div>
              </li>
            ))}
            {options.length === 0 && <li className="px-2 py-1.5 text-muted">{tr('Aucun expert pour « {trim} »', { trim: query.trim() })}</li>}
          </ul>
        </div>
      )}
    </div>
  )
}
