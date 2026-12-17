import { useQuery } from '@tanstack/react-query'
import { useState, type CSSProperties, type ReactNode } from 'react'

import { api, type ArbitrationItem, type Dashboard, type MapProject, type Weather, type WorkItem } from '../../api'
import { cn } from '../../lib/cn'
import { coded } from '../../lib/codes'
import { ErrorNotice } from '../../components/ui/ErrorNotice'
import { ToggleButton } from '../../components/ui/ToggleButton'
import { feedCounts, sixWeeks, type FeedItem, type FeedKind, type SixWeeks } from '../../lib/dayFeed'
import { day, daysBetween } from '../../lib/format'
import { useScrollFade } from '../../lib/scrollFade'
import { tr } from '../../lib/i18n'
import { firstArrival } from '../../lib/motion'
import { inProgress } from '../../lib/portfolioCount'
import { projectPath } from '../../lib/router'
import { linkButton, Button } from '../../components/ui/Button'
import { CodeMark } from '../../components/ui/CodeMark'
import { WeatherIcon, weatherLabel } from '../../components/WeatherIcon'

/** Section d'un bloc du tableau de bord : un titre, son nombre, un filet fin. */
export function BoardSection({ title, count, aside, children, className }: { title: string; count?: number | string; aside?: ReactNode; children: ReactNode; className?: string }) {
  return (
    <section aria-label={title} className={cn('sl-block flex min-w-0 flex-col', className)}>
      <div className="flex flex-wrap items-baseline justify-between gap-x-3 border-b border-line pb-2">
        <h2 className="m-0 flex items-baseline gap-2 text-[length:var(--sl-card-title)] font-display-style">
          {title}
          {count !== undefined && <span className="font-data text-[length:var(--sl-text-min)] font-normal text-muted">{count}</span>}
        </h2>
        {aside}
      </div>
      {children}
    </section>
  )
}

const KIND: Record<FeedKind, () => string> = {
  arbitration: () => tr('Arbitrage'),
  alert: () => tr('Alerte'),
  task: () => tr('Tâche'),
  meeting: () => tr('Séance'),
  milestone: () => tr('Jalon'),
}
const KINDS: Record<FeedKind, () => string> = {
  arbitration: () => tr('Arbitrages'),
  alert: () => tr('Alertes'),
  task: () => tr('Tâches'),
  meeting: () => tr('Séances'),
  milestone: () => tr('Jalons'),
}
const WORK_KIND: Record<WorkItem['kind'], () => string> = { task: () => tr('Tâche'), story: () => tr('Story'), subtask: () => tr('Sous-tâche'), action: () => tr('Action'), risk: () => tr('Action de risque') }

const FEED_LIMIT = 8

/**
 * La file du jour (revue du design, 0.1.18, tableau de bord C) : une ligne par élément, le retard
 * en tête, et l'action sur place. « Décider » ouvre la réponse à l'arbitrage, « Préparer » la
 * séance, « Ouvrir » la tâche, le jalon ou le projet.
 */
export function DayFeed({
  items,
  today,
  onDecide,
  onOpenWork,
  onPortfolio,
  onNews,
}: {
  items: FeedItem[]
  today: string
  onDecide: (r: ArbitrationItem) => void
  onOpenWork: (w: WorkItem) => void
  /** Les alertes regroupées mènent à la vue du portefeuille */
  onPortfolio: () => void
  /** « Rien à signaler » : redonne la même météo, datée du jour */
  onNews?: (project: { id: string; weather: Weather }) => void
}) {
  const [filter, setFilter] = useState<FeedKind | null>(null)
  const [all, setAll] = useState(false)
  const fade = useScrollFade<HTMLDivElement>()
  const counts = feedCounts(items)
  const active = filter && counts.some((c) => c.kind === filter) ? filter : null
  const shown = active ? items.filter((i) => i.kind === active) : items
  const rows = all ? shown : shown.slice(0, FEED_LIMIT)

  if (!items.length) return <p className="m-0 py-3 text-muted">{tr('Rien n’attend de réponse dans les quinze jours.')}</p>
  return (
    <div className="flex flex-col gap-2">
      {counts.length > 1 && (
        <div ref={fade} role="group" aria-label={tr('Filtrer la file')} className="flex flex-wrap gap-1.5 max-lg:flex-nowrap max-lg:overflow-x-auto">
          <ToggleButton pressed={!active} onPressedChange={() => setFilter(null)} className="text-[length:var(--sl-text-small)]">
            {tr('Tout')} · {items.length}
          </ToggleButton>
          {counts.map((c) => (
            <ToggleButton key={c.kind} pressed={active === c.kind} onPressedChange={() => setFilter(active === c.kind ? null : c.kind)} className="text-[length:var(--sl-text-small)]">
              {KINDS[c.kind]()} · {c.count}
            </ToggleButton>
          ))}
        </div>
      )}
      <ul className="m-0 flex list-none flex-col p-0">
        {rows.map((i) => {
          const days = i.when ? daysBetween(today, i.when) : null
          const when =
            i.late && days !== null
              ? days < 0
                ? tr('en retard de {n} j', { n: -days })
                : tr('en retard')
              : days === null
                ? ''
                : days === 0
                  ? tr('aujourd’hui')
                  : `${day(i.when as string, false)}${i.time ? ` · ${i.time}` : ''}`
          const label = i.kind === 'task' && i.work ? WORK_KIND[i.work.kind]() : KIND[i.kind]()
          const tone = i.late || i.kind === 'alert' ? 'text-rough' : i.kind === 'arbitration' ? 'text-swell' : 'text-muted'
          const go =
            i.action === 'decide' && i.arbitration
              ? () => onDecide(i.arbitration as ArbitrationItem)
              : i.action === 'portfolio'
                ? onPortfolio
                : i.work && i.work.kind === 'task'
                  ? () => onOpenWork(i.work as WorkItem)
                  : undefined
          const act =
            i.action === 'decide' && i.arbitration ? (
              <Button size="sm" variant="secondary" className="justify-center" onClick={() => onDecide(i.arbitration as ArbitrationItem)}>
                {tr('Décider de l’arbitrage')}
              </Button>
            ) : i.action === 'news' && i.project && onNews ? (
              <Button size="sm" variant="secondary" className="justify-center whitespace-nowrap" onClick={() => onNews(i.project as { id: string; weather: Weather })}>
                {tr('Rien à signaler')}
              </Button>
            ) : i.action === 'portfolio' ? (
              <Button size="sm" variant="secondary" className="w-24 justify-center" onClick={onPortfolio}>
                {tr('Voir')}
              </Button>
            ) : i.work && i.work.kind === 'task' ? (
              <Button size="sm" variant="secondary" className="w-24 justify-center" onClick={() => onOpenWork(i.work as WorkItem)}>
                {tr('Ouvrir')}
              </Button>
            ) : (
              <a href={i.href} className={cn(linkButton('secondary', 'sm'), 'w-24 justify-center')}>
                {i.action === 'prepare' ? tr('Préparer') : tr('Ouvrir')}
              </a>
            )
          return (
            <li key={i.key} className="sl-row sl-row-mid max-lg:flex-wrap">
              <span className={cn('w-20 shrink-0 text-[length:var(--sl-text-small)] font-semibold max-lg:w-auto', tone)}>{label}</span>
              <span className={cn('hidden shrink-0 whitespace-nowrap font-data text-[length:var(--sl-text-small)] max-lg:ml-auto max-lg:inline', i.late ? 'font-semibold text-rough' : 'text-muted')}>{when}</span>
              <span className="flex min-w-0 flex-1 flex-col max-lg:basis-full">
                {/* Le titre ouvre l'élément : au téléphone, il remplace les boutons « Ouvrir » */}
                {go ? (
                  <button type="button" onClick={go} className="sl-row-title bg-transparent p-0 text-left text-ink hover:underline">
                    <CodeMark code={i.code} />{i.title}
                  </button>
                ) : (
                  <a href={i.href} className="sl-row-title text-ink no-underline hover:underline">
                    <CodeMark code={i.code} />{i.title}
                  </a>
                )}
                {i.sub && <span className="sl-row-sub">{i.sub}</span>}
              </span>
              <span className={cn('w-28 shrink-0 text-right font-data text-[length:var(--sl-text-small)] whitespace-nowrap max-lg:hidden', i.late ? 'font-semibold text-rough' : 'text-muted')}>{when}</span>
              <span className={cn('shrink-0 max-lg:ml-auto', i.action !== 'decide' && i.action !== 'news' && 'max-lg:hidden')}>{act}</span>
            </li>
          )
        })}
      </ul>
      {shown.length > FEED_LIMIT && (
        <button type="button" className="min-h-[var(--sl-target-min)] self-start bg-transparent p-0 text-accent hover:underline" onClick={() => setAll((v) => !v)}>
          {all ? tr('Réduire la file') : shown.length - FEED_LIMIT > 1 ? tr('Voir la suite : {n} autres', { n: shown.length - FEED_LIMIT }) : tr('Voir la suite : 1 autre')}
        </button>
      )}
    </div>
  )
}

const SEA_ORDER: Record<string, number> = { rough: 0, swell: 1, calm: 2 }

/** Projets en cours, hors programmes : la règle de comptage du portefeuille (D-22). */
function seaLeaves(projects: MapProject[]): MapProject[] {
  const parents = new Set(projects.map((p) => p.parent_id).filter(Boolean))
  return projects
    .filter((p) => !parents.has(p.id) && inProgress(p))
    .sort((a, b) => Number(a.masked) - Number(b.masked) || (SEA_ORDER[a.weather ?? 'calm'] ?? 2) - (SEA_ORDER[b.weather ?? 'calm'] ?? 2) || (a.rank ?? 1e6) - (b.rank ?? 1e6) || a.name.localeCompare(b.name))
}

/**
 * « L'état de la mer » : un carré par projet en cours, coloré selon sa météo, la grosse mer
 * d'abord. Mêmes projets que la Vue d'ensemble (ce que la personne peut voir) ; un projet
 * confidentiel reste un carré sans nom.
 */
export function SeaGrid({ mine }: { /** Qui ne pilote pas le portefeuille : ses projets seulement, comme le compte de la phrase d'état */ mine?: Dashboard['my_projects'] }) {
  const q = useQuery({ queryKey: ['map', null], queryFn: () => api.map(), enabled: !mine })
  const leaves: Pick<MapProject, 'id' | 'name' | 'masked' | 'weather'>[] = mine
    ? [...mine].sort((a, b) => (SEA_ORDER[a.weather] ?? 2) - (SEA_ORDER[b.weather] ?? 2) || a.name.localeCompare(b.name)).map((p) => ({ id: p.id, name: p.name, masked: false, weather: p.weather }))
    : seaLeaves(q.data?.projects ?? [])
  // Les carrés s'allument à la première arrivée de la session seulement (0.3.1, lot 4)
  const [arrive] = useState(() => firstArrival('sea'))
  if (!mine && q.isError)
    return (
      <BoardSection title={tr('L’état de la mer')}>
        <ErrorNotice error={new Error(tr('L’état de la mer ne s’est pas chargé.'))} onRetry={() => void q.refetch()} />
      </BoardSection>
    )
  if (!leaves.length) return null
  const count = (w: Weather) => leaves.filter((p) => !p.masked && p.weather === w).length
  const masked = leaves.filter((p) => p.masked).length
  return (
    <BoardSection title={tr('L’état de la mer')} count={tr('{n} projets, un carré par projet', { n: leaves.length })}>
      <p className="m-0 flex flex-wrap gap-x-5 gap-y-1 py-2 text-[length:var(--sl-text-small)]">
        {(['calm', 'swell', 'rough'] as const).map((w) => (
          <span key={w} className="inline-flex items-center gap-1.5">
            <span className="sl-sea-sign" data-weather={w} aria-hidden="true" />
            <WeatherIcon weather={w} size={16} />
            <strong className="font-semibold">{count(w)}</strong> {weatherLabel[w].toLowerCase()}
          </span>
        ))}
        {masked > 0 && <span className="text-muted">{masked > 1 ? tr('{n} confidentiels', { n: masked }) : tr('1 confidentiel')}</span>}
      </p>
      <ul className="sl-sea" data-arrive={arrive ? '' : undefined}>
        {leaves.map((p, i) => (
          <li key={p.id} style={{ '--i': i } as CSSProperties}>
            {p.masked ? (
              <span role="img" className="sl-sea-cell" data-weather="masked" title={tr('Projet confidentiel, réservé à son équipe')} aria-label={tr('Projet confidentiel, réservé à son équipe')} />
            ) : (
              <a href={projectPath(p.id)} className="sl-sea-cell" data-weather={p.weather ?? 'calm'} title={`${p.name} · ${weatherLabel[p.weather ?? 'calm']}`} aria-label={`${p.name}, ${weatherLabel[p.weather ?? 'calm']}`} />
            )}
          </li>
        ))}
      </ul>
    </BoardSection>
  )
}

const LANE: Record<SixWeeks['marks'][number]['kind'], number> = { arbitration: 0, meeting: 1, milestone: 2 }

/** Les six prochaines semaines : arbitrages, séances et jalons posés sur leur jour. */
export function SixWeeksRibbon({ data }: { data: SixWeeks }) {
  if (!data.marks.length) return null
  // Plusieurs repères le même jour, dans la même voie : ils se décalent au lieu de se recouvrir
  const seen = new Map<string, number>()
  return (
    <BoardSection title={tr('Les six prochaines semaines')}>
      <div className="sl-weeks mt-3" role="img" aria-label={data.marks.map((m) => `${day(m.date, false)} : ${coded({ code: m.code, name: m.title })}`).join(' ; ')}>
        {data.weeks.map((w) => (
          <span key={w} className="sl-weeks-col">
            {day(w, false)}
          </span>
        ))}
        {data.marks.map((m) => {
          const slot = `${m.kind}${Math.round(m.at * 60)}`
          const n = seen.get(slot) ?? 0
          seen.set(slot, n + 1)
          return <span key={m.key} className="sl-weeks-mark" data-kind={m.kind} data-tone={m.tone} title={`${day(m.date, false)} · ${coded({ code: m.code, name: m.title })}`} style={{ left: `calc(${m.at * 100}% + ${n * 13}px)`, top: `${30 + LANE[m.kind] * 22}px` }} />
        })}
      </div>
      <p className="m-0 mt-1.5 flex flex-wrap gap-x-4 gap-y-1 text-[length:var(--sl-text-min)] text-muted">
        {data.marks.some((m) => m.kind === 'arbitration') && <span>{tr('● arbitrage')}</span>}
        {data.marks.some((m) => m.kind === 'meeting') && <span>{tr('■ séance')}</span>}
        <span>{tr('◆ jalon')}</span>
        <span className="text-rough">{tr('rouge : en retard')}</span>
      </p>
    </BoardSection>
  )
}

/** Mois où la charge demandée dépasse la capacité, équipe par équipe. */
function overloads(teams: NonNullable<Dashboard['teams']>): { id: string; name: string; months: { month: string; ratio: number }[]; all: boolean }[] {
  return teams
    .map((t) => {
      const ratios = t.months.map((m) => ({ month: m.month, ratio: m.capacity ? Math.round((m.load / m.capacity) * 100) : 0 }))
      const over = ratios.filter((r) => r.ratio > 100)
      return { id: t.id, name: t.name, months: over.sort((a, b) => b.ratio - a.ratio), all: over.length === ratios.length && ratios.length > 0 }
    })
    .filter((t) => t.months.length > 0)
    .sort((a, b) => b.months[0].ratio - a.months[0].ratio)
}

/** « Équipes en surcharge » : la charge demandée aux dates prévues, là où elle dépasse la capacité. */
export function TeamOverload({ teams, monthLabel, arbitrate = true }: { teams: NonNullable<Dashboard['teams']>; monthLabel: (iso: string) => string; arbitrate?: boolean }) {
  const over = overloads(teams)
  if (!over.length) return null
  return (
    <BoardSection title={tr('Équipes en surcharge')} count={over.length} aside={<span className="text-[length:var(--sl-text-min)] text-muted">{tr('charge demandée, six mois')}</span>}>
      {over.map((t) => (
        <div key={t.id} className="sl-row sl-row-mid">
          <span className="flex min-w-0 flex-col">
            <span className="sl-row-title">{t.name}</span>
            <span className="sl-row-sub">
              {t.all
                ? tr('au-dessus de 100 % les six mois, pic à {ratio} % en {month}', { ratio: t.months[0].ratio, month: monthLabel(t.months[0].month) })
                : t.months
                    .slice(0, 2)
                    .map((m) => tr('{ratio} % en {month}', { ratio: m.ratio, month: monthLabel(m.month) }))
                    .join(', ')}
            </span>
          </span>
          {arbitrate && (
            <a href="#/peak" className={linkButton('secondary', 'sm')}>
              {tr('Arbitrer')}
            </a>
          )}
        </div>
      ))}
    </BoardSection>
  )
}

export { sixWeeks }
