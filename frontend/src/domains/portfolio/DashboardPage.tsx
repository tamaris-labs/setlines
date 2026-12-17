import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Fragment, useEffect, useRef, useState, type ReactNode } from 'react'

import { api, type ArbitrationItem, type Dashboard, type Project, type Weather, type WorkItem } from '../../api'
import { AnswerDialog } from '../../components/ArbitrationsPanel'
import { TaskSheet, type SheetTask } from '../../components/TaskSheet'
import { WeatherIcon, weatherLabel } from '../../components/WeatherIcon'
import { Badge } from '../../components/ui/Badge'
import { Card, CardHeader } from '../../components/ui/Card'
import { DataTable } from '../../components/ui/DataTable'
import { BoardFold, meetingProject, openFold } from './BoardFold'
import { Button, linkButton } from '../../components/ui/Button'
import { cn } from '../../lib/cn'
import { day, daysBetween, localToday, pct } from '../../lib/format'
import { mondayOf, toSend, weekIsEmpty } from '../../lib/timesheet'
import { frDate } from '../../lib/instances'
import { loadTone } from '../../lib/peak'
import { hashParam, meetingPath, projectPath } from '../../lib/router'
import { scrollToCard } from '../../lib/stepLink'
import { useMe } from '../../lib/session'
import { homeBlocks, shownLink, useHidden } from '../../lib/modules'
import { buildTree, pathTo } from '../../lib/indicators'
import { OverviewSynthesis } from './OverviewSynthesis'
import { OnboardingCard } from '../platform/HelpPage'
import { notifyWithUndo, toast } from '../../components/ui/toast'
import { pickable, useWorkSelection } from './WorkSelection'
import { MyWeek } from './MyWeek'
import { DemoPathCard } from './DemoPathCard'
import { useDashboardAction } from './dashboardAction'
import { MyLoadCard, TeamOverloadCard, TimeToValidateCard } from './OptionalCards'
import { PortfolioRiskMatrix, TopRisks } from './PortfolioRisks'
import { FoldList } from '../../components/ui/Fold'
import { DESKTOP_FOLD_LIMIT } from '../../lib/fold'
import { WorkshopLink } from './WorkshopLink'
import { BenefitsSummaryCard, RoiSummaryCard } from './BenefitsSummary'
import { MobileWeek } from './MobileWeek'
import { QueryState } from '../../components/ui/QueryState'
import { ScreenHeader } from '../../components/ui/ScreenHeader'
import { Metric, Metrics } from '../../components/ui/Metrics'
import { LabelChips, LabelFilter, labelsQuery } from '../../components/Marks'
import { useMobile } from '../../lib/breakpoint'
import { IconCheck, IconClock } from '@tabler/icons-react'
import { SwipeRow } from '../../components/ui/SwipeRow'
import { ActionsButton, type Action } from '../../components/ui/ContextMenu'
import { FormShell } from '../../components/ui/FormShell'
import { CodedName, CodeMark } from '../../components/ui/CodeMark'
import { gestureLabel, performReport, performWork, reportDates, workGestures, type WorkApi } from '../../lib/rowGestures'
import { CHASE_VIA, isChase, splitWork } from '../../lib/workSplit'
import { DashboardCustomize, layoutQueryKey } from './DashboardCustomize'
import { QuestionGroup } from '../../components/QuestionGroup'
import { eligibleCards, groupCards, showsRiskMatrix, visibleCards, type CardKey } from '../../lib/dashboardLayout'
import { closeHashParam, openHashParam, useHashParam } from '../../lib/sheetParam'
import { lang, locale, monthsShort, percentText, tr } from '../../lib/i18n'
import { plainText } from '../../lib/richText'
import { asideText } from '../../lib/portfolioCount'
import { MyLoadStrip } from '../../components/PersonLoad'
import { BoardSection, DayFeed, SeaGrid, SixWeeksRibbon, TeamOverload } from './DayBoard'
import { Segmented } from '../../components/ui/Tabs'
import { ToggleButton } from '../../components/ui/ToggleButton'
import { dashboardLead } from '../../lib/dashboardLead'
import { dayFeed, sixWeeks, watchReason } from '../../lib/dayFeed'
import { leadText } from '../../lib/projectLead'
import { MyProjectsTable } from './MyProjectsTable'
import { PerimeterNote, WeekBoard, usePerimeter, useSector, weekQuery } from './WeekViews'
import { FeatureSuggestion } from './FeatureSuggestion'

const MONTHS = lang() === 'en' ? monthsShort() : ['jan', 'fév', 'mar', 'avr', 'mai', 'juin', 'juil', 'août', 'sep', 'oct', 'nov', 'déc']
type TeamLoad = NonNullable<Dashboard['teams']>[number]

/**
 * Liste sur deux colonnes quand sa carte est large (#149) : « À surveiller » à côté de la matrice,
 * « Prochaines échéances » seule en fin de rangée. Elle fait alors moitié moins haut.
 */
const TWO_COLUMNS_WHEN_WIDE = 'm-0 list-none p-0 @3xl:grid @3xl:grid-cols-2 @3xl:gap-x-6'

type BoardView = 'day' | 'portfolio' | 'teams'

/**
 * Projets par direction, « Où regarder » et frise du portefeuille. Elle lit la même route que la
 * carte : ce que la personne ne peut pas lire n'y figure pas (projets masqués, montants, risques).
 */
function PortfolioOverview({ part }: { part: 'groups' | 'timeline' }) {
  const me = useMe().data
  const hidden = useHidden(me)
  const map = useQuery({ queryKey: ['map', null], queryFn: () => api.map(null) })
  if (!map.data || !map.data.projects.length) return null
  const data = map.data
  return (
    <OverviewSynthesis
      data={data}
      figures={false}
      only={part}
      hidden={hidden}
      canArbitrate={Boolean(me?.can_arbitrate)}
      onOpenGroup={(key) => {
        const path = pathTo(buildTree(data, 'org'), key) ?? []
        window.location.hash = `#/carte?l=org&v=carte${path.length ? `&p=${path.join(',')}` : ''}`
      }}
    />
  )
}
/** Cartes du portefeuille et des équipes : chacune garde sa règle d'apparition et son rang choisi. */
const PORTFOLIO_CARDS: CardKey[] = ['counts', 'watch', 'risk_matrix', 'top_risks', 'pending_arbitrations', 'my_projects', 'benefits']
const TEAM_CARDS: CardKey[] = ['team_load']
const LEAD_TONE = { calm: 'text-calm', swell: 'text-swell', rough: 'text-rough' } as const

export function DashboardPage() {
  const query = useQuery({ queryKey: ['dashboard'], queryFn: api.dashboard })
  const me = useMe().data
  const work = useQuery({ queryKey: ['me', 'work'], queryFn: api.work.mine, enabled: Boolean(me) })
  const meetings = useQuery({ queryKey: ['me', 'meetings'], queryFn: api.meetings.mine, enabled: Boolean(me?.is_member) })
  const arbitrations = useQuery({ queryKey: ['me', 'arbitrations'], queryFn: api.arbitrations.mine, enabled: Boolean(me?.is_member) })
  // Disposition choisie (lot EI) : la sienne, gardée sur le serveur ; sans elle, celle du profil
  const layout = useQuery({ queryKey: layoutQueryKey, queryFn: api.dashboardLayout.get, enabled: Boolean(me) })
  const [answering, setAnswering] = useState<ArbitrationItem | null>(null)
  // « Rien à signaler » (choix du 24/11) : la même météo redonnée, datée du jour
  const qc = useQueryClient()
  const news = useMutation({
    mutationFn: (p: { id: string; weather: Weather }) => api.project.weather(p.id, p.weather),
    onSuccess: () => {
      toast(tr('Météo confirmée'))
      void qc.invalidateQueries({ queryKey: ['dashboard'] })
    },
    onError: (e: Error) => toast.error(e.message),
  })
  const [customizing, setCustomizing] = useState(false)
  // « Le point du jour » (revue du design, 0.1.18) : trois vues au lieu d'un long défilement
  const [view, setView] = useState<BoardView>('day')
  // Mêmes modules que le menu : rien de Spot ni de Peak quand ils sont masqués
  const hidden = useHidden(me)
  const blocks = homeBlocks(me, hidden)
  const mobile = useMobile()
  // « Depuis la semaine dernière » (0.3.0) : le périmètre nommé des décideurs (A1), et la semaine
  // de toute l'organisation pour la direction générale, qui n'en a pas (B2)
  const sector = useSector()
  const decider = ['direction', 'pilot', 'reader'].includes(query.data?.profile ?? '')
  const mineWeek = useQuery({ ...weekQuery('mine'), enabled: decider && Boolean(me?.is_member) })
  const perimeter = usePerimeter(decider)
  // Direction générale : un décideur qui lit toute l'organisation sans périmètre nommé (la DGS,
  // lectrice de toute la collectivité ; un dirigeant) ; l'élu, lui, a sa délégation
  const general =
    (query.data?.profile === 'direction' || query.data?.profile === 'reader') &&
    query.data.counts.portfolio !== undefined &&
    mineWeek.data !== undefined &&
    mineWeek.data.names.length === 0 &&
    mineWeek.data.kind !== 'delegation'
  const allWeek = useQuery({ ...weekQuery('all'), enabled: general })
  const thisMonday = mondayOf(localToday())
  const timeNow = useQuery({ queryKey: ['me', 'time', thisMonday], queryFn: () => api.time.week(thisMonday), enabled: Boolean(blocks.myWeek) })
  const lastMonday = mondayOf(thisMonday, -1)
  const timeBefore = useQuery({ queryKey: ['me', 'time', lastMonday], queryFn: () => api.time.week(lastMonday), enabled: Boolean(blocks.myWeek) })
  const sendStart = toSend(timeBefore.data?.weeks).length ? lastMonday : toSend(timeNow.data?.weeks).length ? thisMonday : null
  const action = useDashboardAction(arbitrations.data, sendStart, setAnswering)
  const generalWeek = general ? allWeek.data : undefined
  if (!query.data)
    return (
      <QueryState query={query} shape="block" fallback={tr('Le tableau de bord n’a pas pu être chargé.')}>
        {() => null}
      </QueryState>
    )
  const d = query.data
  const isMember = Boolean(me?.is_member)
  // Un seul bloc de risques (retour du 1er novembre) : la matrice, quand elle est là, liste déjà
  // les risques du plus critique au moins critique ; « Risques les plus critiques » sinon
  const matrix = showsRiskMatrix({ profile: d.profile, isMember })
  // Composer ne donne accès à rien : seules les cartes que la personne peut voir se proposent
  const eligible = eligibleCards({
    profile: d.profile,
    isMember,
    blocks,
    topRisks: Boolean(d.top_risks),
    pendingArbitrations: Boolean(d.arbitrations),
    teams: Boolean(d.teams),
  })
  const order = visibleCards(eligible, layout.data?.custom ? layout.data : null)
  const grouped = groupCards(order)

  // Chaque carte garde sa règle d'apparition : vide, elle reste absente
  const cards: Record<CardKey, ReactNode> = {
    counts: !['contributor', 'guest', 'vendor'].includes(d.profile) && (
      <div className="lg:col-span-2">
        <Counts d={d} />
      </div>
    ),
    my_work: blocks.myWork && (work.data?.length ?? 0) > 0 && <MyWork items={work.data ?? []} />,
    // Ma semaine repliée au téléphone (lot DC, P1.6) ; absente sans temps passés (lot EA) ni tâche à saisir (1.1.1)
    my_week: blocks.myWeek && timeNow.data && !weekIsEmpty(timeNow.data.rows.length, thisMonday, localToday()) && <MyWeek fold={mobile} />,
    onboarding: <OnboardingCard compact />,
    watch: d.watch.length > 0 && (
      // Avec la matrice (pleine largeur), « À surveiller » prend aussi toute la rangée (rc.14)
      <Card className={cn('@container', matrix && order.includes('risk_matrix') && 'lg:col-span-2')}>
        <CardHeader title={tr('À surveiller')} count={d.watch.length} />
        <FoldList
          desktopLimit={DESKTOP_FOLD_LIMIT}
          className={TWO_COLUMNS_WHEN_WIDE}
          items={d.watch}
          row={(w) => (
            <li key={w.id} className="border-b border-line last:border-0">
              <a href={projectPath(w.id)} className="flex items-start gap-3 px-5 py-3 text-ink no-underline hover:bg-sunken">
                <WeatherIcon weather={w.weather} size={18} />
                <span className="flex min-w-0 flex-col">
                  <CodedName code={w.code} name={w.name} fixed className="font-semibold" />
                  <span className="text-[length:var(--sl-text-small)] text-muted">{w.reasons.map(watchReason).join(' · ')}</span>
                </span>
              </a>
            </li>
          )}
        />
      </Card>
    ),
    // Risques (rc.7, lot R3) : direction et pilotes, quand la matrice n'est pas là
    top_risks: d.top_risks && !matrix && <TopRisks risks={d.top_risks} />,
    my_arbitrations: (arbitrations.data?.length ?? 0) > 0 && (
      <Card>
        <CardHeader title={tr('Arbitrages à rendre')} count={arbitrations.data?.length} />
        <FoldList
          desktopLimit={DESKTOP_FOLD_LIMIT}
          items={arbitrations.data ?? []}
          row={(r) => (
            <li key={r.id} className="border-b border-line last:border-0">
              <button
                type="button"
                onClick={() => setAnswering(r)}
                className="flex w-full items-center justify-between gap-3 bg-transparent px-5 py-3 text-left text-ink hover:bg-sunken"
              >
                <span className="flex min-w-0 flex-col">
                  <span className="font-semibold"><CodeMark code={r.code} />{plainText(r.question)}</span>
                  <span className="truncate text-[length:var(--sl-text-small)] text-muted">
                    <CodeMark code={r.project_code} />{r.project} · {r.requester}
                  </span>
                </span>
                <span className={cn('shrink-0 font-data', r.late ? 'font-semibold text-rough' : 'text-muted')}>
                  {r.late ? tr('échu ') : ''}
                  {day(r.due_date, false)}
                </span>
              </button>
            </li>
          )}
        />
      </Card>
    ),
    // Arbitrages en attente du périmètre (lot ED) : direction et pilotes
    pending_arbitrations: (d.arbitrations?.pending ?? 0) > 0 && d.arbitrations && (
      <Card>
        <CardHeader
          title={tr('Arbitrages en attente')}
          count={d.arbitrations.pending}
          mobileSubtitle
          subtitle={
            d.arbitrations.late
              ? tr('Dont {late} en retard : le décideur est relancé, puis le niveau au-dessus après une semaine.', { late: d.arbitrations.late })
              : tr('Décisions demandées dans votre périmètre, toutes dans les temps.')
          }
        />
        <FoldList
          desktopLimit={DESKTOP_FOLD_LIMIT}
          items={d.arbitrations.items}
          row={(r) => (
            <li key={r.id} className="border-b border-line last:border-0">
              <a href={`${projectPath(r.project_id)}?onglet=arbitrages&arbitrage=${r.id}`} className="flex items-center justify-between gap-3 px-5 py-3 text-ink no-underline hover:bg-sunken">
                <span className="flex min-w-0 flex-col">
                  <span className="font-semibold"><CodeMark code={r.code} />{plainText(r.question)}</span>
                  <span className="truncate text-[length:var(--sl-text-small)] text-muted"><CodeMark code={r.project_code} />{tr('{project} · attendu de {recipient}', { project: r.project, recipient: r.recipient })}</span>
                </span>
                <span className={cn('shrink-0 font-data', r.late ? 'font-semibold text-rough' : 'text-muted')}>
                  {r.late ? tr('échu ') : ''}
                  {day(r.due_date, false)}
                </span>
              </a>
            </li>
          )}
        />
      </Card>
    ),
    meetings: (meetings.data?.length ?? 0) > 0 && (
      <Card>
        <CardHeader title={tr('Mes prochaines séances')} count={meetings.data?.length} />
        <FoldList
          desktopLimit={DESKTOP_FOLD_LIMIT}
          items={meetings.data ?? []}
          row={(m) => (
            <li key={m.id} className="border-b border-line last:border-0">
              <a href={meetingPath(m.id)} className="flex items-center justify-between gap-3 px-5 py-3 text-ink no-underline hover:bg-sunken">
                <span className="flex min-w-0 flex-col">
                  <CodedName code={m.code} name={m.title} fixed className="font-semibold" />
                  {meetingProject(m) && (
                    <span className="truncate text-[length:var(--sl-text-small)] text-muted" title={m.project}>
                      <CodeMark code={m.project_code} />{m.project}
                    </span>
                  )}
                </span>
                <span className="shrink-0 font-data">{frDate(m.scheduled_at, false)} · {new Date(m.scheduled_at).toLocaleTimeString(locale(), { hour: '2-digit', minute: '2-digit' })}</span>
              </a>
            </li>
          )}
        />
      </Card>
    ),
    deadlines: (
      <Card className="@container">
        <CardHeader title={tr('Prochaines échéances')} count={d.deadlines.length || undefined} subtitle={d.profile === 'vendor' ? tr('Tâches confiées et jalons') : tr('Jalons à venir')} />
        {d.deadlines.length ? (
          <FoldList
            desktopLimit={DESKTOP_FOLD_LIMIT}
            className={TWO_COLUMNS_WHEN_WIDE}
            items={d.deadlines}
            row={(e, i) => {
              const left = daysBetween(localToday(), e.date)
              return (
                <li key={`${e.project_id}-${e.name}-${i}`} className="border-b border-line last:border-0">
                  <a href={(e.link && shownLink(e.link, hidden)) ?? projectPath(e.project_id)} className="flex items-center justify-between gap-3 px-5 py-3 text-ink no-underline hover:bg-sunken">
                    <span className="flex min-w-0 flex-col">
                      <span className="flex items-center gap-2 font-semibold">
                        <span className={e.protected ? 'text-swell' : 'text-muted'}>{e.kind === 'milestone' ? '◆' : '▬'}</span>
                        <CodedName code={e.code} name={e.name} fixed />
                        {e.protected && <Badge tone="swell">{tr('Protégé')}</Badge>}
                      </span>
                      <span className="truncate text-[length:var(--sl-text-small)] text-muted" title={e.project}><CodeMark code={e.project_code} />{e.project}</span>
                    </span>
                    <span className="flex shrink-0 flex-col items-end">
                      <span className="font-data">{day(e.date, false)}</span>
                      {/* Revue du design (0.1.18, règle 4) : une échéance proche se lit en encre, seul le retard est rouge */}
                      <span className={cn('text-[length:var(--sl-text-small)]', left <= 14 ? 'font-medium text-ink' : 'text-muted')}>
                        {left <= 0 ? "aujourd'hui" : tr('dans {left} j', { left })}
                      </span>
                    </span>
                  </a>
                </li>
              )
            }}
          />
        ) : (
          <p className="m-0 px-5 py-4 text-muted">{tr('Aucune échéance à venir.')}</p>
        )}
      </Card>
    ),
    my_projects: d.my_projects.length > 0 && (
      <Card className={cn(d.watch.length > 0 && 'lg:col-span-2')}>
        <CardHeader title={tr('Mes projets')} count={d.my_projects.length} />
        {mobile ? (
          <FoldList
            items={d.my_projects}
            row={(p) => (
              <li key={p.id} className="border-b border-line last:border-0">
                <a href={projectPath(p.id)} className="flex items-center gap-3 px-5 py-3 text-ink no-underline hover:bg-sunken">
                  <WeatherIcon weather={p.weather} size={18} />
                  <span className="flex min-w-0 flex-1 flex-col">
                    <span className="min-w-0 font-semibold" title={p.name}><CodedName code={p.code} name={p.name} fixed /></span>
                    {p.next_milestone && (
                      <span className="truncate text-[length:var(--sl-text-small)] text-muted">
                        <CodeMark code={p.next_milestone.code} />{p.next_milestone.name} · {day(p.next_milestone.date, false)}
                      </span>
                    )}
                  </span>
                  <span className="flex shrink-0 flex-col items-end font-data">
                    <span>{pct(p.progress)}</span>
                    {p.late_tasks > 0 && <span className="text-[length:var(--sl-text-small)] text-rough">{tr('{late_tasks} en retard', { late_tasks: p.late_tasks })}</span>}
                  </span>
                </a>
              </li>
            )}
          />
        ) : (
        <MyProjectsTable projects={d.my_projects} />
        )}
      </Card>
    ),
    risk_matrix: matrix && <PortfolioRiskMatrix />,
    // Bénéfices des projets clos (rc.12, lot EC) : rien tant qu'aucun projet n'est clos
    benefits: isMember && ['direction', 'pilot', 'manager', 'reader'].includes(d.profile) && (
      // Retour sur investissement (lot RB, rc.21) avec les bénéfices : un seul bloc à placer
      <div className="flex flex-col gap-4">
        <RoiSummaryCard />
        <BenefitsSummaryCard />
      </div>
    ),
    my_load: isMember && <MyLoadCard />,
    team_overload: d.teams && blocks.teamOverload && <TeamOverloadCard teams={d.teams} arbitrate={blocks.arbitrate} monthLabel={(iso) => MONTHS[Number(iso.slice(5, 7)) - 1]} />,
    time_to_validate: isMember && <TimeToValidateCard />,
    team_load: d.teams && blocks.teamLoad && (
      <Card className="lg:col-span-2">
        {/* Deux mesures, deux noms (choix du 15 novembre) : ici la charge demandée aux dates prévues,
            dans l'Arbitrage la charge après arbitrage */}
        <CardHeader
          title={tr('Charge demandée')}
          help={tr('Charge prévue aux dates du plan sur la capacité, six prochains mois, réserve déduite. Au-delà de 100 %, l’Arbitrage dit quoi décaler.')}
          actions={
            <a className={linkButton('secondary', 'sm')} href="#/peak">{tr('Ouvrir l’arbitrage')}</a>
          }
        />
        <div className="px-5 py-4">
          <DataTable
            caption={tr('Charge des équipes par mois')}
            captionHidden
            phone="scroll"
            columns={[
              { key: 'team', header: tr('Équipe'), primary: true, cell: (t: TeamLoad) => t.name },
              ...(d.teams[0]?.months ?? []).map((m, i) => ({
                key: m.month,
                header: <span className="block text-center">{MONTHS[Number(m.month.slice(5, 7)) - 1]}</span>,
                cell: (t: TeamLoad) => {
                  const cell = t.months[i]
                  if (!cell) return null
                  const tone = loadTone(cell.load, cell.capacity ?? 0)
                  const ratio = cell.capacity ? Math.round((cell.load / cell.capacity) * 100) : null
                  return (
                    <div
                      className={cn(
                        'rounded-ui-xs py-1.5 text-center font-data text-[length:var(--sl-text-small)]',
                        tone === 'empty' && 'bg-sunken text-muted',
                        tone === 'calm' && 'bg-calm/14 text-ink',
                        tone === 'swell' && 'bg-swell/16 text-ink',
                        tone === 'rough' && 'bg-rough/16 font-semibold text-ink',
                      )}
                      title={tr('{round} jours sur {round2}', { round: Math.round(cell.load), round2: Math.round(cell.capacity ?? 0) })}
                    >
                      {ratio === null ? '—' : pct(ratio)}
                    </div>
                  )
                },
              })),
            ]}
            rows={d.teams}
            rowKey={(t) => t.id}
            empty={tr('Aucune équipe.')}
          />
        </div>
      </Card>
    ),
  }

  // --- « Le point du jour » (revue du design, 0.1.18, tableau de bord C) ---
  // Pour qui pilote ou conduit des projets : une file classée par urgence, la mer de projets, les
  // six semaines ; le portefeuille et les équipes dans leurs vues. Une carte masquée par
  // « Personnaliser » retire sa source de la file : la composition reste respectée.
  const dayBoard = !['contributor', 'guest', 'vendor'].includes(d.profile)
  const today = localToday()
  const has = (key: CardKey) => order.includes(key)
  const myArbitrations = has('my_arbitrations') ? (arbitrations.data ?? []) : []
  const myWork = has('my_work') && blocks.myWork ? (work.data ?? []) : []
  const myMeetings = has('meetings') ? (meetings.data ?? []) : []
  const myDeadlines = has('deadlines') ? d.deadlines : []
  const feedOf = (work: typeof myWork) => dayFeed({ today, projectHref: projectPath, meetingHref: meetingPath, arbitrations: myArbitrations, watch: has('watch') ? d.watch : [], work, meetings: myMeetings, deadlines: myDeadlines, myProjects: d.my_projects })
  const feed = feedOf(myWork)
  // Au téléphone, les tâches sont déjà dans « À faire » (Ma semaine) et « Toutes mes tâches » :
  // la file repliée ne les redit pas (accueil, point 3 de l'étude design-0.7, 0.7.3) ; sans la
  // liste « Toutes mes tâches » (carte retirée ou masquée), elle les garde
  const phoneFeed = order.includes('my_work') && cards.my_work ? feedOf([]) : feed
  const weeks = sixWeeks(today, [
    ...myArbitrations.map((r) => ({ key: `q${r.id}`, kind: 'arbitration' as const, date: r.due_date, code: r.code, title: plainText(r.question), late: r.late })),
    ...myMeetings.map((m) => ({ key: `s${m.id}`, kind: 'meeting' as const, date: m.scheduled_at.slice(0, 10), code: m.code, title: m.title })),
    ...myDeadlines.filter((e) => e.kind === 'milestone').map((e, i) => ({ key: `e${i}`, kind: 'milestone' as const, date: e.date, code: e.code, title: `${e.name} · ${e.project}`, protected: e.protected })),
  ])
  // Direction et lecteurs voient le portefeuille entier ; un pilote ou un responsable, son périmètre
  const wholePortfolio = d.counts.portfolio !== undefined && d.profile !== 'pilot'
  const split = splitWork(myWork)
  const lateArbitrations = myArbitrations.filter((r) => r.late)
  const soon = (iso: string) => daysBetween(today, iso) >= 0 && daysBetween(today, iso) <= 14
  const nextMilestone = myDeadlines.find((e) => e.kind === 'milestone' && soon(e.date))
  const nextMeeting = myMeetings.map((m) => m.scheduled_at.slice(0, 10)).find(soon)
  // Un élu a sa délégation : la phrase la compte, avec la semaine qu'il lit (week.ts), pas toute la collectivité
  const delegation = mineWeek.data?.kind === 'delegation' && wholePortfolio && mineWeek.data.projects.length > 0 ? mineWeek.data : null
  const lead = dashboardLead({
    portfolio: dayBoard && has('counts') ? delegation ? { total: delegation.projects.length, rough: delegation.weather.rough, protectedRisk: delegation.projects.filter((w) => w.protected_milestone_at_risk).length, scope: true, delegation: true, whole: d.counts.portfolio as number } : { total: wholePortfolio ? (d.counts.portfolio as number) : d.counts.scope, rough: d.counts.rough, protectedRisk: d.counts.protected_risk, scope: !wholePortfolio } : null,
    arbitrations: { count: myArbitrations.length, late: lateArbitrations.length, lateSince: lateArbitrations.map((r) => r.due_date).sort()[0] },
    work: { late: split.todo.filter((w) => w.late).length, chase: split.chase.length },
    nextMilestoneDays: nextMilestone ? daysBetween(today, nextMilestone.date) : null,
    nextMeeting,
  })
  const views: [BoardView, string][] = [['day', tr('Ma journée')]]
  if (order.some((key) => PORTFOLIO_CARDS.includes(key) && cards[key])) views.push(['portfolio', hidden.has('map') ? tr('Mes projets') : tr('Mon portefeuille')]) // taille Équipe : pas de portefeuille (0.2.1, E1)
  if (order.some((key) => TEAM_CARDS.includes(key) && cards[key])) views.push(['teams', tr('Mes équipes')])
  const shownView = views.some(([v]) => v === view) ? view : 'day'

  return (
    <div className="flex flex-col gap-5">
      <ScreenHeader
        title={['contributor', 'guest', 'vendor'].includes(d.profile) ? tr('Mon travail') : tr('Tableau de bord')}
        primary={action.primary}
        primaryIcon={action.primaryIcon}
        secondary={[
          ...action.waiting,
          ...(me ? [{ label: tr('Personnaliser'), onSelect: () => setCustomizing(true), group: 'setting' as const }] : []),
          ...(blocks.mapLink ? [{ label: tr('Voir la carte du portefeuille'), href: '#/carte' }] : []),
        ]}
        inline={2}
      />

      <FeatureSuggestion />
      <DemoPathCard />

      {/* Revue du design (0.1.18, règle 1) : la phrase d'état conclut avant les listes ; elle
          remplace le salut, qui ne disait rien */}
      {/* Direction générale (B2, 0.3.0) : la semaine en une page à la place de la phrase ; les
          autres décideurs gardent la phrase, et ouvrent leur délégation ou leur périmètre (A1) */}
      {generalWeek ? (
        <WeekBoard w={generalWeek} sector={sector} onPrepare={(dec) => {
          const item = myArbitrations.find((r) => r.id === dec.id)
          if (item) setAnswering(item)
          return Boolean(item)
        }} />
      ) : (
        <div className="flex flex-col gap-2">
          <p className="sl-lead">
            {/* Le libellé n'est pas lu sur un paragraphe (aria-prohibited-attr) : texte réservé aux lecteurs d'écran, le reste est visuel */}
            <span className="sr-only">{leadText(lead)}</span>
            {lead.map((part, i) => (
              <span key={i} aria-hidden="true" className={part.tone ? LEAD_TONE[part.tone] : undefined}>
                {i ? ' ' : ''}
                {part.text}
              </span>
            ))}
          </p>
          <PerimeterNote perimeter={perimeter} />
        </div>
      )}

      {dayBoard && views.length > 1 && <Segmented label={tr('Vue du tableau de bord')} value={shownView} options={views} onChange={setView} className="self-start" />}

      {dayBoard && shownView === 'day' && (
        <div className="sl-split sl-blocs">
          <div className="flex min-w-0 flex-col gap-6">
            {order.includes('onboarding') && cards.onboarding}
            {/* Téléphone (0.3.1, C2) : « Ma semaine » en trois gestes d'abord, la file complète repliée dessous */}
            <MobileWeek week={mineWeek.data} arbitrations={myArbitrations} todo={split.todo} onDecide={setAnswering} />
            <div className="lg:hidden">
              <BoardFold title={tr('Tout ce qui est à traiter')} count={phoneFeed.length || undefined}>
                <DayFeed items={phoneFeed} today={today} onDecide={setAnswering} onOpenWork={(w) => openHashParam('tache', w.id)} onPortfolio={() => setView('portfolio')} onNews={(p) => news.mutate(p)} />
              </BoardFold>
            </div>
            <BoardSection className="max-lg:hidden" title={tr('À traiter')} count={feed.length || undefined} aside={<span className="flex items-center gap-3"><span className="text-[length:var(--sl-text-min)] text-muted">{tr('en retard, puis les quinze prochains jours')}</span>{order.includes('my_work') && cards.my_work && (work.data ?? []).some(pickable) && <Button variant="ghost" onClick={() => openFold('pli-mes-taches')}>{tr('Mettre à jour mes tâches')}</Button>}</span>}>
              <div className="pt-2">
                <DayFeed items={feed} today={today} onDecide={setAnswering} onOpenWork={(w) => openHashParam('tache', w.id)} onPortfolio={() => setView('portfolio')} onNews={(p) => news.mutate(p)} />
              </div>
            </BoardSection>
            {/* Le détail reste à portée, replié : tout mon travail, toutes les échéances, ma semaine */}
            <div className="flex flex-col border-b border-line">
            {order.includes('my_work') && cards.my_work && <BoardFold id={'pli-mes-taches'} title={tr('Toutes mes tâches')} count={work.data?.length}>{cards.my_work}</BoardFold>}
            {order.includes('deadlines') && d.deadlines.length > 0 && <BoardFold title={tr('Toutes les échéances')} count={d.deadlines.length}>{cards.deadlines}</BoardFold>}
            {order.includes('meetings') && cards.meetings && <BoardFold title={tr('Mes prochaines séances')} count={meetings.data?.length}>{cards.meetings}</BoardFold>}
            {order.includes('my_week') && cards.my_week && <BoardFold title={tr('Ma semaine, temps passés')}>{cards.my_week}</BoardFold>}
            </div>
          </div>
          <div className="flex min-w-0 flex-col gap-8">
            {order.includes('counts') && (wholePortfolio ? blocks.mapLink && <SeaGrid /> : <SeaGrid mine={d.my_projects} />)}
            <SixWeeksRibbon data={weeks} />
            {order.includes('team_load') && d.teams && blocks.teamLoad && <TeamOverload teams={d.teams} monthLabel={(iso) => MONTHS[Number(iso.slice(5, 7)) - 1]} />}
          </div>
        </div>
      )}
      {/* Accueil unique (0.1.18) : la synthèse de l'ancienne Vue d'ensemble ouvre « Mon portefeuille » */}
      {dayBoard && shownView === 'portfolio' && blocks.mapLink && <PortfolioOverview part="groups" />}
      {dayBoard && shownView !== 'day' && (
        <div className="sl-blocs grid min-w-0 gap-x-10 gap-y-8 lg:grid-flow-row-dense lg:grid-cols-2 [&>*]:min-w-0 lg:[&>*:last-child:nth-child(odd)]:col-span-2">
          {order
            .filter((key) => (shownView === 'portfolio' ? PORTFOLIO_CARDS : TEAM_CARDS).includes(key) && cards[key])
            .map((key) => (
              <Fragment key={key}>{cards[key]}</Fragment>
            ))}
        </div>
      )}
      {dayBoard && shownView === 'portfolio' && blocks.mapLink && <PortfolioOverview part="timeline" />}

      {/* Qui ne voit que son travail (contributeur, invité, prestataire) garde ses cartes, dans l'ordre
          des questions (rc.14) ; une carte seule en fin de rangée prend toute la largeur */}
      {!dayBoard && (['summary', 'waiting', 'worrying', 'scope'] as const).map((q) => {
        const shown = grouped[q].filter((key) => cards[key])
        if (!shown.length) return null
        const grid = (
          <div className="sl-blocs grid min-w-0 gap-5 lg:grid-flow-row-dense lg:grid-cols-2 [&>*]:min-w-0 lg:[&>*:last-child:nth-child(odd)]:col-span-2">
            {shown.map((key) => (
              <Fragment key={key}>{cards[key]}</Fragment>
            ))}
          </div>
        )
        return q === 'summary' ? (
          <Fragment key={q}>{grid}</Fragment>
        ) : (
          <QuestionGroup key={q} screen="tableau-de-bord" question={q}>
            {grid}
          </QuestionGroup>
        )
      })}
      {order.length === 0 && (
        <p className="m-0 text-muted">{tr('Toutes les cartes sont masquées : « Personnaliser » les réaffiche.')}</p>
      )}
      {answering && <AnswerDialog r={answering} onClose={() => setAnswering(null)} />}
      {me && <DashboardCustomize open={customizing} onClose={() => setCustomizing(false)} eligible={eligible} layout={layout.data} />}
    </div>
  )
}


function Counts({ d }: { d: Dashboard }) {
  // Au téléphone (rc.8) : une seule rangée de quatre, libellés courts, la liste remonte
  // Règle unique (D-22, #302) : le chiffre du portefeuille est celui de la liste et de la Vue
  // d'ensemble ; un pilote voit son périmètre, avec le total du portefeuille à côté
  const c = d.counts
  const first =
    c.portfolio === undefined
      ? { label: tr('Mes projets'), short: tr('Mes projets'), value: c.scope }
      : d.profile === 'pilot'
        ? { label: tr('Projets de votre périmètre'), short: tr('Périmètre'), value: c.scope, aside: tr('sur {n} en cours au portefeuille ; projets confidentiels non comptés ici', { n: c.portfolio }) }
        : { label: tr('Projets en cours'), short: tr('En cours'), value: c.portfolio, aside: asideText(c) }
  const items: { label: string; short: string; value: number; tone: string; weather?: 'rough' | 'swell'; workshop?: boolean; aside?: string; href?: string }[] = [
    { ...first, tone: 'text-ink' },
    { label: weatherLabel.rough, short: weatherLabel.rough, value: d.counts.rough, tone: 'text-rough', weather: 'rough' as const, href: '#/?meteo=rough' },
    { label: weatherLabel.swell, short: weatherLabel.swell, value: d.counts.swell, tone: 'text-swell', weather: 'swell' as const, href: '#/?meteo=swell' },
    { label: tr('Projets à dates protégées menacées'), short: tr('Dates menacées'), value: d.counts.protected_risk, tone: 'text-rough', workshop: true, href: '#/?menace=1' },
  ]
  return (
    <Metrics label={tr('Résumé')}>
      {items.map((i) => (
        <Metric
          key={i.label}
          label={i.label}
          short={i.short}
          href={i.value && i.href ? i.href : undefined}
          hrefTitle={tr('Voir ces projets dans la liste')}
          value={<span className={i.value ? i.tone : 'text-muted'}>{i.value}</span>}
          note={
            i.workshop && i.value > 0 ? (
              <span className="max-lg:hidden">
                <WorkshopLink
                  label={tr('Atelier de décision')}
                  context={{
                    from: 'tableau',
                    indicator: 'protected',
                    lens: null,
                    then: [],
                    path: [],
                    observed: localToday(),
                    ids: d.protected_risk_ids ?? [],
                  }}
                />
              </span>
            ) : i.aside ? (
              <span className="max-lg:hidden">{i.aside}</span>
            ) : undefined
          }
        />
      ))}
    </Metrics>
  )
}

// --- Mon travail ---

const kindLabel = { task: tr('Tâche'), story: tr('Story'), subtask: tr('Sous-tâche'), action: tr('Action'), risk: tr('Action de risque') } as const
const storyStatus: Record<string, string> = { todo: tr('à faire'), doing: tr('en cours'), done: 'finie' }

/** Anneau d'avancement d'une ligne de tâche au téléphone (lot DC, P1.2). */
function ProgressRing({ value }: { value: number }) {
  const r = 15
  const c = 2 * Math.PI * r
  return (
    <span className="relative flex size-11 shrink-0 items-center justify-center" aria-label={tr('{value} % réalisé', { value })}>
      <svg aria-hidden="true" viewBox="0 0 36 36" className="absolute inset-0 size-full -rotate-90">
        <circle cx="18" cy="18" r={r} fill="none" stroke="var(--sl-sunken)" strokeWidth="3.5" />
        <circle cx="18" cy="18" r={r} fill="none" stroke="var(--sl-accent)" strokeWidth="3.5" strokeLinecap="round" strokeDasharray={`${(c * value) / 100} ${c}`} />
      </svg>
      <span className="font-data text-[length:var(--sl-text-min)] text-muted">{value}</span>
    </span>
  )
}

/** Filtre par étiquette en pastilles au téléphone (lot DC, P1.1) : un appui pour filtrer. */
/**
 * Étiquettes au téléphone : seulement celles que portent mes éléments (retour du 1er novembre :
 * toutes celles de l'organisation faisaient une rangée de boutons sans rapport avec la liste).
 */
function LabelPills({ value, onChange, used }: { value: string; onChange: (v: string) => void; used: Set<string> }) {
  const q = useQuery(labelsQuery)
  const labels = (q.data?.labels ?? []).filter((l) => used.has(l.id))
  if (!labels.length) return null
  return (
    <div role="group" aria-label={tr('Filtrer par étiquette')} className="flex items-center gap-2 overflow-x-auto border-t border-line px-4 py-2">
      <span className="shrink-0 text-[length:var(--sl-text-min)] font-semibold tracking-wide text-muted uppercase">{tr('Étiquettes')}</span>
      <ToggleButton pressed={!value} onPressedChange={() => onChange('')} className="h-control px-4">{tr('Toutes')}</ToggleButton>
      {labels.map((l) => (
        <ToggleButton key={l.id} pressed={value === l.id} onPressedChange={() => onChange(value === l.id ? '' : l.id)} className="h-control px-4">
          {l.name}
        </ToggleButton>
      ))}
    </div>
  )
}

function groupOf(item: WorkItem, today: string): 'late' | 'week' | 'month' | 'later' | 'none' {
  if (item.late) return 'late'
  if (!item.due) return 'none'
  const days = daysBetween(today, item.due)
  const toSunday = 7 - (new Date(`${today}T00:00:00`).getDay() || 7)
  if (days <= toSunday) return 'week'
  if (days <= 28) return 'month'
  return 'later'
}

const GROUPS = [
  ['late', tr('En retard')],
  ['week', tr('Cette semaine')],
  ['month', tr('Dans les quatre semaines')],
  ['later', tr('Plus tard')],
  ['none', tr('Sans échéance')],
] as const

/** Ce qui m'est confié, tous projets confondus : tâches, stories et actions, jamais mélangées. */
function MyWork({ items }: { items: WorkItem[] }) {
  // « Y aller » d'un premier pas depuis un autre écran (retour du 05/12) : « ?carte=my_work »
  useEffect(() => {
    if (hashParam('carte') === 'my_work') scrollToCard('my_work')
  }, [])
  const today = localToday()
  const me = useMe().data
  const hidden = useHidden(me)
  // Fiche de tâche dans l'adresse (audit U02) : Retour la ferme, un lien la rouvre
  const sheetId = useHashParam('tache')
  const qc = useQueryClient()
  const done = useMutation({
    mutationFn: (a: WorkItem) => api.actions.patch(a.id, { done: true }),
    onSuccess: (_, a) => {
      qc.invalidateQueries({ queryKey: ['me', 'work'] })
      qc.invalidateQueries({ queryKey: ['actions'] })
      notifyWithUndo(tr('Faite : {title}', { title: a.title }), () => api.actions.patch(a.id, { done: false }).then(() => qc.invalidateQueries({ queryKey: ['me', 'work'] })))
    },
    onError: (e: Error) => toast.error(e.message),
  })
  // Filtre par étiquette (lot CR) : les actions d'instance n'en portent pas
  const [labelFilter, setLabelFilter] = useState('')
  const shown = labelFilter ? items.filter((i) => i.labels?.includes(labelFilter)) : items
  // D-23 B (#305) : « À faire », par échéance ; puis « À suivre », confié à l'équipe, en lecture
  // N16 : « À relancer », les tâches en retard de mes projets confiées à d'autres, à part
  const { todo, chase, follow } = splitWork(shown)
  const sections = follow.length + chase.length > 0
  const groups = GROUPS.map(([key, label]) => ({ key, label, rows: todo.filter((i) => groupOf(i, today) === key) })).filter((g) => g.rows.length)
  const mobile = useMobile()
  // Une tâche terminée quitte la liste : sa fiche reste ouverte avec ce qu'on en savait
  const seen = useRef(new Map<string, WorkItem>())
  for (const i of items) seen.current.set(i.id, i)
  const sheetItem = sheetId ? seen.current.get(sheetId) : undefined
  const sheet = sheetItem ? { task: { id: sheetItem.id, code: sheetItem.code, name: sheetItem.title, projectId: sheetItem.project_id, project: sheetItem.project, progress: sheetItem.progress ?? 0, start: sheetItem.start, end: sheetItem.due, via: sheetItem.via, kind: sheetItem.kind } as SheetTask, canUpdate: sheetItem.can_update } : null
  // Droits d'édition de la tâche, comme depuis le Planning (audit 0.1.18, chef de projet A3)
  const sheetPlan = useQuery({ queryKey: ['plan', sheetItem?.project_id], queryFn: () => api.plan.get(sheetItem!.project_id!), enabled: Boolean(sheetItem?.project_id) })
  // Une action en retard d'un projet que l'on dirige (0.6.1) s'ouvre par son lien : seule une tâche a une fiche à volet
  const open = (i: WorkItem) => (i.kind === 'task' ? openHashParam('tache', i.id) : void (window.location.hash = i.link.replace(/^#/, '')))
  // Gestes de balayage (lot DJ, MG) : mêmes appels que les boutons, et « Annuler » par l'API
  const projects = useQuery({ queryKey: ['projects'], queryFn: api.projects, enabled: mobile })
  const canReschedule = (projectId: string) => {
    const find = (list: Project[]): Project | undefined => {
      for (const p of list) {
        if (p.id === projectId) return p
        const c = find(p.children)
        if (c) return c
      }
      return undefined
    }
    return Boolean(find(projects.data ?? [])?.access.can_edit)
  }
  const workApi: WorkApi = {
    patchAction: (id, body) => api.actions.patch(id, body),
    setProgress: (projectId, id, progress) => api.plan.apply(projectId, { updates: [{ id, progress }], add_dependencies: [], remove_dependencies: [], label: tr('Avancement') }),
  }
  const refresh = (projectId: string) => {
    qc.invalidateQueries({ queryKey: ['me', 'work'] })
    qc.invalidateQueries({ queryKey: ['actions'] })
    qc.invalidateQueries({ queryKey: ['plan', projectId] })
    qc.invalidateQueries({ queryKey: ['project', projectId] })
  }
  const withUndo = (message: string, i: WorkItem, run: () => Promise<() => Promise<unknown>>) =>
    run().then(
      (undo) => {
        refresh(i.project_id)
        notifyWithUndo(message, () => void undo().then(() => refresh(i.project_id), (e: Error) => toast.error(e.message)))
      },
      (e: Error) => toast.error(e.message),
    )
  const complete = (i: WorkItem) => withUndo(tr('{title} : {percent}', { title: i.title, percent: percentText(100) }), i, () => performWork(workApi, i, 'complete'))
  const [reporting, setReporting] = useState<WorkItem | null>(null)
  const report = (i: WorkItem, due: string) => {
    setReporting(null)
    withUndo(tr('Reportée au {day} : {title}', { day: day(due, false), title: i.title }), i, () => performReport(workApi, i, due))
  }
  const dates = reportDates(today)
  const { selecting, selectToggle, pickBox, pick, bar } = useWorkSelection(shown, labelFilter)
  const gesturesOf = (i: WorkItem) => workGestures(i, canReschedule(i.project_id))
  const go = (hash: string) => {
    window.location.hash = hash.replace(/^#/, '')
  }
  // Menu commun (appui long, et bouton « … » toujours visible) : ouvrir, projet, échanges, gestes
  const menuOf = (i: WorkItem): Action[] => {
    const g = gesturesOf(i)
    const out: Action[] = [
      { label: tr('Ouvrir'), onSelect: () => (i.kind === 'task' ? open(i) : go(i.link)) },
      { label: tr('Voir le projet'), onSelect: () => go(projectPath(i.project_id)) },
    ]
    // À relancer (N16) : la fiche s'ouvre sur ses échanges, où le message prévient la personne
    if (i.via === CHASE_VIA && i.kind === 'task') out.unshift({ label: i.owner ? tr('Écrire à {owner}', { owner: i.owner }) : tr('Écrire'), onSelect: () => open(i) })
    // Un prestataire n'a pas les échanges du projet (onglet masqué)
    if (i.via !== 'votre entreprise') out.push({ label: tr('Échanges du projet'), onSelect: () => go(`${projectPath(i.project_id)}?onglet=echanges`) })
    if (g.right || g.left) out.push('separator')
    if (g.right === 'done') out.push({ label: tr('Marquer faite'), onSelect: () => done.mutate(i) })
    if (g.right === 'complete') out.push({ label: tr('Passer à 100 %'), onSelect: () => complete(i) })
    if (g.left === 'report') out.push({ label: tr('Reporter…'), onSelect: () => setReporting(i) })
    return out
  }
  // Téléphone et tablette (lot DC, P1.2) : toute la ligne ouvre la fiche, titre sur deux lignes au
  // plus, projet et échéance dessous, anneau d'avancement à droite ; la case d'une action fait 44 px.
  // Lot DJ : balayer à droite « Fait » ou « 100 % », à gauche « Reporter » ; appui long : le menu
  const touchRow = (i: WorkItem) => {
    const g = gesturesOf(i)
    const menu = menuOf(i)
    const meta = (
      <>
        <CodedName code={i.code} name={i.title} lines={2} className="font-semibold text-ink" />
        <span className="flex min-w-0 flex-wrap items-center gap-x-1.5 text-[length:var(--sl-text-min)] text-muted">
          <span className="truncate" title={i.project}><CodeMark code={i.project_code} />{i.project}</span>
          {i.due && <span className={cn('font-data', i.late && 'font-semibold text-rough')}>· {i.late ? tr('échue ') : ''}{day(i.due, false)}</span>}
          {i.kind !== 'task' && <span>· {kindLabel[i.kind]}</span>}
          {isChase(i) && i.owner && <span>· {tr('confiée à {owner}', { owner: i.owner })}</span>}
        </span>
      </>
    )
    const check = <IconCheck size={20} aria-hidden="true" />
    return (
      <SwipeRow
        key={`${i.kind}-${i.id}`}
        className="border-b border-line last:border-0"
        data-work-row
        data-pick-row={selecting && pickable(i) ? '' : undefined}
        menu={menu}
        right={
          selecting ? null : g.right === 'done'
            ? { label: gestureLabel.done, tone: 'calm', icon: check, onCommit: () => done.mutate(i) }
            : g.right === 'complete'
              ? { label: gestureLabel.complete, tone: 'calm', icon: check, onCommit: () => complete(i) }
              : null
        }
        left={!selecting && g.left === 'report' ? { label: gestureLabel.report, tone: 'swell', icon: <IconClock size={20} aria-hidden="true" />, onCommit: () => setReporting(i) } : null}
      >
        <div className="flex min-h-14 items-stretch">
          {selecting && pickBox(i)}
          {i.kind === 'action' && !selecting && (
            <label className="flex w-12 shrink-0 items-center justify-center">
              <input type="checkbox" aria-label={tr('Marquer faite : {title}', { title: i.title })} disabled={done.isPending} onChange={() => done.mutate(i)} />
            </label>
          )}
          {i.kind === 'task' ? (
            <button type="button" tabIndex={selecting && pickable(i) ? -1 : undefined} onClick={() => (selecting && pickable(i) ? pick(i) : open(i))} className="flex min-w-0 flex-1 items-center gap-3 bg-transparent py-2 pl-4 text-left">
              <span className="flex min-w-0 flex-1 flex-col gap-0.5">{meta}</span>
              <ProgressRing value={i.progress ?? 0} />
            </button>
          ) : (
            <a href={i.link} className={cn('flex min-w-0 flex-1 flex-col justify-center gap-0.5 py-2 no-underline', i.kind !== 'action' && 'pl-4')}>
              {meta}
            </a>
          )}
          <ActionsButton actions={menu} label={tr('Actions : {title}', { title: i.title })} className="mr-1 self-center" />
        </div>
      </SwipeRow>
    )
  }
  const row = (i: WorkItem) => mobile ? touchRow(i) : (
    <li key={`${i.kind}-${i.id}`} data-pick-row={selecting && pickable(i) ? '' : undefined} className="flex items-center gap-3 border-b border-line px-5 py-2.5 last:border-0">
      {selecting ? pickBox(i) : i.kind === 'action' ? (
        <input type="checkbox" aria-label={tr('Marquer faite : {title}', { title: i.title })} className="h-5 w-5 shrink-0" disabled={done.isPending} onChange={() => done.mutate(i)} />
      ) : (
        <span aria-hidden="true" className="w-5 shrink-0" />
      )}
      <span className="flex min-w-0 flex-1 flex-col">
        {i.kind === 'task' ? (
          <button
            type="button"
            className="truncate text-left font-semibold text-ink hover:text-accent"
            onClick={() => open(i)}
          >
            <CodedName code={i.code} name={i.title} fixed />
          </button>
        ) : (
          <a href={i.link} className="truncate font-semibold text-ink no-underline hover:text-accent">
            <CodedName code={i.code} name={i.title} fixed />
          </a>
        )}
        <span className="flex min-w-0 flex-wrap items-center gap-1 text-[length:var(--sl-text-small)] text-muted">
          <LabelChips ids={i.labels} />
          <Badge>{kindLabel[i.kind]}</Badge> <CodeMark code={i.project_code} />{i.project} · {i.kind === 'story' ? `${i.via}, ${storyStatus[i.status ?? ''] ?? i.status}` : i.kind === 'subtask' ? tr('dans « {via} »', { via: i.via }) : i.kind === 'risk' ? tr('risque « {via} »', { via: i.via }) : i.via === 'vous' ? tr('à vous') : i.via === 'votre projet' || i.via === 'action de votre projet' ? (i.owner ? tr('votre projet, confiée à {owner}', { owner: i.owner }) : tr('votre projet')) : i.via === 'votre entreprise' ? tr('confiée à votre entreprise') : tr('équipe {via}', { via: i.via })}
        </span>
      </span>
      {i.kind === 'task' && (
        <span className="hidden w-24 shrink-0 items-center gap-2 sm:flex" aria-label={tr('{progress} % réalisé', { progress: i.progress })}>
          <span className="h-1.5 flex-1 overflow-hidden rounded-full bg-sunken">
            <span className="block h-full rounded-full bg-accent" style={{ width: `${i.progress ?? 0}%` }} />
          </span>
          <span className="font-data text-[length:var(--sl-text-small)] text-muted">{i.progress === null ? '—' : pct(i.progress)}</span>
        </span>
      )}
      {i.via === CHASE_VIA && i.kind === 'task' && (
        <Button variant="secondary" size="sm" className="shrink-0" onClick={() => open(i)} aria-label={i.owner ? tr('Écrire à {owner}', { owner: i.owner }) : tr('Écrire')}>
          {tr('Écrire')}
        </Button>
      )}
      {i.due && <span className={cn('w-20 shrink-0 text-right font-data text-[length:var(--sl-text-small)]', i.late ? 'font-semibold text-rough' : 'text-muted')}>{day(i.due, false)}</span>}
    </li>
  )
  return (
    <Card id="carte-my_work" tabIndex={-1} className="lg:col-span-2 scroll-mt-4">
      <CardHeader
        title={tr('Mon travail')}
        count={items.length}
        actions={<span className="flex items-center gap-2">{selectToggle}{!mobile && <LabelFilter value={labelFilter} onChange={setLabelFilter} />}</span>}
      />
      {mobile && <LabelPills value={labelFilter} onChange={setLabelFilter} used={new Set(items.flatMap((i) => i.labels ?? []))} />}
      {labelFilter && groups.length === 0 && !sections && <p className="m-0 border-t border-line px-5 py-3 text-muted">{tr('Rien avec cette étiquette.')}</p>}
      {sections && (
        <p data-work-group="todo" className="m-0 border-t border-line px-5 pt-3 pb-0.5 font-semibold text-ink first:border-t-0">
          {tr('À faire')} <span className="font-normal text-muted">({todo.length})</span>
        </p>
      )}
      {sections && todo.length === 0 && <p className="m-0 px-5 pb-2 text-muted">{tr('Rien à faire avancer pour l’instant.')}</p>}
      {groups.map((g) =>
        g.key === 'later' || g.key === 'none' ? (
          <details key={g.key} data-pick-fold={g.rows.some(pickable) ? '' : undefined} className="border-t border-line">
            <summary className="cursor-pointer px-5 py-2 text-[length:var(--sl-text-min)] font-semibold tracking-wide text-muted uppercase">
              {g.label} ({g.rows.length})
            </summary>
            <ul className="m-0 list-none p-0">{g.rows.map(row)}</ul>
          </details>
        ) : (
          <div key={g.key} className="border-t border-line first:border-t-0">
            <p className={cn('m-0 px-5 pt-2.5 pb-1 text-[length:var(--sl-text-min)] font-semibold tracking-wide uppercase', g.key === 'late' ? 'text-rough' : 'text-muted')}>
              {g.label} ({g.rows.length})
            </p>
            <FoldList items={g.rows} row={row} unfolded={selecting && g.rows.some(pickable)} />
          </div>
        ),
      )}
      {chase.length > 0 && (
        <section data-work-group="chase" aria-labelledby="travail-a-relancer" className="border-t border-line-strong">
          <p id="travail-a-relancer" className="m-0 px-5 pt-3 pb-1 font-semibold text-ink">
            {tr('À relancer')} <span className="font-normal text-muted">({chase.length}) · {tr('en retard dans vos projets, confié à d’autres')}</span>
          </p>
          <FoldList items={chase} row={row} unfolded={selecting && chase.some(pickable)} />
        </section>
      )}
      {follow.length > 0 && (
        <section data-work-group="follow" aria-labelledby="travail-a-suivre" className="border-t border-line-strong">
          <p id="travail-a-suivre" className="m-0 px-5 pt-3 pb-1 font-semibold text-ink">
            {tr('À suivre')} <span className="font-normal text-muted">({follow.length}) · {tr('confié à votre équipe, en lecture')}</span>
            {!hidden.has('teams') && (
              <a href="#/equipes" className="ml-2 font-normal">
                {tr('Tout le travail de l’équipe')}
              </a>
            )}
          </p>
          <FoldList items={follow} row={row} />
        </section>
      )}
      {bar}
      {/* Charge personnelle : réservée aux membres, sans appel refusé pour les autres (R6, 0.2.1) */}
      {me?.is_member && <MyLoadStrip compact={hidden.has('teams')} />}
      <TaskSheet task={sheet?.task ?? null} canUpdate={Boolean(sheet?.canUpdate)} canEdit={Boolean(sheetPlan.data?.access.can_edit)} onClose={() => closeHashParam('tache')} />
      {mobile && (
        <FormShell variant="center" open={reporting !== null} onClose={() => setReporting(null)} title={tr('Reporter')} description={reporting?.title} dirty={false}>
          {reporting && (
            <div className="flex flex-col gap-2">
              <Button variant="secondary" className="justify-between" onClick={() => report(reporting, dates.tomorrow)}>
                <span>{tr('Demain')}</span>
                <span className="font-data text-muted">{day(dates.tomorrow, false)}</span>
              </Button>
              <Button variant="secondary" className="justify-between" onClick={() => report(reporting, dates.monday)}>
                <span>{tr('Lundi prochain')}</span>
                <span className="font-data text-muted">{day(dates.monday, false)}</span>
              </Button>
            </div>
          )}
        </FormShell>
      )}
    </Card>
  )
}
