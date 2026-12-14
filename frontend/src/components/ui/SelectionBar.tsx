import { useEffect, useRef } from 'react'

import { cn } from '../../lib/cn'
import { tr } from '../../lib/i18n'
import { follow, type PageAction } from '../../lib/pageActions'
import { Button } from './Button'
import { ActionsButton } from './ContextMenu'

/**
 * Barre d'actions d'une sélection (actions groupées, 0.8.0 ; étude `actions-groupees.md` § 3.3).
 * Elle apparaît à la première ligne cochée, collée en bas de la liste : le nombre, deux actions
 * visibles au plus (en `secondary` : ce n'est pas un second bouton plein), les autres derrière
 * « … », puis « Désélectionner ». Échap décoche tout. Au téléphone, elle prend la place du bouton
 * flottant, au-dessus de la barre du bas. Le nombre est annoncé (`aria-live`) ; la région reste
 * montée, vide, sans sélection, pour que la première annonce soit lue.
 */
export function SelectionBar({ count, label, actions, onClear, cleared = false }: {
  count: number
  /** « 5 projets » : le nom vient de l'écran */
  label: string
  actions: PageAction[]
  onClear: () => void
  /** La sélection vient d'être vidée par un changement de filtre : la barre le dit */
  cleared?: boolean
}) {
  // Au téléphone, la barre prend la place du bouton flottant (`motion.css`)
  useEffect(() => {
    if (count === 0) return
    document.documentElement.dataset.selecting = ''
    return () => void delete document.documentElement.dataset.selecting
  }, [count])
  // La sélection vidée emporte ses boutons : le focus, sinon perdu en haut de page, revient à la
  // région, qui reste montée (RGAA 12.8 ; panel « après » de la 0.8.0)
  const region = useRef<HTMLDivElement>(null)
  const had = useRef(count)
  useEffect(() => {
    if (had.current > 0 && count === 0 && document.activeElement === document.body) region.current?.focus()
    had.current = count
  }, [count])
  useEffect(() => {
    if (count === 0) return
    const onKey = (e: KeyboardEvent) => {
      // Une fenêtre, un menu ou une liste ouverts, ou un champ en saisie, gardent leur Échap
      // (une case de ligne n'est pas une saisie : Échap y décoche tout ; une liste de choix qui se
      // ferme sur Échap l'annonce par `preventDefault`)
      const typing = e.target instanceof Element && e.target.closest('textarea, select, input:not([type=checkbox]):not([type=radio]), [contenteditable="true"]') !== null
      if (e.key !== 'Escape' || e.defaultPrevented || typing || document.querySelector('[role="dialog"], [role="alertdialog"], [role="menu"]')) return
      onClear()
    }
    document.addEventListener('keydown', onKey)
    return () => document.removeEventListener('keydown', onKey)
  }, [count, onClear])

  const shown = actions.slice(0, 2)
  const rest = actions.slice(2)
  return (
    <div
      ref={region}
      tabIndex={-1}
      role="region"
      aria-label={tr('Sélection')}
      className={cn(
        'outline-none',
        count > 0 &&
          'sl-selection-bar sticky bottom-0 z-20 flex flex-wrap items-center gap-2 border-t border-line bg-surface py-2 max-lg:fixed max-lg:inset-x-0 max-lg:bottom-[calc(var(--sl-tabbar-h)+var(--sl-safe-bottom))] max-lg:px-[var(--sl-fab-inset)] max-lg:shadow-pop print:hidden',
      )}
    >
      <p aria-live="polite" className={cn('m-0', count > 0 ? 'mr-auto font-semibold' : 'sr-only')}>
        {count > 0 ? label : cleared ? tr('Sélection vidée : la liste a changé') : ''}
      </p>
      {count > 0 && (
        <>
          {shown.map((a) => (
            // Une action impossible le dit en clair, visible au doigt (`blocked`), pas dans une bulle
            <Button key={a.label} variant={a.danger ? 'danger' : 'secondary'} disabled={a.disabled && !a.title} title={a.title} blocked={a.disabled ? a.title : undefined} reasonBeside onClick={() => follow(a)}>
              {a.label}
            </Button>
          ))}
          {rest.length > 0 && <ActionsButton actions={rest} label={tr('Autres actions sur la sélection')} />}
          <Button variant="ghost" onClick={onClear}>
            {tr('Désélectionner')}
          </Button>
        </>
      )}
    </div>
  )
}

/**
 * Case d'une ligne à sélectionner (0.8.0), commune au tableau commun et aux listes propres à un
 * écran : case native, cible de `--sl-target-min`, Maj et clic pour un intervalle (`range`).
 */
export function RowCheck({ checked, mixed = false, disabled, label, onToggle, className }: {
  checked: boolean
  mixed?: boolean
  disabled?: boolean
  label: string
  onToggle: (range: boolean) => void
  className?: string
}) {
  return (
    <label className={cn('inline-flex min-h-[var(--sl-target-min)] min-w-[var(--sl-target-min)] shrink-0 cursor-pointer items-center justify-center', className)}>
      <input
        type="checkbox"
        aria-label={label}
        checked={checked}
        disabled={disabled}
        ref={(el) => void (el && (el.indeterminate = mixed))}
        onChange={() => undefined}
        onClick={(e) => onToggle(e.shiftKey)}
        className="size-4 accent-[var(--sl-accent)]"
      />
    </label>
  )
}
