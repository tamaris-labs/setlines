import { IconArrowDown, IconArrowUp, IconGripVertical } from '@tabler/icons-react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'

import { api, type DashboardLayoutOut } from '../../api'
import { useMobile } from '../../lib/breakpoint'
import { cn } from '../../lib/cn'
import { arrange, CARD_LABELS, isDefault, move, moveTo, toggle, toLayout, type ArrangedCard, type CardKey } from '../../lib/dashboardLayout'
import { Button } from '../../components/ui/Button'
import { FormShell } from '../../components/ui/FormShell'
import { toast } from '../../components/ui/toast'
import { tr } from '../../lib/i18n'

export const layoutQueryKey = ['me', 'dashboard-layout'] as const

/**
 * Personnaliser le tableau de bord (lot EI) : masquer, réafficher, ranger les cartes que la
 * personne peut déjà voir. Chaque geste s'enregistre aussitôt, sur le serveur, pour elle seule.
 * Ordinateur : panneau à droite, cases et flèches, glisser possible ; téléphone : feuille du
 * bas, gros boutons.
 */
export function DashboardCustomize({
  open,
  onClose,
  eligible,
  layout,
}: {
  open: boolean
  onClose: () => void
  eligible: CardKey[]
  layout: DashboardLayoutOut | undefined
}) {
  const mobile = useMobile()
  const qc = useQueryClient()
  const stored = layout?.custom ? layout : null
  const cards = arrange(eligible, stored)
  const save = useMutation({
    mutationFn: (next: ArrangedCard[]) => api.dashboardLayout.save(toLayout(next, stored)),
    onMutate: (next) => {
      const previous = qc.getQueryData<DashboardLayoutOut>(layoutQueryKey)
      qc.setQueryData<DashboardLayoutOut>(layoutQueryKey, { ...toLayout(next, stored), custom: true })
      return { previous }
    },
    onSuccess: (out) => qc.setQueryData(layoutQueryKey, out),
    onError: (e: Error, _next, context) => {
      if (context?.previous) qc.setQueryData(layoutQueryKey, context.previous)
      toast.error(e.message)
    },
  })
  const reset = useMutation({
    mutationFn: api.dashboardLayout.reset,
    onSuccess: (out) => {
      qc.setQueryData(layoutQueryKey, out)
      toast.success(tr('Disposition par défaut rétablie'))
    },
    onError: (e: Error) => toast.error(e.message),
  })
  const change = (next: ArrangedCard[]) => save.mutate(next)
  const [dragged, setDragged] = useState<CardKey | null>(null)

  const list = (
    <ul className="m-0 flex list-none flex-col p-0" aria-label={tr('Cartes du tableau de bord')}>
      {cards.map((c, i) => {
        const label = CARD_LABELS[c.key]
        return (
          <li
            key={c.key}
            draggable={!mobile}
            onDragStart={() => setDragged(c.key)}
            onDragEnd={() => setDragged(null)}
            onDragOver={(e) => dragged && dragged !== c.key && e.preventDefault()}
            onDrop={(e) => {
              e.preventDefault()
              if (dragged && dragged !== c.key) change(moveTo(cards, dragged, c.key))
              setDragged(null)
            }}
            className={cn('flex items-center gap-2 border-b border-line py-1.5 last:border-0', 'px-1', dragged === c.key && 'opacity-50')}
          >
            {!mobile && <IconGripVertical size={16} aria-hidden="true" className="shrink-0 cursor-grab text-muted" />}
            <label className="flex min-h-[var(--sl-target-min)] min-w-0 flex-1 cursor-pointer items-center gap-3">
              <input type="checkbox" className="size-5 shrink-0" checked={c.visible} onChange={() => change(toggle(cards, c.key))} />
              <span className="flex min-w-0 flex-col">
                <span className={cn('font-semibold', !c.visible && 'text-muted')}>{label.title}</span>
                <span className="truncate text-[length:var(--sl-text-min)] text-muted" title={label.hint}>{label.hint}</span>
              </span>
            </label>
            <Button size="icon" variant="ghost" aria-label={tr('Monter : {title}', { title: label.title })} disabled={i === 0} onClick={() => change(move(cards, c.key, -1))}>
              <IconArrowUp size={18} aria-hidden="true" />
            </Button>
            <Button size="icon" variant="ghost" aria-label={tr('Descendre : {title}', { title: label.title })} disabled={i === cards.length - 1} onClick={() => change(move(cards, c.key, 1))}>
              <IconArrowDown size={18} aria-hidden="true" />
            </Button>
          </li>
        )
      })}
    </ul>
  )
  const note = tr('Seules les cartes que vous pouvez voir sont proposées. Une carte sans contenu reste absente.')
  // Chaque geste s'enregistre tout de suite : une fiche sans bouton plein, « Fermer » seulement
  return (
    <FormShell
      variant="side"
      open={open}
      onClose={onClose}
      title={tr('Personnaliser le tableau de bord')}
      description={mobile ? note : tr('Cochez les cartes à afficher et rangez-les. {note}', { note })}
      dirty={false}
      extra={
        <Button variant="secondary" disabled={!layout?.custom || reset.isPending} onClick={() => reset.mutate()}>
          {tr('Revenir à la disposition par défaut')}
        </Button>
      }
    >
      {list}
      <p className="m-0 text-[length:var(--sl-text-min)] text-muted">{layout?.custom && !isDefault(cards) ? tr('Disposition personnalisée') : tr('Disposition de votre profil')}</p>
    </FormShell>
  )
}
