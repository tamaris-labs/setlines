import { useQuery } from '@tanstack/react-query'

import { api } from '../api'
import { tr, locale } from '../lib/i18n'

/** Date d'une maintenance, partagée avec la console (`domains/platform/ConsoleMaintenance`) */
export const when = (iso: string) => new Date(iso).toLocaleString(locale(), { weekday: 'short', day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })

/**
 * Bandeau de maintenance (rc.21.1, lot SF) : le message daté créé depuis la console de la
 * plateforme, en haut de l'application et de l'écran de connexion, jusqu'à la fin annoncée.
 */
export function MaintenanceBanner() {
  const q = useQuery({ queryKey: ['maintenance'], queryFn: api.maintenance, refetchInterval: 5 * 60_000, retry: false })
  const rows = q.data ?? []
  if (!rows.length) return null
  return (
    <div role="status" className="flex flex-col gap-0.5 border-b border-swell/40 bg-swell/10 px-gutter py-2 text-ink">
      {rows.map((n, i) => (
        <p key={i} className="m-0">
          <span className="font-semibold">{n.ongoing ? tr('Maintenance en cours') : tr('Maintenance prévue')}</span>
          {' · '}
          {tr('du {start} au {end}', { start: when(n.starts_at), end: when(n.ends_at) })}
          {' · '}
          {n.message}
        </p>
      ))}
    </div>
  )
}
