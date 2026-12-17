import { useQuery } from '@tanstack/react-query'

import { api, type Weather, type WeekDecision, type WeekOut, type WeekProject } from '../../api'
import { WeatherIcon, weatherLabel } from '../../components/WeatherIcon'
import { Button, linkButton } from '../../components/ui/Button'
import { CodeMark } from '../../components/ui/CodeMark'
import { cn } from '../../lib/cn'
import { day, localToday } from '../../lib/format'
import { labelColon, tr } from '../../lib/i18n'
import { leadText, type LeadPart } from '../../lib/projectLead'
import { projectPath } from '../../lib/router'
import { useMe } from '../../lib/session'
import { changeText, perimeterLink, roughAge, roughest, sinceLastWeek, weekLead, whyThese, type Sector } from '../../lib/week'
import { cardBox } from '../../components/ui/Card'

/**
 * Éléments communs de « Depuis la semaine dernière » (passe de design 0.3.0, § 4) : vue du
 * périmètre d'un décideur (A1) et premier écran de la direction générale (B2). Tout vient de
 * `/portfolio/week`, déjà filtré par les droits de la personne.
 */

export const weekQuery = (scope: 'mine' | 'all') => ({ queryKey: ['week', scope], queryFn: () => api.week(scope), staleTime: 60_000 })

export function useSector(): Sector {
  return useMe().data?.sector === 'private' ? 'private' : 'public'
}

/** Adresse de la vue du périmètre (A1), ouverte depuis l'accueil et le portefeuille. */
const PERIMETER_PATH = '#/perimetre'

/**
 * Lien vers la vue du périmètre, pour qui en a un de nommé et lit au-delà : l'élu (délégation),
 * le pilote ou le directeur d'une direction. Rien sinon (DGS, contributeur).
 */
export function usePerimeter(enabled = true): PerimeterState {
  const me = useMe().data
  const q = useQuery({ ...weekQuery('mine'), enabled: enabled && Boolean(me?.is_member) })
  const w = q.data
  return {
    week: w && w.names.length > 0 && w.perimeter > 0 && w.perimeter < w.organisation_total ? w : null,
    failed: q.isError,
    retry: () => void q.refetch(),
  }
}

/** Ce que lit un écran du périmètre : le lien à montrer, ou l'échec du chargement (avec « Réessayer »). */
interface PerimeterState {
  week: WeekOut | null
  failed: boolean
  retry: () => void
}

/** Ligne du périmètre sous le titre d'un écran : le lien, ou une phrase qui dit l'échec (jamais un vide muet). */
export function PerimeterNote({ perimeter }: { perimeter: PerimeterState }) {
  if (perimeter.week)
    return (
      <p className="m-0">
        <PerimeterLink w={perimeter.week} />
      </p>
    )
  if (!perimeter.failed) return null
  return (
    <p role="alert" className="m-0 text-muted">
      {tr('Votre périmètre ne s’est pas chargé.')}{' '}
      <Button variant="link" onClick={perimeter.retry}>
        {tr('Réessayer')}
      </Button>
    </p>
  )
}

/** « Voir ma délégation » : lien discret (accueil, en-tête du portefeuille). */
function PerimeterLink({ w, className }: { w: WeekOut; className?: string }) {
  return (
    <a href={PERIMETER_PATH} className={cn('font-semibold text-accent no-underline hover:underline', className)}>
      {perimeterLink(w)} <span aria-hidden="true">›</span>
    </a>
  )
}

const LEAD_TONE = { calm: 'text-calm', swell: 'text-swell', rough: 'text-rough' } as const

/** Phrase d'état, lue d'un tenant par les lecteurs d'écran. */
export function Lead({ parts, children }: { parts: LeadPart[]; children?: React.ReactNode }) {
  return (
    <p className="sl-lead">
      <span className="sr-only">{leadText(parts)}</span>
      {parts.map((part, i) => (
        <span key={i} aria-hidden="true" className={part.tone ? LEAD_TONE[part.tone] : undefined}>
          {i ? ' ' : ''}
          {part.text}
        </span>
      ))}
      {children}
    </p>
  )
}

const ORDER: Weather[] = ['rough', 'swell', 'calm']
const BAR: Record<Weather, string> = { rough: 'bg-rough', swell: 'bg-swell', calm: 'bg-calm' }

/** Barre de répartition : grosse mer, houle, calme ; les nombres sont dits en légende. */
export function WeatherSpread({ weather }: { weather: Record<Weather, number> }) {
  const total = ORDER.reduce((s, k) => s + weather[k], 0)
  if (!total) return null
  return (
    <div className="flex flex-col gap-2">
      <div className="flex h-2.5 w-full overflow-hidden rounded-full bg-sunken" aria-hidden="true">
        {ORDER.filter((k) => weather[k]).map((k) => (
          <span key={k} className={BAR[k]} style={{ width: `${(weather[k] / total) * 100}%` }} />
        ))}
      </div>
      <ul className="m-0 flex list-none flex-wrap gap-x-5 gap-y-1 p-0 text-muted">
        {ORDER.map((k) => (
          <li key={k} className="flex items-center gap-1.5">
            <WeatherIcon weather={k} size={14} />
            <span className="font-data text-ink">{weather[k]}</span> {weatherLabel[k]}
          </li>
        ))}
      </ul>
    </div>
  )
}

/** La ligne « Depuis la semaine dernière ». */
export function SinceLastWeek({ w }: { w: WeekOut }) {
  return <p className="m-0 text-ink">{sinceLastWeek(w)}</p>
}

/** Liste du périmètre : une ligne par projet, sa météo et ce qui a changé ; une colonne au téléphone. */
export function WeekProjectList({ projects }: { projects: WeekProject[] }) {
  if (!projects.length) return null
  return (
    <ul className="m-0 list-none border-t border-line p-0">
      {projects.map((p) => (
        <li key={p.id} className="border-b border-line">
          <a
            href={projectPath(p.id)}
            className="grid min-h-[var(--sl-row-h)] grid-cols-[auto_minmax(0,1fr)] items-center gap-x-3 gap-y-0.5 py-2.5 text-ink no-underline hover:bg-sunken lg:grid-cols-[auto_minmax(0,1fr)_auto]"
          >
            <WeatherIcon weather={p.weather} size={18} />
            <span className="min-w-0">
              <span className="block font-medium [overflow-wrap:anywhere]"><CodeMark code={p.code} />{p.name}</span>
              {p.portfolio && <span className="block text-[length:var(--sl-text-min)] text-muted">{p.portfolio}</span>}
            </span>
            <span className={cn('col-start-2 text-[length:var(--sl-text-small)] lg:col-start-3 lg:text-right', p.change === 'worse' ? 'font-semibold text-rough' : p.change === 'better' ? 'text-calm' : 'text-muted')}>
              <span className="sr-only">{labelColon(tr('Depuis la semaine dernière'))}</span>
              {weatherLabel[p.weather]} · {changeText(p)}
            </span>
          </a>
        </li>
      ))}
    </ul>
  )
}

/** « Pourquoi ces N ? » : replié, il explique le dénominateur. */
export function WhyThese({ w, sector }: { w: WeekOut; sector: Sector }) {
  const why = whyThese(w, sector)
  return (
    <details className="sl-board-fold">
      <summary className="flex min-h-[var(--sl-target-min)] cursor-pointer list-none items-center gap-2 text-accent">
        <span aria-hidden="true" className="sl-board-fold-mark">›</span>
        {why.title}
      </summary>
      <ul className="m-0 flex list-none flex-col gap-1 p-0 pb-2 pl-5 text-muted">
        {why.lines.map((line) => (
          <li key={line}>{line}</li>
        ))}
      </ul>
    </details>
  )
}

/** Décisions en attente, les plus urgentes d'abord. */
export function DecisionList({ decisions, more }: { decisions: WeekDecision[]; more: number }) {
  if (!decisions.length) return null
  return (
    <ul className="m-0 list-none border-t border-line p-0">
      {decisions.map((d) => (
        <li key={d.id} className="border-b border-line">
          <a href={projectPath(d.project_id)} className="flex min-h-[var(--sl-row-h)] flex-col justify-center gap-0.5 py-2.5 text-ink no-underline hover:bg-sunken">
            <span className="font-medium [overflow-wrap:anywhere]"><CodeMark code={d.code} />{d.question}</span>
            <span className="text-[length:var(--sl-text-min)] text-muted">
              <CodeMark code={d.project_code} />{d.project} · <span className={d.late ? 'font-semibold text-rough' : undefined}>{d.late ? tr('en retard depuis le {date}', { date: day(d.due_date, false) }) : tr('pour le {date}', { date: day(d.due_date, false) })}</span>
              {d.mine ? '' : ` · ${d.recipient}`}
            </span>
          </a>
        </li>
      ))}
      {more > 0 && <li className="py-2 text-muted">{tr('et {n} autres', { n: more })}</li>}
    </ul>
  )
}

/** Projets en grosse mer avec leur ancienneté (B2). */
function RoughList({ w }: { w: WeekOut }) {
  const rows = roughest(w)
  const today = localToday()
  if (!rows.length) return null
  return (
    <ul className="m-0 list-none border-t border-line p-0">
      {rows.map((p) => (
        <li key={p.id} className="border-b border-line">
          <a href={projectPath(p.id)} className="grid min-h-[var(--sl-row-h)] grid-cols-[auto_minmax(0,1fr)] items-center gap-x-3 py-2.5 text-ink no-underline hover:bg-sunken lg:grid-cols-[auto_minmax(0,1fr)_auto]">
            <WeatherIcon weather="rough" size={18} />
            <span className="min-w-0 font-medium [overflow-wrap:anywhere]"><CodeMark code={p.code} />{p.name}</span>
            <span className="col-start-2 text-[length:var(--sl-text-small)] text-muted lg:col-start-3">{roughAge(p.rough_since, today) ?? weatherLabel.rough}</span>
          </a>
        </li>
      ))}
    </ul>
  )
}

/** Bouton « Voir toute la collectivité » : retour au portefeuille entier. */
export const wholeButton = linkButton('secondary')

/**
 * Premier écran de la direction générale (B2, N33) : la semaine en une page. Phrase d'état, ce qui
 * a changé depuis la semaine dernière, la décision la plus urgente et les projets en grosse mer
 * avec leur ancienneté. Un seul bouton plein : « Préparer la décision ». L'envoi du rapport n'est
 * pas encore décidé (étude, § 4) : pas de bouton.
 */
export function WeekBoard({ w, sector, onPrepare }: { w: WeekOut; sector: Sector; onPrepare?: (d: WeekDecision) => boolean }) {
  const urgent = w.decisions[0]
  const rough = roughest(w)
  return (
    <section aria-label={tr('La semaine')} className="flex flex-col gap-5">
      <Lead parts={weekLead(w, sector)} />
      <SinceLastWeek w={w} />
      {urgent && (
        <div className={`flex flex-col gap-2 ${cardBox} p-4`}>
          <p className="m-0 text-[length:var(--sl-text-min)] font-semibold tracking-wide text-muted uppercase">{tr('Décision la plus urgente')}</p>
          <p className="m-0 font-medium [overflow-wrap:anywhere]"><CodeMark code={urgent.code} />{urgent.question}</p>
          <p className="m-0 text-muted">
            <CodeMark code={urgent.project_code} />{urgent.project} ·{' '}
            <span className={urgent.late ? 'font-semibold text-rough' : undefined}>
              {urgent.late ? tr('en retard depuis le {date}', { date: day(urgent.due_date, false) }) : tr('pour le {date}', { date: day(urgent.due_date, false) })}
            </span>
          </p>
          <a
            href={projectPath(urgent.project_id)}
            onClick={(e) => {
              if (onPrepare?.(urgent)) e.preventDefault()
            }}
            className={cn(linkButton('primary'), 'self-start max-lg:w-full max-lg:justify-center')}
          >
            {tr('Préparer la décision')}
          </a>
          {w.decisions_pending > 1 && <p className="m-0 text-[length:var(--sl-text-min)] text-muted">{w.decisions_pending === 2 ? tr('1 autre décision attend') : tr('{n} autres décisions attendent', { n: w.decisions_pending - 1 })}</p>}
        </div>
      )}
      {rough.length > 0 && (
        <div className="flex flex-col gap-1">
          <h2 className="m-0 flex items-baseline gap-2 text-[length:var(--sl-card-title)] font-display-style">
            {tr('En grosse mer')} <span className="font-data text-[length:var(--sl-text-min)] font-normal text-muted">{rough.length}</span>
          </h2>
          <RoughList w={w} />
        </div>
      )}
    </section>
  )
}
