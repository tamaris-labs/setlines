import { dateLang } from '../../lib/format'
import {
  forwardRef,
  useContext,
  useEffect,
  useId,
  type InputHTMLAttributes,
  type KeyboardEvent,
  type ReactNode,
  type SelectHTMLAttributes,
  type TextareaHTMLAttributes,
} from 'react'

import { cn } from '../../lib/cn'
import { Required } from './Detail'
import { FormIssuesContext, useFormIssue } from './formContext'

const base =
  'h-control rounded-ui-sm border border-line-strong bg-surface px-3 text-ink ' +
  'placeholder:text-muted transition-colors hover:border-muted focus-visible:border-focus ' +
  // Champ en erreur (cahier 0.7, § 4.1) : la bordure de danger, posée par aria-invalid
  'aria-invalid:border-danger'

/** Pleine largeur par défaut ; une largeur donnée par l'appelant (w-40, w-auto…) l'emporte. */
const control = (className?: string) => cn(base, !/(^|\s)w-/.test(className ?? '') && 'w-full', className)

export const Input = forwardRef<HTMLInputElement, InputHTMLAttributes<HTMLInputElement>>(
  function Input({ className, ...props }, ref) {
    // Un champ de date suit la langue de l'application : le format saisi est celui qui s'affiche (0.3.1)
    return <input ref={ref} className={control(className)} lang={props.type === 'date' ? dateLang() : undefined} {...props} />
  },
)

export const Select = forwardRef<HTMLSelectElement, SelectHTMLAttributes<HTMLSelectElement>>(
  function Select({ className, children, ...props }, ref) {
    return (
      <select ref={ref} className={cn(control(className), 'pr-8')} {...props}>
        {children}
      </select>
    )
  },
)

/** Zone de texte (cahier 0.7, § 4.2) : même habillage qu'Input, trois lignes au moins */
export const Textarea = forwardRef<HTMLTextAreaElement, TextareaHTMLAttributes<HTMLTextAreaElement>>(
  function Textarea({ className, rows = 3, ...props }, ref) {
    return <textarea ref={ref} rows={rows} className={cn(control(className), 'h-auto min-h-[calc(3lh+1rem)] py-2')} {...props} />
  },
)

interface FieldProps {
  label: string
  hint?: string
  error?: string
  /** Astérisque, dit « obligatoire » au lecteur d'écran ; le contrôle porte `aria-required` */
  required?: boolean
  /** Nom du champ dans l'API (« due_date ») : la coque y range l'erreur du serveur */
  name?: string
  /** `invalid` : une erreur s'affiche ; l'appelant le pose en `aria-invalid` */
  children: (id: string, describedBy: string | undefined, invalid: boolean) => ReactNode
}

/** Un champ affiché se déclare à la coque : son erreur s'affiche ici, pas au bandeau */
function useRegister(name: string | undefined) {
  const ctx = useContext(FormIssuesContext)
  const register = ctx?.register
  useEffect(() => (register && name ? register(name) : undefined), [register, name])
}

/** L'erreur dit quoi corriger : sa première lettre en capitale sous le champ */
const sentence = (text: string) => text.charAt(0).toLocaleUpperCase('fr') + text.slice(1)

/**
 * Champ étiqueté : libellé, aide et erreur reliés au contrôle pour les lecteurs d'écran.
 * L'erreur remplace l'aide ; à défaut d'`error`, celle de la coque pour `name`.
 */
export function Field({ label, hint, error, required, name, children }: FieldProps) {
  const id = useId()
  useRegister(name)
  const fromShell = useFormIssue(name)
  const shown = error ?? (fromShell ? sentence(fromShell) : undefined)
  const hintId = hint || shown ? `${id}-hint` : undefined
  return (
    <div className="flex flex-col gap-1.5" data-field={name}>
      {/* id du libellé : une zone de texte riche (div éditable, que `for` n'atteint pas) s'y relie */}
      <label htmlFor={id} id={`${id}-label`} className="font-medium">
        {label}
        {required && <Required />}
      </label>
      {children(id, hintId, Boolean(shown))}
      {(hint || shown) && (
        <span id={hintId} className={cn('text-[length:var(--sl-text-small)]', shown ? 'text-danger' : 'text-muted')}>
          {shown ?? hint}
        </span>
      )}
    </div>
  )
}

/**
 * Case à cocher (cahier 0.7, § 4.2) : case native, libellé cliquable, cible de
 * `--sl-target-min`. Elle agit tout de suite, sauf dans un formulaire qui le dit.
 */
export function Checkbox({ label, checked, onChange, hint, disabled, name }: {
  label: ReactNode
  checked: boolean
  onChange: (checked: boolean) => void
  hint?: string
  disabled?: boolean
  name?: string
}) {
  const id = useId()
  useRegister(name)
  const issue = useFormIssue(name)
  const below = issue ? sentence(issue) : hint
  return (
    <div className="flex flex-col gap-0.5" data-field={name}>
      <label htmlFor={id} className={cn('inline-flex min-h-[var(--sl-target-min)] cursor-pointer items-start gap-2 py-[calc((var(--sl-target-min)-1lh)/2)]', disabled && 'cursor-default text-muted')}>
        <input
          id={id}
          type="checkbox"
          name={name}
          checked={checked}
          disabled={disabled}
          aria-invalid={issue ? true : undefined}
          aria-describedby={below ? `${id}-hint` : undefined}
          onChange={(e) => onChange(e.target.checked)}
          className="mt-[calc((1lh-1rem)/2)] size-4 shrink-0 accent-[var(--sl-accent)]"
        />
        <span>{label}</span>
      </label>
      {below && (
        <span id={`${id}-hint`} className={cn('pl-6 text-[length:var(--sl-text-small)]', issue ? 'text-danger' : 'text-muted')}>
          {below}
        </span>
      )}
    </div>
  )
}

/**
 * Choix exclusif (cahier 0.7, § 4.2) : radios natives dans un fieldset nommé ; les flèches du
 * clavier passent d'une option à l'autre (comportement natif d'un groupe de même `name`).
 */
export function RadioGroup<T extends string>({ label, value, options, onChange, name }: {
  label: string
  value: T
  options: readonly { value: T; label: ReactNode; hint?: string }[]
  onChange: (value: T) => void
  name?: string
}) {
  const id = useId()
  useRegister(name)
  const issue = useFormIssue(name)
  const group = name ?? id
  // Les flèches suivent l'ordre affiché, même si le navigateur ne le fait pas seul
  const move = (e: KeyboardEvent<HTMLFieldSetElement>) => {
    const step = e.key === 'ArrowDown' || e.key === 'ArrowRight' ? 1 : e.key === 'ArrowUp' || e.key === 'ArrowLeft' ? -1 : 0
    if (!step) return
    e.preventDefault()
    const i = options.findIndex((o) => o.value === value)
    const next = options[(i + step + options.length) % options.length]
    if (!next) return
    onChange(next.value)
    ;[...e.currentTarget.querySelectorAll<HTMLInputElement>('input[type="radio"]')].find((r) => r.value === next.value)?.focus()
  }
  return (
    <fieldset className="m-0 flex min-w-0 flex-col gap-1 border-0 p-0" data-field={name} aria-describedby={issue ? `${id}-err` : undefined} onKeyDown={move}>
      <legend className="mb-1 p-0 font-medium">{label}</legend>
      {options.map((o) => (
        <label key={o.value} className="inline-flex min-h-[var(--sl-target-min)] cursor-pointer items-start gap-2 py-0.5">
          <input
            type="radio"
            name={group}
            value={o.value}
            checked={o.value === value}
            onChange={() => onChange(o.value)}
            className="mt-1 size-4 shrink-0 accent-[var(--sl-accent)]"
          />
          <span className="flex flex-col">
            <span>{o.label}</span>
            {o.hint && <span className="text-[length:var(--sl-text-small)] text-muted">{o.hint}</span>}
          </span>
        </label>
      ))}
      {issue && (
        <span id={`${id}-err`} className="text-[length:var(--sl-text-small)] text-danger">
          {sentence(issue)}
        </span>
      )}
    </fieldset>
  )
}
