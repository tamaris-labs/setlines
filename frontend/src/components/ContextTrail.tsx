import { useQuery } from '@tanstack/react-query'

import { api, type ContextStep } from '../api'
import { cn } from '../lib/cn'
import { day } from '../lib/format'
import { WeatherIcon } from './WeatherIcon'
import { tr } from '../lib/i18n'
import { shownLink, useHidden } from '../lib/modules'
import { useMe } from '../lib/session'
import { cardBox } from './ui/Card'
import { CodeMark } from './ui/CodeMark'

const KIND: Record<ContextStep['kind'], string> = {
  request: tr('Demande'),
  program: tr('Programme'),
  project: tr('Projet'),
  lot: tr('Lot'),
  task: tr('Tâche'),
  milestone: tr('Jalon suivant'),
}

const ARBITRATION: Record<string, string> = { pending: tr('en attente'), deferred: tr('renvoyé en instance'), decided: tr('tranché'), withdrawn: tr('retiré') }

/**
 * Fil du travail d'un projet ou d'une demande (lot CS, espace continu, étape 2) : d'où vient
 * l'objet, ce qui le porte, où il va et ce qui l'a décidé, sans quitter l'écran. La fiche de
 * tâche a le sien depuis l'étape 1 (WorkThread, lot L-T). Un maillon illisible n'apparaît pas.
 */
export function ContextTrail({
  kind,
  id,
  className,
  decided,
}: {
  kind: 'project' | 'task' | 'request'
  id: string
  className?: string
  /** Dans la fiche d'un projet (0.1.18) : les décisions seules, sans cadre ; les arbitrages en attente sont dans « Ce qui coince » */
  decided?: boolean
}) {
  const q = useQuery({ queryKey: ['context', kind, id], queryFn: () => api.context(kind, id), staleTime: 30_000 })
  // Un maillon vers un écran masqué (#327) : la fiche du projet, ou le texte seul
  const hidden = useHidden(useMe().data)
  const to = (link: string | null | undefined) => (link ? shownLink(link, hidden) : null)
  const c = q.data
  const marks = (c?.marks ?? []).filter((m) => !decided || m.kind === 'decision')
  if (!c || (c.trail.length <= 1 && !marks.length && !c.next_milestone)) return null
  const steps = (c.next_milestone ? [...c.trail, c.next_milestone] : c.trail).map((s) => ({ ...s, link: to(s.link) }))
  return (
    <section aria-label={tr('Fil du travail')} className={cn('flex flex-col gap-2', decided ? 'border-b border-line pb-3' : `${cardBox} px-4 py-3`, className)}>
      <ol className="m-0 flex list-none flex-wrap items-center gap-x-1.5 gap-y-1 p-0 text-[length:var(--sl-text-small)]">
        {steps.map((s, i) => (
          <li key={`${s.kind}-${i}`} className="flex min-w-0 items-center gap-1.5">
            {i > 0 && (
              <span aria-hidden="true" className={cn('text-muted', s.kind === 'milestone' && 'pl-1')}>
                {s.kind === 'milestone' ? '→' : '›'}
              </span>
            )}
            <span className="text-[length:var(--sl-text-min)] tracking-wide text-muted uppercase">{KIND[s.kind]}</span>
            {s.weather && <WeatherIcon weather={s.weather} size={16} />}
            {s.link ? (
              <a href={s.link} className="inline-block max-w-[18rem] truncate py-0.5 text-ink no-underline hover:text-accent hover:underline" title={s.detail ?? undefined}>
                <CodeMark code={s.code} />
                {s.label}
              </a>
            ) : (
              <span className="max-w-[18rem] truncate font-semibold" title={s.detail ?? undefined}>
                <CodeMark code={s.code} />
                {s.label}
              </span>
            )}
          </li>
        ))}
      </ol>
      {marks.length > 0 && (
        <ul className="m-0 flex list-none flex-col gap-1 border-t border-line p-0 pt-2 text-[length:var(--sl-text-small)]">
          {marks.map((m, i) => (
            <li key={i} className="flex min-w-0 items-baseline gap-2">
              {/* Revue du design (0.1.18) : le mot, sans pastille ; le vert reste à la mer calme */}
              <span className={cn('w-36 shrink-0 text-[length:var(--sl-text-min)] font-medium', m.kind !== 'decision' && m.status === 'pending' ? 'text-swell' : 'text-muted')}>
                {m.kind === 'decision' ? tr('Décision') : tr('Arbitrage {v}', { v: ARBITRATION[m.status ?? ''] ?? '' })}
              </span>
              <a href={to(m.link) ?? undefined} className="min-w-0 flex-1 truncate py-1 text-ink no-underline hover:text-accent" title={m.text}>
                <CodeMark code={m.code} />
                {m.text}
              </a>
              {m.on && <span className="shrink-0 text-muted">{day(m.on, false)}</span>}
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}
