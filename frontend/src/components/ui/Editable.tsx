import { isValidElement, useEffect, useRef, useState, type ReactNode } from 'react'

import type { ImageTarget } from '../../api'
import { cn } from '../../lib/cn'
import { tr } from '../../lib/i18n'
import { plainText } from '../../lib/richText'
import { RichText } from './RichText'
import { RichTextEditor } from './RichTextEditor'

/** Texte d'un affichage simple (chaîne, ou élément dont l'enfant est une chaîne) : le nom lu du
 * bouton reprend ainsi ce que l'on voit (WCAG 2.5.3, étude gestion de projet G9). */
function textOf(node: ReactNode): string | undefined {
  if (typeof node === 'string' || typeof node === 'number') return String(node)
  if (isValidElement<{ children?: ReactNode }>(node)) return textOf(node.props.children)
  return undefined
}


/**
 * Édition en place : on lit la valeur, un clic (ou Entrée) passe en saisie, Entrée ou la perte du
 * focus valide, Échap annule. Aucune fenêtre modale pour une modification simple.
 */
interface EditableProps<T> {
  value: T
  onSave: (value: T) => void
  label: string
  display?: ReactNode
  placeholder?: string
  className?: string
  disabled?: boolean
}

const readClass =
  'group/edit inline-flex max-w-full items-baseline gap-1.5 rounded-ui-xs px-1 -mx-1 text-left ' +
  'hover:bg-sunken focus-visible:bg-sunken disabled:hover:bg-transparent disabled:cursor-default'
const inputClass =
  'rounded-ui-xs border border-focus bg-surface px-1.5 text-ink outline-none -mx-1.5 max-w-full'

function Pencil() {
  return (
    <svg aria-hidden="true" viewBox="0 0 16 16" width="12" height="12" className="shrink-0 self-center text-muted opacity-0 group-hover/edit:opacity-100">
      <path d="M11 2.5l2.5 2.5L6 12.5H3.5V10z" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinejoin="round" />
    </svg>
  )
}

function useEditing<T>(value: T, startEditing = false) {
  const [editing, setEditing] = useState(startEditing)
  const [draft, setDraft] = useState(value)
  useEffect(() => {
    if (!editing) setDraft(value)
  }, [value, editing])
  return { editing, setEditing, draft, setDraft }
}

export function EditableText({
  value,
  onSave,
  label,
  display,
  placeholder = tr('Ajouter…'),
  className,
  multiline = false,
  disabled,
  maxLength = 200,
  images,
  autoEdit = false,
}: EditableProps<string> & {
  /** Ligne tout juste créée : la saisie est ouverte d'emblée, son nom sélectionné (le focus y va) */
  autoEdit?: boolean
  /** Texte long : mise en page légère, liens, images (0.1.14) */
  multiline?: boolean
  maxLength?: number
  /** Objet qui range les images collées dans le texte */
  images?: ImageTarget
}) {
  const { editing, setEditing, draft, setDraft } = useEditing(value, autoEdit && !disabled)
  const ref = useRef<HTMLInputElement & HTMLTextAreaElement>(null)
  useEffect(() => {
    if (!editing) return
    // Texte long : le curseur à la fin ; libellé court : tout sélectionné pour le remplacer
    const el = ref.current
    if (multiline && el) {
      el.focus()
      el.setSelectionRange(el.value.length, el.value.length)
    } else el?.select()
  }, [editing, multiline])

  const commit = () => {
    setEditing(false)
    if (draft.trim() !== value.trim()) onSave(draft.trim())
  }

  if (editing) {
    const common = {
      ref,
      'aria-label': label,
      value: draft,
      maxLength,
      onChange: (e: { target: { value: string } }) => setDraft(e.target.value),
      onBlur: commit,
      onKeyDown: (e: { key: string; ctrlKey: boolean; metaKey: boolean; preventDefault(): void }) => {
        if (e.key === 'Escape') {
          setDraft(value)
          setEditing(false)
        }
        if (e.key === 'Enter' && (!multiline || e.ctrlKey || e.metaKey)) {
          e.preventDefault()
          commit()
        }
      },
    }
    if (multiline)
      return (
        <RichTextEditor
          autoFocus
          aria-label={label}
          value={draft}
          rows={4}
          images={images}
          onChange={setDraft}
          onLeave={commit}
          onKeyDown={common.onKeyDown}
          className={className}
        />
      )
    return <input {...common} className={cn(inputClass, 'w-full', className)} />
  }

  if (multiline && !display) {
    // Texte enrichi : rendu (liens, images) hors du bouton, qui ne peut contenir de lien
    return (
      <div
        className={cn('group/edit -mx-1 flex max-w-full items-start gap-1.5 rounded-ui-xs px-1', !disabled && 'hover:bg-sunken', className)}
        onClick={(e) => {
          if (!disabled && !(e.target as HTMLElement).closest('a, button')) setEditing(true)
        }}
      >
        <div className="min-w-0 flex-1">{value ? <RichText text={value} /> : <span className="text-muted italic">{placeholder}</span>}</div>
        {!disabled && (
          <button
            type="button"
            aria-label={tr('{label} : {v}. Modifier', { label, v: value ? plainText(value).slice(0, 80) : tr('non renseigné') })}
            onClick={() => setEditing(true)}
            className="mt-0.5 shrink-0 rounded-ui-xs p-1 focus-visible:bg-sunken"
          >
            <Pencil />
          </button>
        )}
      </div>
    )
  }

  return (
    <button
      type="button"
      disabled={disabled}
      aria-label={tr('{label} : {v}. Modifier', { label, v: textOf(display) ?? (value || tr('non renseigné')) })}
      onClick={() => setEditing(true)}
      className={cn(readClass, className)}
    >
      <span className={cn(!value && 'text-muted italic')}>{display ?? (value || placeholder)}</span>
      {!disabled && <Pencil />}
    </button>
  )
}

export function EditableNumber({
  value,
  onSave,
  label,
  display,
  className,
  min = 0,
  max,
  step = 1,
  suffix,
  disabled,
}: EditableProps<number> & { min?: number; max?: number; step?: number; suffix?: string }) {
  const { editing, setEditing, draft, setDraft } = useEditing(value)

  const commit = () => {
    setEditing(false)
    const clean = Math.min(max ?? Infinity, Math.max(min, Number(draft)))
    if (Number.isFinite(clean) && clean !== value) onSave(clean)
  }

  if (editing) {
    return (
      <span className="inline-flex items-baseline gap-1">
        <input
          autoFocus
          type="number"
          aria-label={label}
          value={draft}
          min={min}
          max={max}
          step={step}
          onChange={(e) => setDraft(Number(e.target.value))}
          onBlur={commit}
          onKeyDown={(e) => {
            if (e.key === 'Escape') {
              setDraft(value)
              setEditing(false)
            }
            if (e.key === 'Enter') commit()
          }}
          className={cn(inputClass, 'w-28 font-data', className)}
        />
        {suffix && <span className="text-muted">{suffix}</span>}
      </span>
    )
  }

  return (
    <button
      type="button"
      disabled={disabled}
      aria-label={tr('{label} : {v}. Modifier', { label, v: textOf(display) ?? `${value}${suffix ? ` ${suffix}` : ''}` })}
      onClick={() => setEditing(true)}
      className={cn(readClass, className)}
    >
      <span>{display ?? `${value}${suffix ? ` ${suffix}` : ''}`}</span>
      {!disabled && <Pencil />}
    </button>
  )
}

export function EditableDate({
  value,
  onSave,
  label,
  display,
  className,
  disabled,
}: EditableProps<string | null>) {
  const { editing, setEditing, draft, setDraft } = useEditing(value)

  if (editing) {
    return (
      <input
        autoFocus
        type="date"
        aria-label={label}
        value={draft ?? ''}
        onChange={(e) => setDraft(e.target.value || null)}
        onBlur={() => {
          setEditing(false)
          if (draft && draft !== value) onSave(draft)
        }}
        onKeyDown={(e) => {
          if (e.key === 'Escape') {
            setDraft(value)
            setEditing(false)
          }
          if (e.key === 'Enter') (e.target as HTMLInputElement).blur()
        }}
        className={cn(inputClass, 'font-data', className)}
      />
    )
  }

  return (
    <button
      type="button"
      disabled={disabled}
      aria-label={tr('{label} : {v}. Modifier', { label, v: textOf(display) ?? value ?? tr('non renseignée') })}
      onClick={() => setEditing(true)}
      className={cn(readClass, className)}
    >
      <span className={cn(!value && 'text-muted italic')}>{display ?? (value || tr('Ajouter une date'))}</span>
      {!disabled && <Pencil />}
    </button>
  )
}

export function EditableSelect<T extends string>({
  value,
  onSave,
  label,
  options,
  className,
  disabled,
}: EditableProps<T> & { options: readonly (readonly [T, string])[] }) {
  return (
    <select
      aria-label={label}
      value={value}
      disabled={disabled}
      onChange={(e) => onSave(e.target.value as T)}
      className={cn(
        'cursor-pointer rounded-full border border-line bg-sunken px-2.5 py-0.5 text-[length:var(--sl-text-small)] font-medium text-ink',
        'hover:border-line-strong',
        className,
      )}
    >
      {options.map(([v, text]) => (
        <option key={v} value={v}>
          {text}
        </option>
      ))}
    </select>
  )
}
