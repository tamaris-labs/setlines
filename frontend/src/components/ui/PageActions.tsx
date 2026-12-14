import { useContext, useEffect, type ReactNode } from 'react'
import { createPortal } from 'react-dom'
import { IconCheck, IconFileSearch, IconFolderPlus, IconPlayerPlay, IconScale } from '@tabler/icons-react'

import { useMobile } from '../../lib/breakpoint'
import { registerPrimary, splitActions, type PageAction } from '../../lib/pageActions'
import { Button, linkButton } from './Button'
import { Fab } from './Fab'
import { ActionsButton, ActionsIcon } from './ContextMenu'
import { MobileBarSlot } from './PageTitle'
import { tr } from '../../lib/i18n'
import { fallbackPage, useCanQuickCreate } from '../../lib/quickCreate'
import { useRoute } from '../../lib/router'
import type { ScreenAction } from '../../lib/screenActions'

export { ActionsIcon }

function Visible({ action, primary, label }: { action: PageAction; primary?: boolean; label?: string }) {
  const variant = primary ? 'primary' : 'secondary'
  return (action.href || action.download) && !action.disabled ? (
    <a href={action.download ?? action.href} download={action.download ? '' : undefined} aria-label={action.ariaLabel} title={action.title} className={linkButton(variant)}>
      {label ?? action.label}
    </a>
  ) : (
    <Button variant={variant} disabled={action.disabled} aria-label={action.ariaLabel} title={action.title} onClick={action.onSelect}>
      {label ?? action.label}
    </Button>
  )
}

/**
 * Actions d'un écran : une action principale, les autres derrière une icône (un menu à l'ordinateur,
 * une feuille du bas au téléphone). `inline` laisse à l'ordinateur les premières actions secondaires
 * en boutons, quand la place le permet.
 */
export function PageActions({
  primary,
  primaryShort,
  primaryIcon,
  secondary = [],
  inline = 0,
}: {
  primary?: PageAction
  /** Libellé court au téléphone : « + Nouveau » plutôt que « Nouveau projet ». */
  primaryShort?: string
  /** Icône de l'action principale allongée au téléphone (un « + » n'en a pas besoin) */
  primaryIcon?: ReactNode
  secondary?: PageAction[]
  inline?: number
}) {
  // Saisie rapide (0.4.1) : un écran qui a son action principale garde la saisie rapide en dernier
  // dans « … », au téléphone comme à l'ordinateur ; sans action principale, le « + » commun en
  // tient lieu (QuickCreateFallback). Selon le seul droit de créer une tâche.
  const mobile = useMobile()
  const route = useRoute()
  // Écran sans « + » de repli (réglages, aide…) : la saisie rapide reste dans « … » au téléphone
  const quick = useCanQuickCreate(Boolean(primary) || (mobile && !fallbackPage(route.page)))
  const declared = Boolean(primary)
  useEffect(() => (declared ? registerPrimary() : undefined), [declared])
  const all = quick ? [...secondary, { label: tr('Nouvelle tâche (saisie rapide)'), group: 'quick' as const, onSelect: () => window.dispatchEvent(new CustomEvent('setline:create')) }] : secondary
  const { shown, hidden, sections, label } = splitActions(all, inline, mobile)
  return (
    <div className="flex shrink-0 items-center gap-1.5">
      {shown.map((a) => (
        <Visible key={a.label} action={a} />
      ))}
      {primary &&
        (mobile ? (
          // Téléphone (0.3.2, PR 4) : l'action principale flotte en bas à droite, hors de l'en-tête
          <Fab action={primary} short={primaryShort} icon={primaryIcon} />
        ) : (
          <Visible action={primary} primary />
        ))}
      {hidden.length > 0 && (
        // Décisions, réglages, exports, imports, saisie rapide, destructives : un filet entre chaque groupe (lot RK, règle 2)
        <ActionsButton icon label={label} actions={sections.flatMap((section, i) => (i > 0 ? ['separator' as const, ...section] : section))} />
      )}
    </div>
  )
}

/**
 * Actions d'un écran de détail (rc.18, lot RK) : à l'ordinateur, là où l'écran les place ; au
 * téléphone, dans la barre du haut, sur la ligne du titre. Rien à proposer (profil en lecture) :
 * ni bouton ni icône.
 */
/** Icône parlante de l'étape principale d'un écran de détail au téléphone (0.3.2, PR 4) */
const STEP_ICON: Record<string, ReactNode> = {
  freeze: <IconPlayerPlay size={20} stroke={2} aria-hidden="true" />,
  close: <IconCheck size={20} stroke={2} aria-hidden="true" />,
  review: <IconFileSearch size={20} stroke={2} aria-hidden="true" />,
  arbitration: <IconScale size={20} stroke={2} aria-hidden="true" />,
  accepted: <IconCheck size={20} stroke={2} aria-hidden="true" />,
  create: <IconFolderPlus size={20} stroke={2} aria-hidden="true" />,
}

/** Libellé court et icône du téléphone tirés de l'étape principale d'un écran (0.3.2, PR 4) */
export const stepProps = (step?: ScreenAction | null) => ({ primaryShort: step?.short, primaryIcon: step ? STEP_ICON[step.key] : undefined })

/** `step` : l'étape principale du plan de l'écran, d'où le verbe court et l'icône du téléphone */
export function ScreenActions({ step, ...props }: Parameters<typeof PageActions>[0] & { step?: ScreenAction | null }) {
  const mobile = useMobile()
  const slot = useContext(MobileBarSlot)
  if (!props.primary && !props.secondary?.length) return null
  const actions = <PageActions primaryShort={step?.short} primaryIcon={step ? STEP_ICON[step.key] : undefined} {...props} />
  return mobile && slot ? createPortal(actions, slot) : actions
}
