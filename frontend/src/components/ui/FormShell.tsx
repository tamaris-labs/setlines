import * as RadixDialog from '@radix-ui/react-dialog'
import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  type FormEvent,
  type ReactNode,
} from 'react'

import { FULL_SCREEN_FORM_QUERY, useMediaQuery } from '../../lib/breakpoint'
import { cn } from '../../lib/cn'
import { tr } from '../../lib/i18n'
import { type Issue, looseIssues } from '../../lib/apiError'
import { Button } from './Button'
import { askDiscard } from './confirm'
import { DIALOG_CLOSE } from './dialogClasses'
import { ErrorNotice } from './ErrorNotice'
import { onToaster, useFocusOrigin } from './focusOrigin'
import { FormIssuesContext, useFormIssue } from './formContext'
import { CodedName } from './CodeMark'

export { useFormIssue }

/**
 * Coque des fenêtres de saisie (cahier des composants 0.7, § 2) : un titre fixé en haut, un corps
 * qui défile seul, un pied fixé en bas. La fenêtre reste ouverte tant que l'enregistrement n'a pas
 * réussi, range les erreurs sous leurs champs et demande « Abandonner la saisie ? » avant de
 * perdre une saisie. Créer et modifier passent par le même panneau (décision 2) ; au téléphone,
 * une saisie prend tout l'écran (décision 14).
 */
export type FormShellVariant = 'side' | 'center' | 'page'

export interface FormShellProps {
  variant: FormShellVariant
  /** side et center ; page est toujours affichée */
  open?: boolean
  onClose: () => void
  /** Le seul titre. Il nomme la fenêtre pour les lecteurs d'écran, même avec titleSlot */
  title: string
  /** Code court de l'objet de la fiche (1.2.0) : devant le titre, sur deux lignes au plus */
  code?: string | null
  /** Fiche dont le titre se modifie : le champ remplace le titre affiché */
  titleSlot?: ReactNode
  description?: ReactNode
  children: ReactNode
  /** Contrôles de l'écran avant l'envoi : une liste vide laisse partir */
  validate?: () => Issue[]
  /** L'enregistrement. La coque reste ouverte tant que la promesse n'a pas réussi */
  onSubmit?: () => Promise<unknown>
  /** Après le succès ; à défaut, onClose */
  onDone?: () => void
  /** Bouton plein, verbe et objet : « Créer le risque ». Absent : fiche en lecture ou à la volée */
  submitLabel?: string
  /** Libellé pendant l'envoi quand il doit changer (« Import en cours… ») */
  busyLabel?: string
  /** Envoi qui détruit (« Effacer les données de la personne ») : le bouton plein passe en danger */
  destructive?: boolean
  /** « Annuler » ; « Fermer » quand il n'y a pas de submitLabel */
  cancelLabel?: string
  /** Action destructrice, seule à gauche du pied : « Supprimer le risque » */
  danger?: { label: string; onClick: () => void }
  /** Action d'appoint du pied : « Créer encore » */
  extra?: ReactNode
  /** Une action du pied qui enregistre par elle-même (« Renvoyer en instance ») est en cours :
   * le bouton plein attend, la fenêtre aussi (relecture de la 0.7.1, double envoi) */
  pending?: boolean
  /** La saisie a-t-elle changé ? À défaut, la coque le déduit de la première frappe */
  dirty?: boolean
  /** Rend les FormValue à la place des champs, sans pied d'enregistrement */
  readOnly?: boolean
}

/** Erreur levée quand la personne renonce au motif d'un écart (`ReasonDeclined`) : rien à dire */
const declined = (error: unknown) => Boolean((error as { declined?: boolean } | null)?.declined)

/**
 * `onSubmit` d'un enregistrement qui notifie lui-même son échec et dit s'il a réussi (0.7.2) : la
 * fenêtre attend, se ferme au succès, reste ouverte à l'échec sans second message.
 */
export async function mustSucceed(done: Promise<boolean>): Promise<void> {
  if (!(await done)) throw Object.assign(new Error('declined'), { declined: true })
}

const FIELD_CONTROL = 'input:not([type="hidden"]), select, textarea, [contenteditable="true"], button'

/** Mécanique commune aux trois variantes : envoi, erreurs, garde de fermeture */
function useShell({ open = true, onClose, validate, onSubmit, onDone, dirty, submitLabel, readOnly, pending }: FormShellProps) {
  const [busy, setBusy] = useState(false)
  const [typed, setTyped] = useState(false)
  const [issues, setIssues] = useState<Issue[]>([])
  const [failure, setFailure] = useState<unknown>(null)
  // Tour d'envoi : l'effet de focus ne joue qu'une fois par refus
  const [attempt, setAttempt] = useState(0)
  // Une fenêtre gardée montée (`open` contrôlé) repart vierge à chaque ouverture : ni erreur
  // d'avant, ni « Abandonner la saisie ? » sur un formulaire remis à zéro (relecture de la 0.7.1)
  useEffect(() => {
    if (open) return
    setTyped(false)
    setIssues([])
    setFailure(null)
    setAttempt(0)
  }, [open])
  const fields = useRef(new Map<string, number>())
  const asking = useRef(false)
  const closeAfter = useRef(false)
  const body = useRef<HTMLDivElement>(null)
  const notice = useRef<HTMLDivElement>(null)

  const register = useCallback((name: string) => {
    fields.current.set(name, (fields.current.get(name) ?? 0) + 1)
    return () => {
      const n = (fields.current.get(name) ?? 1) - 1
      if (n > 0) fields.current.set(name, n)
      else fields.current.delete(name)
    }
  }, [])
  const context = useMemo(() => ({ issues, register }), [issues, register])

  const changed = dirty ?? (typed && !readOnly && Boolean(submitLabel))

  /** Toutes les fermetures (croix, Échap, clic dehors, « Annuler ») passent ici */
  const requestClose = useCallback(async () => {
    if (asking.current) return
    // Pendant un envoi, la fermeture attend sa fin
    if (busy) {
      closeAfter.current = true
      return
    }
    if (changed) {
      asking.current = true
      const ok = await askDiscard()
      asking.current = false
      if (!ok) return
    }
    onClose()
  }, [busy, changed, onClose])

  /** Une frappe dans le corps, pas un événement remonté d'un portail (liste plein écran, menu) */
  const onEdit = (e: { target: EventTarget }) => {
    if (!typed && body.current?.contains(e.target as Node)) setTyped(true)
  }

  const submit = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault()
    // Un formulaire d'une fenêtre fille, rendu dans un portail, remonte jusqu'ici : il n'est pas le nôtre
    if (e.target !== e.currentTarget) return
    e.stopPropagation()
    if (busy || pending || !onSubmit) return
    const local = validate?.() ?? []
    setFailure(null)
    if (local.length) {
      setIssues(local)
      setAttempt((n) => n + 1)
      return
    }
    setIssues([])
    setBusy(true)
    try {
      await onSubmit()
      setBusy(false)
      setTyped(false)
      closeAfter.current = false
      ;(onDone ?? onClose)()
    } catch (error) {
      setBusy(false)
      if (!declined(error)) {
        const list = (error as { issues?: Issue[] } | null)?.issues
        setIssues(Array.isArray(list) && list.length ? list : [])
        setFailure(error)
        setAttempt((n) => n + 1)
      }
      if (closeAfter.current) {
        closeAfter.current = false
        void requestClose()
      }
    }
  }

  // Après un refus : le premier champ en erreur prend le focus et revient à l'écran ; sinon le bandeau
  useEffect(() => {
    if (!attempt) return
    const target = issues.find((i) => i.field && fields.current.has(i.field))
    const holder = target ? [...(body.current?.querySelectorAll<HTMLElement>('[data-field]') ?? [])].find((el) => el.dataset.field === target.field) : null
    const control = holder?.querySelector<HTMLElement>(FIELD_CONTROL)
    if (control) {
      // Un champ en erreur dans un pli fermé : le pli s'ouvre d'abord (0.7.3, ergonome)
      const fold = control.closest('details')
      if (fold && !fold.open) fold.open = true
      control.focus()
      control.scrollIntoView?.({ block: 'center' })
    } else {
      notice.current?.focus()
      notice.current?.scrollIntoView?.({ block: 'nearest' })
    }
  }, [attempt]) // eslint-disable-line react-hooks/exhaustive-deps -- une fois par refus

  // Erreurs sans champ affiché : au bandeau, en haut du corps
  const loose = attempt
    ? failure
      ? looseIssues(failure, [...fields.current.keys()])
      : issues.filter((i) => !i.field || !fields.current.has(i.field))
    : []
  const onFields = issues.filter((i) => i.field && fields.current.has(i.field)).length

  return { busy, changed, context, requestClose, onEdit, submit, body, notice, loose, onFields, attempt }
}

type Shell = ReturnType<typeof useShell>

/** Corps : le bandeau d'erreur en haut, puis les champs ; il défile seul */
function Body({ shell, children, className }: { shell: Shell; children: ReactNode; className?: string }) {
  return (
    <div
      ref={shell.body}
      onInputCapture={shell.onEdit}
      onChangeCapture={shell.onEdit}
      className={cn('flex flex-col gap-4', className)}
    >
      {/* Synthèse annoncée après un refus : le lecteur d'écran sait qu'il y a quelque chose à corriger */}
      <p className="sr-only" aria-live="polite">
        {shell.attempt && shell.onFields
          ? shell.onFields === 1
            ? tr('1 champ à corriger')
            : tr('{n} champs à corriger', { n: shell.onFields })
          : ''}
      </p>
      {shell.loose.length > 0 && <ErrorNotice ref={shell.notice} error={shell.loose} />}
      {children}
    </div>
  )
}

/** Pied : de gauche à droite (de haut en bas sous 640 px) l'appoint, le danger, « Annuler », le plein */
function Footer({ shell, props, className }: { shell: Shell; props: FormShellProps; className?: string }) {
  const { submitLabel, busyLabel, cancelLabel, danger, extra, readOnly, destructive } = props
  const saving = Boolean(submitLabel) && !readOnly
  return (
    <div
      className={cn(
        'sl-dialog-footer flex shrink-0 flex-wrap items-center justify-end gap-2 border-t border-line bg-surface px-[var(--sl-dialog-pad)] pt-3 pb-[calc(0.75rem+var(--sl-safe-bottom))]',
        'max-sm:flex-col max-sm:items-stretch max-sm:[&>*]:w-full max-sm:[&>*]:justify-center',
        // Au téléphone, l'appoint (dans son enveloppe) et un bouton bloqué prennent aussi toute la largeur
        'max-sm:[&>.contents>*]:w-full max-sm:[&_[data-blocked]]:w-full max-sm:[&>span]:items-stretch max-sm:[&>span]:text-center',
        className,
      )}
    >
      {/* Pendant l'envoi, l'action d'appoint ne part pas : un clic (souris ou clavier) est retenu */}
      {extra && (
        <div
          className="contents"
          onClickCapture={(e) => {
            if (!shell.busy) return
            e.preventDefault()
            e.stopPropagation()
          }}
        >
          {extra}
        </div>
      )}
      {danger && (
        <Button variant="danger" onClick={danger.onClick} className="sm:mr-auto max-sm:mb-2" disabled={shell.busy || Boolean(props.pending)}>
          {danger.label}
        </Button>
      )}
      <Button variant="ghost" onClick={() => void shell.requestClose()}>
        {cancelLabel ?? (saving ? tr('Annuler') : tr('Fermer'))}
      </Button>
      {saving && (
        <Button type="submit" variant={destructive ? 'danger' : 'primary'} busy={shell.busy || Boolean(props.pending)} busyLabel={busyLabel}>
          {submitLabel}
        </Button>
      )}
    </div>
  )
}

/** Fermer, 44 px au doigt : le glyphe tombe sur le bord droit des champs. La racine renvoie la
 * fermeture à la garde (`requestClose`), comme Échap et le clic au-dehors */
function CloseCross() {
  return (
    <RadixDialog.Close aria-label={tr('Fermer')} className={DIALOG_CLOSE}>
      <svg aria-hidden="true" viewBox="0 0 16 16" width="16" height="16" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round">
        <path d="M4 4l8 8M12 4l-8 8" />
      </svg>
    </RadixDialog.Close>
  )
}

const TITLE = 'm-0 text-[length:var(--sl-dialog-title)] leading-tight font-display-style text-ink'

const PANEL: Record<'side' | 'center', string> = {
  side:
    'fixed inset-y-0 right-0 z-70 flex h-dvh w-full flex-col border-l border-line bg-surface text-ink shadow-pop ' +
    // Au-dessus du clavier du téléphone et de la tablette (lib/keyboard, 0.7.3)
    'max-lg:top-[var(--sl-visual-top,0px)] max-lg:bottom-[var(--sl-keyboard-inset,0px)] max-lg:h-auto ' +
    'sm:w-[var(--sl-dialog-w-side)]',
  center:
    'fixed z-70 flex flex-col bg-surface text-ink shadow-pop ' +
    // Plein écran sous 768 px (question 5, 0.7.3) ; le panneau latéral garde 640 px
    'max-md:inset-x-0 max-md:top-[var(--sl-visual-top,0px)] max-md:bottom-[var(--sl-keyboard-inset,0px)] max-md:w-full ' +
    'md:top-[calc(var(--sl-visual-top,0px)+12vh)] md:left-1/2 md:max-h-[calc(var(--sl-visual-h,100dvh)-12vh-16px)] md:w-[min(var(--sl-dialog-w-center),calc(100vw-32px))] md:-translate-x-1/2 md:rounded-ui md:border md:border-line',
}

export function FormShell(props: FormShellProps) {
  const { variant, open = true, title, titleSlot, description, children, code } = props
  const named = code ? <CodedName code={code} name={title} lines={2} /> : title
  const shell = useShell(props)
  const mobile = useMediaQuery(FULL_SCREEN_FORM_QUERY)
  const restoreFocus = useFocusOrigin(variant === 'page' ? true : open)
  const heading = useRef<HTMLHeadingElement>(null)

  // Variante page : une saisie changée retient la fermeture de l'onglet
  useEffect(() => {
    if (variant !== 'page' || !shell.changed) return
    const hold = (e: BeforeUnloadEvent) => e.preventDefault()
    window.addEventListener('beforeunload', hold)
    return () => window.removeEventListener('beforeunload', hold)
  }, [variant, shell.changed])

  const form = (inner: ReactNode) => (
    <FormIssuesContext.Provider value={shell.context}>
      <form noValidate onSubmit={(e) => void shell.submit(e)} className="flex min-h-0 flex-1 flex-col">
        {inner}
      </form>
    </FormIssuesContext.Provider>
  )

  if (variant === 'page') {
    return (
      // Dans l'écran : une carte, son pied collé en bas de la fenêtre du navigateur (au-dessus de
      // la barre du bas au téléphone)
      <section aria-label={title} className="flex w-full max-w-[var(--sl-form-max)] flex-col rounded-ui border border-line bg-surface px-[var(--sl-dialog-pad)] pt-[var(--sl-dialog-pad)]">
        {form(
          <>
            {description && <p className="mt-0 mb-4 text-muted">{description}</p>}
            <Body shell={shell} className="pb-4">{children}</Body>
            <Footer
              shell={shell}
              props={props}
              className="sticky bottom-0 z-10 -mx-[var(--sl-dialog-pad)] rounded-b-ui max-lg:bottom-[calc(var(--sl-tabbar-h)+var(--sl-safe-bottom))] max-lg:pb-3"
            />
          </>,
        )}
      </section>
    )
  }

  return (
    <RadixDialog.Root open={open} onOpenChange={(o) => !o && void shell.requestClose()}>
      <RadixDialog.Portal>
        {/* Au-dessus de l'en-tête mobile (z-50) et du volet de navigation */}
        <RadixDialog.Overlay className={cn('sl-overlay fixed inset-0 z-60', variant === 'side' ? 'bg-overlay/40' : 'bg-overlay')} />
        <RadixDialog.Content
          data-form-shell={variant}
          className={PANEL[variant]}
          onEscapeKeyDown={(e) => {
            e.preventDefault()
            void shell.requestClose()
          }}
          onPointerDownOutside={(e) => {
            e.preventDefault()
            if (!onToaster(e)) void shell.requestClose()
          }}
          // Le focus qui sort (vers une notification) ne ferme rien
          onInteractOutside={(e) => e.preventDefault()}
          onOpenAutoFocus={(e) => {
            e.preventDefault()
            const content = e.currentTarget as HTMLElement | null
            // Au téléphone, le clavier ne s'ouvre pas de lui-même (0.3.1) : le titre reçoit le focus
            if (mobile) {
              heading.current?.focus()
              return
            }
            const own = content?.querySelector<HTMLElement>('[data-autofocus]')
            const first = shell.body.current?.querySelector<HTMLElement>('input:not([type="hidden"]):not([disabled]), select:not([disabled]), textarea:not([disabled]), [contenteditable="true"]')
            ;(own ?? first ?? heading.current)?.focus()
          }}
          onCloseAutoFocus={restoreFocus}
        >
          {/* Plein écran (panneau sous 640 px, fenêtre centrée sous 768 px) : marge de l'encoche (0.7.4) */}
          <div className={cn('flex shrink-0 items-start gap-2 border-b border-line px-[var(--sl-dialog-pad)] pt-[var(--sl-dialog-pad)] pb-3', variant === 'side' ? 'max-sm:pt-[calc(var(--sl-dialog-pad)+var(--sl-safe-top))]' : 'max-md:pt-[calc(var(--sl-dialog-pad)+var(--sl-safe-top))]')}>
            <div className="flex min-w-0 flex-1 flex-col gap-1">
              <RadixDialog.Title ref={heading} tabIndex={-1} className={cn(TITLE, titleSlot && 'sr-only', 'outline-none')}>
                {named}
              </RadixDialog.Title>
              {titleSlot}
              {description ? (
                <RadixDialog.Description className="m-0 text-muted">{description}</RadixDialog.Description>
              ) : (
                <RadixDialog.Description className="sr-only">{title}</RadixDialog.Description>
              )}
            </div>
            <CloseCross />
          </div>
          {form(
            <>
              <Body shell={shell} className="min-h-0 flex-1 overflow-y-auto overscroll-contain px-[var(--sl-dialog-pad)] py-4">
                {children}
              </Body>
              <Footer shell={shell} props={props} />
            </>,
          )}
        </RadixDialog.Content>
      </RadixDialog.Portal>
    </RadixDialog.Root>
  )
}

/** Une colonne sous 640 px, deux au-delà, écart de 16 px */
export function FormGrid({ children }: { children: ReactNode }) {
  return <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">{children}</div>
}

/** Lecture seule : libellé au-dessus, valeur, « — » si vide ; jamais un champ désactivé */
export function FormValue({ label, value }: { label: string; value: ReactNode }) {
  const empty = value === null || value === undefined || value === ''
  return (
    <div className="flex flex-col gap-0.5">
      <span className="font-medium">{label}</span>
      <span className={cn(empty && 'text-muted')}>{empty ? '—' : value}</span>
    </div>
  )
}
