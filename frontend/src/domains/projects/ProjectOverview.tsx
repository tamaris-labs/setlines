import { useQuery } from '@tanstack/react-query'
import type { ReactNode } from 'react'

import { api, type Projection, type ProjectDetail, type Weather } from '../../api'
import { quietSentence, toHandle, type HandleItem } from '../../lib/attention'
import { cn } from '../../lib/cn'
import { day, daysBetween, euros, localToday, pct } from '../../lib/format'
import { tr } from '../../lib/i18n'
import type { LifeEvent } from '../../lib/lifeline'
import { leadText, projectLead } from '../../lib/projectLead'
import { plainText } from '../../lib/richText'
import { meetingPath, projectPath } from '../../lib/router'
import { useMe } from '../../lib/session'
import { HandleSub } from '../../components/HandleSub'
import { ProjectLifeline, LifelineSteps } from '../../components/ProjectLifeline'
import { linkButton } from '../../components/ui/Button'
import { CodedName } from '../../components/ui/CodeMark'
import { ErrorNotice } from '../../components/ui/ErrorNotice'
import { WeatherIcon } from '../../components/WeatherIcon'

import { ProjectScoring } from './ProjectScoring'

const toneText = { calm: 'text-calm', swell: 'text-swell', rough: 'text-rough' } as const

/** Section du haut de la synthèse : un titre, un filet fin, des lignes. */
function Section({ title, count, children }: { title: string; count?: number; children: ReactNode }) {
  return (
    <section aria-label={title} className="sl-block flex min-w-0 flex-col">
      <h2 className="m-0 flex items-baseline gap-2 border-b border-line pb-2 text-[length:var(--sl-card-title)] font-display-style">
        {title}
        {count !== undefined && <span className="font-data text-[length:var(--sl-text-min)] font-normal text-muted">{count}</span>}
      </h2>
      {children}
    </section>
  )
}

/** Repères de la frise : jalons, arbitrages en attente, dernières décisions. Rien que la fiche ne dise déjà. */
function lifeEvents(p: ProjectDetail, decisions: { text: string; on: string | null; link: string | null }[]): LifeEvent[] {
  const base = projectPath(p.id)
  const events: LifeEvent[] = p.milestones.map((m) => ({
    key: `m${m.id}`,
    kind: 'milestone',
    code: m.code, label: m.name,
    date: m.due_date,
    tone: m.done ? 'done' : m.overdue || m.late ? 'rough' : 'ink',
  }))
  for (const r of p.attention?.pending_arbitrations ?? [])
    events.push({
      key: `q${r.id}`,
      kind: 'decision',
      label: r.late ? tr('Arbitrage en retard') : tr('Arbitrage'),
      date: r.due_date,
      tone: r.late ? 'rough' : 'swell',
      href: `${base}?onglet=arbitrages&arbitrage=${r.id}`,
      title: plainText(r.question),
    })
  // Décisions datées, une marque par jour (les trois derniers jours : au-delà, la frise ne se lit plus)
  const byDay = new Map<string, typeof decisions>()
  for (const d of decisions) if (d.on) byDay.set(d.on.slice(0, 10), [...(byDay.get(d.on.slice(0, 10)) ?? []), d])
  for (const [on, list] of [...byDay.entries()].sort((a, b) => b[0].localeCompare(a[0])).slice(0, 3))
    events.push({
      key: `d${on}`,
      kind: 'decision',
      label: list.length > 1 ? tr('{n} décisions', { n: list.length }) : tr('Décision'),
      date: on,
      tone: 'done',
      href: list[0].link ?? undefined,
      title: list.map((d) => plainText(d.text)).join(' · '),
    })
  return events
}

// Bouton secondaire (0.8.3) : « Décider · n », en tête de la fiche, est l'action pleine
function HandleRow({ item, mine }: { item: HandleItem; mine: boolean }) {
  return (
    <div className="sl-row sl-row-mid">
      <div className="flex min-w-0 flex-col">
        <span className={cn('text-[length:var(--sl-text-small)] font-semibold', item.tone === 'rough' ? 'text-rough' : 'text-swell')}>{item.what}</span>
        <CodedName code={item.code} name={item.title} fixed lines={2} className="sl-row-title" />
        <HandleSub item={item} />
      </div>
      <a href={item.href} title={item.link} className={linkButton('secondary', 'sm')}>
        {mine ? tr('Décider') : tr('Ouvrir')}
      </a>
    </div>
  )
}

/**
 * Haut de la synthèse d'un projet (revue du design, 0.1.18, variante C « Le projet sur une ligne ») :
 * la phrase d'état, la frise de vie, puis trois réponses (ce qui coince, la suite, ce que ça coûte
 * et rapporte). Lecture seule : toute la saisie reste dans « Fiche complète », dessous. Chaque
 * bloc ne montre que ce que la fiche a déjà donné à la personne ; un bloc sans matière n'apparaît pas.
 */
export function ProjectOverview({
  project: p,
  progress,
  weather,
  expected,
  planned,
  committed,
  projection,
  showMeetings,
  showBenefits,
  vertical,
}: {
  project: ProjectDetail
  progress: number
  /** Absente pour un projet en préparation */
  weather: Weather | null
  expected: number | null
  planned: number | null
  committed: number | null
  projection: Projection | null | undefined
  showMeetings: boolean
  showBenefits: boolean
  /** Au téléphone : la frise en liste, sans les trois colonnes (les blocs du téléphone les portent) */
  vertical?: boolean
}) {
  const a = p.access
  // « Décider » seulement pour la personne à qui l'arbitrage est demandé ; « Ouvrir » pour les autres
  const myName = useMe().data?.user.name
  const today = p.attention?.today ?? localToday()
  const context = useQuery({ queryKey: ['context', 'project', p.id], queryFn: () => api.context('project', p.id), staleTime: 30_000 })
  const meetings = useQuery({ queryKey: ['meetings', p.id], queryFn: () => api.meetings.list(p.id), enabled: showMeetings && !vertical })
  const benefits = useQuery({ queryKey: ['benefits', 'project', p.id, p.status], queryFn: () => api.benefits.ofProject(p.id), retry: false, enabled: showBenefits && !vertical })

  const items = a.vendor_view ? [] : toHandle(p, today)
  const whole = projection && projection.scope !== 'visible' ? projection : null
  const slip = whole?.slip_days ?? 0
  const life = {
    start: p.start_date,
    end: p.end_date,
    today,
    progress,
    forecastEnd: slip > 0 ? whole?.forecast_end : null,
    slipDays: slip,
    events: lifeEvents(p, (context.data?.marks ?? []).filter((m) => m.kind === 'decision')),
  }
  if (vertical)
    return life.events.length && p.start_date && p.end_date ? (
      <section aria-label={tr('Le projet dans le temps')} className="flex flex-col gap-2">
        <h2 className="m-0 text-[length:var(--sl-card-title)] font-display-style">{tr('Le projet dans le temps')}</h2>
        <LifelineSteps {...life} />
      </section>
    ) : null

  // Un prestataire ne voit que ses tâches : le « prévu » et la fin tirés de cette part ne
  // diraient pas la même chose qu'aux autres (R5, 0.2.1). Il lit l'avancement seul.
  const lead = projectLead({
    weather,
    progress,
    expected: a.vendor_view ? null : expected,
    end: a.vendor_view ? null : p.end_date,
    forecastEnd: whole?.forecast_end,
    slipDays: slip,
    toHandle: items.length,
    late: items.filter((i) => i.late).length,
  })
  const next = p.milestones.filter((m) => !m.done).sort((x, y) => x.due_date.localeCompare(y.due_date)).slice(0, 3)
  const coming = (meetings.data ?? []).filter((m) => m.status === 'planned' && m.scheduled_at.slice(0, 10) >= today).sort((x, y) => x.scheduled_at.localeCompare(y.scheduled_at)).slice(0, 1)
  const shownBenefits = (benefits.data?.benefits ?? []).slice(0, 3)
  const money = a.can_see_amounts && Boolean(planned)
  const hasNext = next.length > 0 || coming.length > 0
  const hasValue = money || shownBenefits.length > 0
  const columns = [!a.vendor_view, hasNext, hasValue].filter(Boolean).length

  return (
    <div className="flex flex-col gap-6" data-project-overview>
      <p className="sl-lead">
        {/* Le libellé n'est pas lu sur un paragraphe (aria-prohibited-attr) : texte réservé aux lecteurs d'écran, le reste est visuel */}
        <span className="sr-only">{leadText(lead)}</span>
        {lead.map((part, i) => (
          <span key={i} aria-hidden="true" className={part.tone ? toneText[part.tone] : undefined}>
            {part.weather && (
              <span className="mr-1.5 inline-block align-[-0.1em]">
                <WeatherIcon weather={part.weather} size={24} />
              </span>
            )}
            {part.text.startsWith(',') ? part.text : `${i ? ' ' : ''}${part.text}`}
          </span>
        ))}
      </p>

      <ProjectLifeline {...life} />
      {context.isError && (
        <ErrorNotice error={new Error(tr('Les décisions de la frise ne se sont pas chargées.'))} onRetry={() => void context.refetch()} />
      )}

      {columns > 0 && (
        <div className={cn('grid grid-cols-1 gap-x-12 gap-y-6', columns === 3 ? 'lg:grid-cols-[5fr_3fr_4fr]' : columns === 2 ? 'lg:grid-cols-2' : 'max-w-3xl')}>
          {!a.vendor_view && (
            <Section title={tr('Ce qui coince')} count={items.length || undefined}>
              {items.length === 0 && <p className="m-0 py-3 text-muted">{quietSentence(p)}</p>}
              {/* Un bouton plein par zone (0.3.0, lot 1) : la première décision attendue de moi, les autres en contour */}
              {items.map((i) => (
                <HandleRow key={i.key} item={i} mine={Boolean(i.decide && myName && i.meta[0] === myName)} />
              ))}
            </Section>
          )}
          {hasNext && (
            <Section title={tr('La suite')}>
              {coming.map((m) => (
                <a key={m.id} href={meetingPath(m.id)} className="sl-row text-ink no-underline hover:bg-sunken/60">
                  <span className="flex min-w-0 flex-col">
                    <CodedName code={m.code} name={m.title} fixed className="sl-row-title" />
                    <span className="sl-row-sub">{m.title.startsWith(m.kind_label) ? tr('séance') : m.kind_label /* traduit par le serveur (0.2.1, L3) */}</span>
                  </span>
                  <span className="whitespace-nowrap font-data">{day(m.scheduled_at, false)} · {m.scheduled_at.slice(11, 16)}</span>
                </a>
              ))}
              {next.map((m) => {
                const days = daysBetween(today, m.due_date)
                return (
                  <div key={m.id} className="sl-row">
                    <span className="flex min-w-0 flex-col">
                      <CodedName code={m.code} name={m.name} fixed className="sl-row-title" />
                      <span className="sl-row-sub">{m.protected ? tr('jalon · date protégée') : tr('jalon')}</span>
                    </span>
                    <span className="whitespace-nowrap text-right font-data">
                      {day(m.due_date, false)}
                      <span className={cn('block sl-row-sub', m.overdue || m.late ? 'font-semibold text-rough' : days <= 14 ? 'font-medium text-ink' : undefined)}>
                        {m.overdue ? tr('en retard') : m.late ? tr('date protégée menacée') : days === 0 ? tr('aujourd’hui') : tr('dans {n} j', { n: days })}
                      </span>
                    </span>
                  </div>
                )
              })}
            </Section>
          )}
          {hasValue && (
            <Section title={shownBenefits.length ? tr('Ce que ça coûte et rapporte') : tr('Ce que ça coûte')}>
              {money && (
                <div className="flex flex-col gap-1.5 py-3">
                  <div className="flex items-baseline justify-between gap-3">
                    <span>
                      <strong className="font-data text-[length:var(--sl-card-title)] font-semibold">{euros(committed)}</strong>{' '}
                      <span className="text-muted">{tr('engagés sur {planned}', { planned: euros(planned) })}</span>
                    </span>
                    <span className="font-data text-muted">{pct(Math.round(((committed ?? 0) / (planned as number)) * 100))}</span>
                  </div>
                  <div className="sl-progress relative h-2 rounded-full bg-sunken">
                    <div className="h-2 rounded-full bg-accent" style={{ width: `${Math.min(100, Math.round(((committed ?? 0) / (planned as number)) * 100))}%` }} />
                  </div>
                  {!p.children.length && p.budget_spent ? <span className="sl-row-sub">{tr('{euros} facturés', { euros: euros(p.budget_spent) })}</span> : null}
                </div>
              )}
              {shownBenefits.map((b) => (
                <div key={b.id} className={cn('sl-row', money && 'border-t!')}>
                  <span className="flex min-w-0 flex-col">
                    <CodedName code={b.code} name={b.label} fixed className="sl-row-title" />
                    {b.indicator && <span className="sl-row-sub">{b.indicator}</span>}
                  </span>
                  {!b.amounts_hidden && b.target !== null && (
                    <span className="whitespace-nowrap text-right font-data">
                      {b.baseline !== null ? `${b.baseline} → ` : ''}
                      {b.target}
                      {b.unit ? ` ${b.unit}` : ''}
                      {b.target_date && <span className="block sl-row-sub">{day(b.target_date)}</span>}
                    </span>
                  )}
                </div>
              ))}
            </Section>
          )}
        </div>
      )}
      <ProjectScoring project={p} />
    </div>
  )
}
