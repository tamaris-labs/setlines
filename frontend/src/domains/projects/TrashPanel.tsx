import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useRef } from 'react'

import { api } from '../../api'
import { Button } from '../../components/ui/Button'
import { Card } from '../../components/ui/Card'
import { toast } from '../../components/ui/toast'
import { dateTime } from '../../lib/format'
import { hashParam } from '../../lib/router'
import { restoreDeleted } from '../../lib/restore'
import { tr } from '../../lib/i18n'
import { scrollBehavior } from '../../lib/motion'
import { CodeMark } from '../../components/ui/CodeMark'

/** Corbeille du projet (lot CA) : ce qui a été supprimé ces 30 derniers jours, restaurable. */
export function TrashPanel({ projectId }: { projectId: string }) {
  const qc = useQueryClient()
  const q = useQuery({ queryKey: ['trash', projectId], queryFn: () => api.trash.list(projectId) })
  const items = q.data ?? []
  // Arrivée par « Corbeille » (synthèse, palette de commandes) : la carte est montrée (lot DD)
  const ref = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (!q.isSuccess) return
    const show = () => hashParam('section') === 'corbeille' && ref.current?.scrollIntoView({ behavior: scrollBehavior(), block: 'start' })
    show()
    // Déjà sous Gouvernance : la palette ne change que l'adresse
    window.addEventListener('hashchange', show)
    return () => window.removeEventListener('hashchange', show)
  }, [q.isSuccess])
  return (
    <div ref={ref} id="corbeille" className="scroll-mt-4">
    <Card className="flex flex-col">
      <div className="flex items-baseline justify-between gap-3 border-b border-line px-5 py-3">
        <h2 className="m-0 text-[length:var(--sl-panel-title)] font-display-style">{tr('Corbeille')}</h2>
        <span className="text-[length:var(--sl-text-small)] text-muted">{tr('30 jours')}</span>
      </div>
      {!items.length && <p className="m-0 px-5 py-3 text-muted">{tr('Rien de supprimé récemment.')}</p>}
      {items.map((t) => (
        <div key={t.id} className="flex flex-wrap items-center gap-x-3 gap-y-1 border-t border-line px-5 py-2 first:border-t-0">
          <span className="min-w-0 flex-1">
            <span className="font-medium"><CodeMark code={t.code} />{t.label}</span>
            <span className="block text-[length:var(--sl-text-small)] text-muted">
              {t.kind}
              {t.count > 1 ? tr(' et {v} élément{v2} liés', { v: t.count - 1, v2: t.count > 2 ? 's' : '' }) : ''} · {t.deleted_by}, {dateTime(t.created_at)}
            </span>
          </span>
          <Button
            size="sm"
            variant="secondary"
            onClick={async () => {
              try {
                await restoreDeleted(qc, t.id)
                toast.success(tr('Restauré : {label}', { label: t.label }))
              } catch (e) {
                toast.error((e as Error).message)
              }
            }}
          >{tr('Restaurer')}</Button>
        </div>
      ))}
    </Card>
    </div>
  )
}
