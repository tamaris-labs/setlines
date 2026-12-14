import * as RadixDialog from '@radix-ui/react-dialog'
import { IconChevronDown } from '@tabler/icons-react'
import { useEffect, useId, useMemo, useRef, useState, type KeyboardEvent } from 'react'

import { useMobile } from '../../lib/breakpoint'
import { cn } from '../../lib/cn'
import { OPEN_FROM, SEARCH_FROM, arrange, filterOptions, pushRecent, readRecent, type ComboOption } from '../../lib/combobox'
import { tr } from '../../lib/i18n'
import { Select } from './Field'

export type { ComboOption }

interface ComboboxProps {
  value: string
  onChange: (id: string) => void
  options: readonly ComboOption[]
  'aria-label': string
  /** Reliés au libellé, à l'aide et à l'erreur de `Field` (0.7.2) : `(id, hint, invalid) => <Combobox id={id} … />` */
  id?: string
  'aria-describedby'?: string
  'aria-invalid'?: boolean
  placeholder?: string
  disabled?: boolean
  /** Clé des choix récents, gardés dans le navigateur de la personne (`setlines.recent.<clé>`) */
  recentKey?: string
  className?: string
}

/**
 * Liste à recherche (0.4.1, lot 5), remplaçante d'un `Select` natif : moins de 8 choix, le menu
 * natif reste tel quel ; à partir de 8, un champ avec recherche (sans accents ni casse, sur le
 * nom, l'indice et le groupe) ; au-delà de 30, la liste s'ouvre dès qu'on active le champ. Au
 * téléphone, une feuille plein écran. Ordre : récents, groupes, puis le reste.
 */
export function Combobox(props: ComboboxProps) {
  if (props.options.length < SEARCH_FROM) return <NativeChoice {...props} />
  return <SearchChoice {...props} />
}

function NativeChoice({ value, onChange, options, placeholder, disabled, className, 'aria-label': label, id, 'aria-describedby': hint, 'aria-invalid': invalid }: ComboboxProps) {
  const hasEmpty = options.some((o) => o.id === '')
  return (
    <Select id={id} aria-describedby={hint} aria-invalid={invalid || undefined} aria-label={label} value={value} disabled={disabled} onChange={(e) => onChange(e.target.value)} className={className}>
      {!value && !hasEmpty && placeholder && (
        <option value="" disabled>
          {placeholder}
        </option>
      )}
      {options.map((o) => (
        <option key={o.id} value={o.id}>
          {o.hint ? `${o.label} · ${o.hint}` : o.label}
        </option>
      ))}
    </Select>
  )
}

function announce(n: number): string {
  return n === 0 ? tr('Aucun résultat') : n === 1 ? tr('1 résultat') : tr('{n} résultats', { n })
}

function SearchChoice({ value, onChange, options, placeholder, disabled, recentKey, className, 'aria-label': label, id: fieldId, 'aria-describedby': hint, 'aria-invalid': invalid }: ComboboxProps) {
  const mobile = useMobile()
  const id = useId()
  const listId = `${id}-list`
  const [open, setOpen] = useState(false)
  const [query, setQuery] = useState('')
  const [active, setActive] = useState(0)
  const [recent, setRecent] = useState<string[]>(() => readRecent(recentKey))
  const box = useRef<HTMLDivElement>(null)
  const field = useRef<HTMLInputElement>(null)
  const selected = options.find((o) => o.id === value)

  const searching = query.trim() !== ''
  const sections = useMemo(
    () => arrange(filterOptions(options, query), recent, tr('Récents'), searching),
    [options, query, recent, searching],
  )
  const flat = sections.flatMap((s) => s.options)
  const optionId = (i: number) => `${id}-opt-${i}`

  const show = () => {
    if (disabled) return
    setQuery('')
    const at = flat.findIndex((o) => o.id === value)
    setActive(Math.max(0, at))
    setOpen(true)
  }
  const close = () => {
    setOpen(false)
    setQuery('')
  }
  // Échap ferme la liste seule, pas la fenêtre qui la contient : Radix écoute Échap sur le
  // document en capture, avant React ; la fenêtre (window) passe avant lui
  useEffect(() => {
    if (!open || mobile) return
    const onEscape = (e: globalThis.KeyboardEvent) => {
      if (e.key !== 'Escape') return
      e.stopPropagation()
      setOpen(false)
      setQuery('')
    }
    window.addEventListener('keydown', onEscape, true)
    return () => window.removeEventListener('keydown', onEscape, true)
  }, [open, mobile])
  const pick = (o: ComboOption) => {
    if (o.id !== value) onChange(o.id)
    setRecent(pushRecent(recentKey, o.id))
    close()
    if (!mobile) field.current?.focus()
  }
  const move = (to: number) => {
    const next = Math.min(Math.max(to, 0), flat.length - 1)
    setActive(next)
    document.getElementById(optionId(next))?.scrollIntoView?.({ block: 'nearest' })
  }
  const onKey = (e: KeyboardEvent<HTMLInputElement>) => {
    if (e.key === 'ArrowDown') {
      e.preventDefault()
      if (!open) show()
      else move(active + 1)
    } else if (e.key === 'ArrowUp') {
      e.preventDefault()
      if (!open) show()
      else move(active - 1)
    } else if (e.key === 'Home' && open) {
      e.preventDefault()
      move(0)
    } else if (e.key === 'End' && open) {
      e.preventDefault()
      move(flat.length - 1)
    } else if (e.key === 'Enter' && open) {
      e.preventDefault()
      if (flat[active]) pick(flat[active])
    } else if (e.key === 'Escape' && open) {
      e.preventDefault()
      e.stopPropagation()
      close()
    }
  }

  const list = (
    <div id={listId} role="listbox" aria-label={label} className="flex flex-col">
      {sections.map((s, si) => (
        <div key={`${si}-${s.title}`} role="group" aria-label={s.title || undefined}>
          {s.title && <div className="px-3 pb-1 pt-2 text-[length:var(--sl-text-small)] font-medium text-muted">{s.title}</div>}
          {s.options.map((o) => {
            const i = flat.indexOf(o)
            return (
              <div
                key={`${s.title}-${o.id}`}
                id={optionId(i)}
                role="option"
                aria-selected={o.id === value}
                onMouseDown={(e) => e.preventDefault()}
                onMouseMove={() => active !== i && setActive(i)}
                onClick={() => pick(o)}
                className={cn(
                  'flex cursor-pointer flex-wrap items-baseline gap-x-2 px-3 py-1.5 text-ink',
                  mobile && 'min-h-[var(--sl-target-min)] items-center py-2',
                  i === active && 'bg-sunken',
                  o.id === value && 'font-medium',
                )}
              >
                <span className="min-w-0 break-words">{o.label}</span>
                {o.hint && <span className="text-[length:var(--sl-text-small)] font-normal text-muted">{o.hint}</span>}
              </div>
            )
          })}
        </div>
      ))}
      {flat.length === 0 && <div className="px-3 py-3 text-muted">{tr('Aucun résultat')}</div>}
    </div>
  )
  const live = (
    <span aria-live="polite" className="sr-only">
      {open ? announce(flat.length) : ''}
    </span>
  )
  const searchProps = {
    role: 'combobox' as const,
    'aria-expanded': open,
    'aria-controls': open ? listId : undefined,
    'aria-autocomplete': 'list' as const,
    'aria-activedescendant': open && flat.length ? optionId(active) : undefined,
    autoComplete: 'off',
    onKeyDown: onKey,
  }

  if (mobile) {
    return (
      <>
        <button
          type="button"
          id={fieldId}
          aria-describedby={hint}
          aria-invalid={invalid || undefined}
          aria-label={label}
          aria-haspopup="dialog"
          aria-expanded={open}
          disabled={disabled}
          onClick={show}
          className={cn(
            'flex min-h-control w-full items-center rounded-ui-sm border border-line-strong bg-surface px-3 py-1 text-left text-ink disabled:opacity-60',
            !selected && 'text-muted',
            className,
          )}
        >
          <span className="min-w-0 break-words">{selected?.label ?? placeholder ?? ''}</span>
        </button>
        <RadixDialog.Root open={open} onOpenChange={(o) => !o && close()}>
          <RadixDialog.Portal>
            <RadixDialog.Content className="fixed inset-0 z-70 flex flex-col bg-surface text-ink" aria-describedby={undefined}>
              <RadixDialog.Title className="sr-only">{label}</RadixDialog.Title>
              <div className="flex shrink-0 items-center gap-2 border-b border-line p-3">
                <input
                  {...searchProps}
                  autoFocus
                  aria-label={tr('Rechercher')}
                  placeholder={tr('Rechercher')}
                  value={query}
                  onChange={(e) => (setQuery(e.target.value), setActive(0))}
                  className="h-control min-w-0 flex-1 rounded-ui-sm border border-line-strong bg-surface px-3 text-ink focus-visible:border-focus"
                />
                <RadixDialog.Close className="flex h-control shrink-0 items-center justify-center rounded-ui-sm px-3 text-muted hover:bg-sunken hover:text-ink">{tr('Fermer')}</RadixDialog.Close>
              </div>
              <div className="min-h-0 flex-1 overflow-y-auto overscroll-contain pb-[var(--sl-safe-bottom)]">{list}</div>
              {live}
            </RadixDialog.Content>
          </RadixDialog.Portal>
        </RadixDialog.Root>
      </>
    )
  }

  return (
    <div
      ref={box}
      className={cn('relative', !/(^|\s)w-/.test(className ?? '') && 'w-full', className)}
      onBlur={(e) => !box.current?.contains(e.relatedTarget as Node | null) && close()}
    >
      <input
        {...searchProps}
        ref={field}
        id={fieldId}
        aria-describedby={hint}
        aria-invalid={invalid || undefined}
        aria-label={label}
        placeholder={placeholder}
        disabled={disabled}
        value={open ? query : (selected?.label ?? '')}
        onChange={(e) => {
          if (!open) setOpen(true)
          setQuery(e.target.value)
          setActive(0)
        }}
        // Au-delà de 30 choix, activer le champ ouvre la liste ; en dessous, un appui suffit
        onFocus={() => options.length > OPEN_FROM && !open && show()}
        onClick={() => !open && show()}
        className="h-control w-full rounded-ui-sm border border-line-strong bg-surface px-3 pr-8 text-ink transition-colors placeholder:text-muted hover:border-muted focus-visible:border-focus"
      />
      <span aria-hidden="true" className="pointer-events-none absolute right-3 top-1/2 -translate-y-1/2 text-muted">
        <IconChevronDown size={16} />
      </span>
      {open && (
        // Dans le flux, pas en surimpression : une fenêtre qui défile ne la rogne pas (vérification 0.4.1)
        <div className="mt-1 max-h-72 w-full min-w-56 overflow-y-auto rounded-ui-sm border border-line bg-surface shadow-pop">{list}</div>
      )}
      {live}
    </div>
  )
}
