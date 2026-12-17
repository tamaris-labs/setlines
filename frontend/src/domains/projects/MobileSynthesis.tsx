import { useQuery } from '@tanstack/react-query'
import { useState, type ReactNode } from 'react'
import { IconMessagePlus } from '@tabler/icons-react'

import { api, type ProjectDetail, type Weather } from '../../api'
import { radioKeys } from '../../lib/radioArrows'
import { cn } from '../../lib/cn'
import { day, daysBetween, euros, pct } from '../../lib/format'
import { useHidden } from '../../lib/modules'
import { projectWork } from '../../lib/projectWork'
import { useMe } from '../../lib/session'
import { OriginLink } from './OriginLink'
import { projectTabs } from '../../components/ProjectTabs'
import { ProjectScoring } from './ProjectScoring'
import { ProjectSheetButton } from './ProjectSheetButton'
import { Button } from '../../components/ui/Button'
import { CodeMark } from '../../components/ui/CodeMark'
import { Metric, Metrics } from '../../components/ui/Metrics'
import { Field, Textarea } from '../../components/ui/Field'
import { FormShell, mustSucceed } from '../../components/ui/FormShell'
import { WeatherIcon, weatherLabel, weatherMeaning } from '../../components/WeatherIcon'
import { tr } from '../../lib/i18n'
import { statePhrase } from '../../lib/statePhrase'
import { toast } from '../../components/ui/toast'

/**
 * Synthèse d'un projet au téléphone (lot DC, P2.1) : trois blocs dans cet ordre, dans le premier
 * écran. (1) Où en est-on : état de la mer, avancement, fin prévue et la fin projetée si elle
 * diverge. (2) Prochain jalon : nom, date, marge d'une date protégée. (3) À traiter : le bloc
 * existant, reçu tel quel. Le reste est replié sous « Fiche complète » (0.9.3).
 * Les données viennent de la fiche et de la projection, déjà lues dans les droits de la personne.
 */
export function MobileSynthesis({
  project: p,
  progress,
  weather,
  planned,
  committed,
  canGiveNews,
  canSetProgrammeWeather = false,
  onWeather,
  toHandle,
  timeline,
  notice,
  essentials,
}: {
  /** Le haut de la fiche : description, responsable, statut, méthode (A3, 0.8.5) */
  essentials?: ReactNode
  /** Bandeau « En préparation » : remplace la météo, qu'un projet non lancé n'a pas encore */
  notice?: ReactNode
  project: ProjectDetail
  progress: number
  weather: Weather
  /** Budgets cumulés des sous-projets pour un programme, comme à l'ordinateur (audit élus, A2) */
  planned: number | null
  committed: number | null
  canGiveNews: boolean
  /**
   * Programme (retour du 07/12, « A », 0.9.3) : son gestionnaire donne la météo qu'il déclare, comme
   * à l'ordinateur, sans rouvrir le relevé ; la bande du haut reste la météo consolidée ; ni « Rien à
   * signaler » ni appel à donner des nouvelles, qui valent pour un projet
   */
  canSetProgrammeWeather?: boolean
  onWeather: (w: Weather, comment?: string) => Promise<boolean>
  toHandle: ReactNode
  /** La frise de vie du projet, en liste (revue du design, 0.1.18) */
  timeline?: ReactNode
}) {
  const active = !p.children.length && p.status === 'active'
  const projection = useQuery({ queryKey: ['projection', p.id], queryFn: () => api.projection(p.id), enabled: active })
  const slip = projection.data?.slip_days ?? 0
  const next = p.milestones.filter((m) => !m.done).sort((a, b) => a.planned_date.localeCompare(b.planned_date))[0]
  const margin = next?.protected ? daysBetween(next.planned_date, next.due_date) : null
  const [news, setNews] = useState(false)
  return (
    <div className="flex flex-col gap-3" data-mobile-synthesis>
      {/* 0.1.7 (D-32) : la météo en tête, en bande teintée ; puis les chiffres en relevé */}
      {notice ?? <WeatherBand weather={weather} slip={slip} />}
      {/* Tablette en portrait (0.8.3) : l'état à gauche, ce qui attend et le calendrier à droite ;
          au téléphone, une seule colonne dans le même ordre */}
      <div className="sl-blocs flex flex-col gap-3 gap-x-8">
      <div className="flex min-w-0 flex-col gap-3">
      <Metrics label={tr('Où en est-on')}>
        <Metric label={tr('avancement')} value={`${pct(progress)}`} />
        {slip > 0 && projection.data?.forecast_end ? (
          // Revue du design (0.1.18) : pas de rouge sous un bandeau calme pour quelques jours d'écart
          <Metric label={tr('fin projetée, {day}', { day: day(projection.data.forecast_end) })} value={`+${slip} j`} tone={slip > 14 ? 'rough' : undefined} />
        ) : (
          <Metric label={tr('fin prévue')} value={day(p.end_date)} />
        )}
        {p.access.can_see_amounts && planned ? <Metric label={tr('sur {amount}', { amount: euros(planned) })} value={euros(committed)} /> : null}
        {/* 0.1.17 (E29) : projet client, la marge en tête au téléphone et non repliée sous les détails */}
        {p.access.can_see_amounts && (p.margin_actual ?? p.margin_planned) != null ? (
          <Metric label={p.margin_actual != null ? tr('marge réalisée') : tr('marge prévue')} value={euros(p.margin_actual ?? p.margin_planned)} tone={(p.margin_actual ?? p.margin_planned)! < 0 ? 'rough' : undefined} />
        ) : null}
      </Metrics>
      {/* Programme (0.9.3) : la même feuille pour la météo que déclare son gestionnaire */}
      {(canGiveNews || canSetProgrammeWeather) && (
        <Button variant="primary" className="h-12 justify-center gap-2" onClick={() => setNews(true)}>
          <IconMessagePlus size={20} stroke={1.9} aria-hidden="true" />
          {tr('Donner la météo')}
        </Button>
      )}
      {/* « Rien à signaler » (choix du 24/11) : la même météo, datée du jour, en un geste */}
      {canGiveNews && (
        <Button variant="secondary" className="h-12 justify-center" onClick={() => onWeather(p.weather)}>
          {tr('Rien à signaler')}
        </Button>
      )}

      <ProjectWork project={p} />

      {/* Description, responsable (cercle de la liste des projets), statut et méthode (A3, 0.8.5) */}
      {essentials}

      {/* Un programme sans jalon propre : ses jalons sont dans ses sous-projets */}
      {(next || !p.children.length) && <section aria-label={tr('Prochain jalon')} className="flex flex-wrap items-baseline justify-between gap-x-3">
        <span className="text-muted">{tr('Prochain jalon')}</span>
        {next ? (
          <span className={cn(next.overdue && 'font-semibold text-rough')}>
            <CodeMark code={next.code} /><span className="font-semibold">{next.name}</span>
            {next.protected && <span className="text-ink">{tr('· protégé')}</span>}
            {' · '}
            {next.overdue ? tr('non atteint, date passée · ') : ''}
            {day(next.planned_date)}
            {margin !== null && (margin < 0 ? tr(' · dépasse de {v} j sa date due', { v: -margin }) : tr(' · {margin} j de marge', { margin }))}
          </span>
        ) : (
          <span className="text-muted">{tr('Aucun à venir.')}</span>
        )}
      </section>}

      <OriginLink projectId={p.id} />
      </div>

      <div className="flex min-w-0 flex-col gap-3">
      {toHandle}

      {timeline}

      <ProjectScoring project={p} />

      {/* Revue du design (0.1.18) : les deux sorties (phrase, fiche d'une page) après le contenu, sur une ligne */}
      <div className="flex flex-wrap items-center gap-x-5">
        <button
          type="button"
          className="min-h-[var(--sl-target-min)] bg-transparent p-0 font-semibold text-accent"
          onClick={() =>
            void navigator.clipboard
              ?.writeText(statePhrase({ code: p.code, name: p.name, weather, progress, end: p.end_date, forecastEnd: projection.data?.forecast_end, slipDays: slip }))
              .then(() => toast.success(tr('Copié')))
          }
        >
          {tr('Copier l’état en une phrase')}
        </button>
        <ProjectSheetButton project={p} progress={progress} weather={weather} planned={planned} committed={committed} spent={p.children.length ? null : p.budget_spent} className="min-h-[var(--sl-target-min)] font-semibold" />
      </div>
      </div>
      </div>

      {(canGiveNews || canSetProgrammeWeather) && <NewsSheet open={news} onClose={() => setNews(false)} value={p.weather} onPick={onWeather} programme={p.children.length > 0} />}
    </div>
  )
}

/**
 * Bande météo de la synthèse (0.1.7) : l'état de la mer en grand, sur sa teinte. La clé suit la
 * météo : quand on la change (« Donner des nouvelles »), la teinte se pose et la vague se lève
 * une fois ; sans mouvement si le système le demande.
 */
function WeatherBand({ weather, slip = 0 }: { weather: Weather; slip?: number }) {
  // « Dans les temps » ne se dit pas à côté d'une fin qui glisse (audit demandeur, M6)
  const meaning = weather === 'calm' && slip > 0 ? tr('à surveiller : la fin glisse de {slip} j', { slip }) : weatherMeaning[weather]
  // Bord à bord, filet bas dans la couleur de la mer (style Registre : filets plutôt que cartes)
  const tint = { calm: 'bg-calm/10 text-calm border-calm', swell: 'bg-swell/10 text-swell border-swell', rough: 'bg-rough/10 text-rough border-rough' }[weather]
  return (
    <section key={weather} aria-label={tr('Météo')} data-weather-band={weather} className={cn('sl-weather-band -mx-gutter flex items-center gap-4 border-b-2 px-gutter py-5', tint)}>
      <span className="sl-weather-band-wave flex shrink-0">
        <WeatherIcon weather={weather} size={36} />
      </span>
      <span className="flex min-w-0 flex-col">
        <span className="text-[length:var(--sl-band-value)] leading-tight font-semibold tracking-[var(--sl-display-tracking)]">{weatherLabel[weather]}</span>
        <span className="text-[length:var(--sl-metric-label)] text-ink">{meaning}</span>
      </span>
    </section>
  )
}

/**
 * Le travail du projet au téléphone (rc.17) : ce qui m'attend ici, et un lien visible vers tout le
 * travail, auparavant derrière le titre (« Aller à »).
 */
function ProjectWork({ project: p }: { project: ProjectDetail }) {
  const hidden = useHidden(useMe().data)
  const tab = projectTabs(p, hidden).find((t) => t.id === 'travail')
  const work = useQuery({ queryKey: ['me', 'work'], queryFn: api.work.mine, enabled: Boolean(tab) })
  if (!tab) return null
  const { shown, total } = projectWork(work.data ?? [], p.id)
  // Un lecteur sans travail ici n'a pas à lire « Rien pour vous » en tête de chaque fiche (audit élu, C19)
  if (total === 0 && !p.access.can_edit) return null
  return (
    <section aria-label={tr('Mon travail sur ce projet')} className="flex flex-col border-y border-line py-2">
      <div className="flex items-center justify-between gap-3">
        <span className="font-semibold">{tr('Mon travail')}{total > 0 && <span className="font-normal text-muted"> · {total}</span>}
        </span>
        <a href={tab.href} className="flex min-h-[var(--sl-target-min)] items-center text-accent no-underline">{tr('Tout le travail ›')}</a>
      </div>
      {work.isSuccess && total === 0 && <p className="m-0 text-muted">{tr('Rien pour vous sur ce projet.')}</p>}
      {shown.length > 0 && (
        <ul className="m-0 flex list-none flex-col divide-y divide-line p-0">
          {shown.map((i) => (
            <li key={`${i.kind}-${i.id}`}>
              <a href={i.link} className="flex min-h-[var(--sl-target-min)] items-baseline justify-between gap-3 py-2 text-ink no-underline">
                <span className="min-w-0 flex-1"><CodeMark code={i.code} />{i.title}</span>
                {i.due && <span className={cn('shrink-0', i.late ? 'font-semibold text-rough' : 'text-muted')}>{day(i.due, false)}</span>}
              </a>
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}

/** « Donner des nouvelles » en feuille (lot DC, P2.4) : l'état de la mer en trois gros boutons, « Pourquoi ? », envoyer. */
function NewsSheet({ open, onClose, value, onPick, programme = false }: { open: boolean; onClose: () => void; value: Weather; onPick: (w: Weather, comment?: string) => Promise<boolean>; programme?: boolean }) {
  const [choice, setChoice] = useState<Weather>(value)
  const [comment, setComment] = useState('')
  return (
    <FormShell
      variant="center"
      open={open}
      onClose={onClose}
      title={tr('Donner la météo')}
      // Programme (0.9.5) : la météo que déclare son responsable, distincte de la consolidée
      description={programme ? tr('La météo déclarée par le responsable du programme, et pourquoi ; la météo consolidée suit ses sous-projets.') : tr('L\'état de la mer du projet, et pourquoi.')}
      onSubmit={async () => {
        await mustSucceed(onPick(choice, comment.trim() || undefined))
        setComment('')
      }}
      submitLabel={tr('Envoyer la météo')}
      dirty={choice !== value || Boolean(comment.trim())}
    >
        <div role="radiogroup" aria-label={tr('Météo du projet')} className="grid grid-cols-3 gap-2" onKeyDown={radioKeys((i) => setChoice((['calm', 'swell', 'rough'] as Weather[])[i]))}>
          {(['calm', 'swell', 'rough'] as Weather[]).map((w) => (
            <button
              key={w}
              type="button"
              role="radio"
              aria-checked={choice === w}
              tabIndex={choice === w ? 0 : -1}
              aria-label={`${weatherLabel[w]} : ${weatherMeaning[w]}`}
              onClick={() => setChoice(w)}
              className={cn('flex min-h-20 flex-col items-center justify-center gap-1.5 rounded-ui-sm border-2 bg-surface', choice === w ? 'border-current font-semibold' : 'border-line text-muted')}
              style={choice === w ? { color: `var(--sl-${w})` } : undefined}
            >
              <WeatherIcon weather={w} size={24} />
              {weatherLabel[w]}
            </button>
          ))}
        </div>
        <Field name="comment" label={tr('Pourquoi ? (facultatif)')}>
          {(id) => <Textarea id={id} value={comment} maxLength={1000} rows={3} onChange={(e) => setComment(e.target.value)} />}
        </Field>
    </FormShell>
  )
}

/**
 * Au téléphone, le reste de la fiche replié sous « Fiche complète » (0.9.3) ; sur ordinateur, inchangé.
 * Son contenu n'est monté qu'à la première ouverture (1.0.3) : replié, il lançait une dizaine
 * d'appels (bénéfices, dépendances, équipes, projection…) que personne ne voyait.
 */
export function MobileDetails({ mobile, open = false, children }: { mobile: boolean; open?: boolean; children: ReactNode }) {
  const [ever, setEver] = useState(open)
  if (!mobile) return <>{children}</>
  return (
    // Revue du design (0.1.18) : plus de cadre autour des détails (une boîte dans la boîte au téléphone)
    // Chevron commun des plis (0.7.4) : le pli se reconnaît, comme « Conformité » juste dessous
    <details className="sl-group sl-detail" open={open || undefined} onToggle={(e) => e.currentTarget.open && setEver(true)}>
      <summary className="sl-group-title flex min-h-[var(--sl-target-min)] cursor-pointer list-none items-center font-semibold">{tr('Fiche complète')}</summary>
      <div className="flex flex-col gap-6 pt-3">{ever && children}</div>
    </details>
  )
}
