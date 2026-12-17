/**
 * Équipes (0.1.8, étude docs/etudes/equipes.md) : la liste des équipes, puis la fiche d'une équipe
 * avec son travail et des outils d'analyse simples (regrouper, filtrer, totaux, un graphique,
 * export Excel), ses membres, leurs absences et les projets portés.
 *
 * Le serveur décide de tout ce qui est montré : les noms des personnes (membres seulement), la
 * gestion (responsable, administrateur), l'export nominatif (responsable). Totaux et graphique
 * restent à l'échelle de l'équipe : un groupe par personne n'affiche ni compteur ni total.
 */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState, type ReactNode } from 'react'

import { api, type TeamAbsence, type TeamDetail, type TeamTask } from '../../api'
import { Chip, DemandMatrix, UnitBars } from '../../components/TeamDemand'
import { PeopleLoad } from './PeopleLoad'
import { PeopleWeeks } from './PeopleWeeks'
import { TeamFigures } from './TeamFigures'
import { AbsenceImportDialog } from './AbsenceImport'
import { DEFAULT_WEEKS, overloadLead } from '../../lib/weekLoad'
import { WeatherIcon } from '../../components/WeatherIcon'
import { Badge } from '../../components/ui/Badge'
import { Button } from '../../components/ui/Button'
import { Card, CardHeader } from '../../components/ui/Card'
import { Combobox } from '../../components/ui/Combobox'
import { DayInput } from '../../components/ui/DayInput'
import { Metric, Metrics } from '../../components/ui/Metrics'
import { ToggleButton } from '../../components/ui/ToggleButton'
import { EmptyState } from '../../components/ui/EmptyState'
import { QueryState } from '../../components/ui/QueryState'
import { ScreenHeader } from '../../components/ui/ScreenHeader'
import { Loading } from '../../components/ui/Skeleton'
import { askConfirm } from '../../components/ui/confirm'
import { notifyWithUndo, toast } from '../../components/ui/toast'
import { useHashTick } from '../../components/SideNav'
import { cn } from '../../lib/cn'
import { download } from '../../lib/download'
import { day, decimal, localToday, pct as asPercent } from '../../lib/format'
import { lang, locale, tr } from '../../lib/i18n'
import { loadTone } from '../../lib/peak'
import { loadPercent, teamsLead } from '../../lib/teamsLead'
import { hashParam, projectPath, teamPath } from '../../lib/router'
import { useMe } from '../../lib/session'
import { pro } from '../../lib/extensions'
import { shownLink, useHidden } from '../../lib/modules'

const tone = { empty: 'text-muted', calm: 'text-calm', swell: 'text-swell', rough: 'text-rough' } as const
const bar = { empty: 'bg-line-strong', calm: 'bg-calm', swell: 'bg-swell', rough: 'bg-rough' } as const

const percent = (load: number | null, capacity: number | null) => (load !== null && capacity ? asPercent(Math.round((load / capacity) * 100)) : '—')

/** Liste des équipes : la plus chargée d'abord ; une seule équipe ouvre directement sa fiche.
 * Onglet « Par personne » (0.4.2) : la charge de chacun, tous projets confondus. */
export function TeamsPage() {
  useHashTick()
  const people = hashParam('vue') === 'personnes'
  const hidden = useHidden(useMe().data)
  const teams = useQuery({ queryKey: ['teams'], queryFn: api.teams.list })
  if (people) return <TeamsShell people>{<PeopleWeeks />}</TeamsShell>
  if (!teams.data)
    return (
      <TeamsShell>
        <QueryState query={teams} fallback={tr('Les équipes ne se sont pas chargées.')}>
          {() => null}
        </QueryState>
      </TeamsShell>
    )
  const rows = teams.data
  if (rows.length === 1 && rows[0].is_member && !window.location.hash.includes('liste')) {
    window.location.replace(teamPath(rows[0].id))
    return <Loading />
  }
  // La plus chargée d'abord ; une équipe sans capacité connue passe à la fin
  const ranked = [...rows].sort((a, b) => (loadPercent(b) ?? -1) - (loadPercent(a) ?? -1))
  return (
    <TeamsShell>
      {rows.length === 0 ? (
        <EmptyState>{tr('Vous n’êtes membre d’aucune équipe. L’administrateur compose les équipes dans Réglages › Référentiels.')}</EmptyState>
      ) : (
        <>
          {/* Revue du design (0.1.18) : le verdict en une phrase, puis une ligne par équipe, la plus chargée d'abord */}
          <p className="sl-lead">
            {teamsLead(rows).map((part, i) => (
              <span key={i} className={part.tone === 'rough' ? 'text-rough' : undefined}>
                {i ? ' ' : ''}
                {part.text}
              </span>
            ))}
          </p>
          <ul className="m-0 flex list-none flex-col border-b border-line p-0">
            {ranked.map((t) => {
              const load = t.load !== null && t.capacity !== null ? loadTone(t.load, t.capacity) : 'empty'
              const pct = loadPercent(t)
              return (
                <li key={t.id}>
                  <a href={teamPath(t.id)} className="grid items-center gap-x-6 gap-y-1.5 border-t border-line py-3 text-ink no-underline hover:bg-sunken/60 lg:grid-cols-[minmax(0,1fr)_minmax(12rem,22rem)_7rem_9rem_6rem]">
                    <span className="flex min-w-0 flex-col">
                      <span className="font-semibold">{t.name}</span>
                      {t.org_unit && <span className="text-[length:var(--sl-text-small)] text-muted">{t.org_unit}</span>}
                    </span>
                    {/* La barre s'arrête à 150 % ; le trait marque la capacité (100 %) */}
                    <span className="flex items-center gap-3">
                      <span aria-hidden="true" className="relative h-2 min-w-0 flex-1 rounded-full bg-sunken">
                        <span className={cn('absolute inset-y-0 left-0 rounded-full', bar[load])} style={{ width: `${Math.min(100, ((pct ?? 0) / 150) * 100)}%` }} />
                        <span className="absolute -inset-y-1 left-2/3 w-px bg-ink" />
                      </span>
                      <span className="w-[8.5rem] shrink-0 whitespace-nowrap">
                        <strong className={cn('font-data', tone[load])}>{percent(t.load, t.capacity)}</strong> <span className="text-muted">{tr('de charge')}</span>
                      </span>
                    </span>
                    <span className="whitespace-nowrap">
                      <strong className={cn('font-data', t.late ? 'text-rough' : '')}>{t.late}</strong> <span className="text-muted">{tr('en retard')}</span>
                    </span>
                    <span className="whitespace-nowrap">
                      <strong className="font-data">{t.due_soon}</strong> <span className="text-muted">{tr('sous 4 semaines')}</span>
                    </span>
                    <span className="whitespace-nowrap text-muted lg:text-right">{t.members > 1 || (t.members === 0 && lang() === 'en') ? tr('{n} membres', { n: t.members }) : tr('{n} membre', { n: t.members })}</span>
                  </a>
                </li>
              )
            })}
          </ul>
          <p className="m-0 text-[length:var(--sl-text-small)] text-muted">{tr('Charge du mois en cours ; le trait marque la capacité de l’équipe.')}</p>
        </>
      )}
      {rows.length > 0 && !hidden.has('peak') && <OverloadAlert />}
      {rows.length > 0 && <DemandMatrix />}
      {rows.length > 0 && !hidden.has('peak') && <TeamFigures />}
    </TeamsShell>
  )
}

/** Gabarit de la page, onglets « Équipes » et « Par personne » (0.4.2) */
function TeamsShell({ people = false, children }: { people?: boolean; children: ReactNode }) {
  // Import des absences (0.4.3, Pro) : l'administration, quand le module est montré
  const me = useMe().data
  const hiddenModules = useHidden(me)
  const importer = Boolean(me?.is_admin) && !hiddenModules.has('absence_import')
  const [importing, setImporting] = useState(false)
  const tab = (active: boolean) => cn('rounded-[calc(var(--sl-radius-sm)-3px)] px-3 py-1.5 whitespace-nowrap no-underline pointer-coarse:min-h-11', active ? 'bg-surface font-semibold text-ink' : 'text-muted hover:text-ink')
  return (
    // Revue du design (0.1.18) : même gabarit que les autres écrans (la page débordait à gauche et à droite)
    <div className="flex flex-col gap-gutter">
      <ScreenHeader title={tr('Équipes')} secondary={importer ? [{ label: tr('Importer des absences'), onSelect: () => setImporting(true), group: 'setting' }] : undefined} inline={1} />
      {importer && <AbsenceImportDialog open={importing} onClose={() => setImporting(false)} />}
      <nav aria-label={tr('Vues des équipes')} className="inline-flex max-w-full gap-0.5 self-start rounded-ui-sm bg-sunken p-[3px]">
        <a href="#/equipes?liste" className={tab(!people)} aria-current={people ? undefined : 'page'}>
          {tr('Équipes')}
        </a>
        <a href="#/equipes?vue=personnes" className={tab(people)} aria-current={people ? 'page' : undefined}>
          {tr('Par personne')}
        </a>
      </nav>
      {children}
    </div>
  )
}

/** Alerte de surcharge (0.4.2) : au-delà du seuil de l'organisation, un lien vers la liste */
function OverloadAlert() {
  const load = useQuery({ queryKey: ['load-people', DEFAULT_WEEKS, ''], queryFn: () => api.load.people(DEFAULT_WEEKS) })
  const data = load.data
  if (!data) return null
  const lead = overloadLead(data.people, data.threshold, DEFAULT_WEEKS)
  if (lead.tone !== 'rough') return null
  return (
    <p className="m-0 flex flex-wrap items-center gap-x-3 gap-y-1 rounded-ui border border-rough/40 bg-rough/10 px-4 py-2.5">
      <span className="text-rough">{lead.text}</span>
      <a href="#/equipes?vue=personnes">{tr('Voir la charge par personne')}</a>
    </p>
  )
}

type Group = 'echeance' | 'personne' | 'projet'
type Filter = 'retard' | 'bientot' | null

/** Change un paramètre de l'adresse sans quitter la fiche (gardé dans les favoris). */
function setParam(name: string, value: string | null) {
  const [path, query] = window.location.hash.split('?')
  const params = new URLSearchParams(query ?? '')
  if (value === null) params.delete(name)
  else params.set(name, value)
  const next = params.toString()
  window.history.replaceState(null, '', `${path}${next ? `?${next}` : ''}`)
  window.dispatchEvent(new Event('setline-subview'))
}

function inWeeks(iso: string, weeks: number) {
  const limit = new Date(localToday())
  limit.setDate(limit.getDate() + weeks * 7)
  return iso <= limit.toISOString().slice(0, 10)
}

function bucket(t: TeamTask): string {
  if (t.late) return tr('En retard')
  if (inWeeks(t.due, 1)) return tr('Cette semaine')
  if (inWeeks(t.due, 4)) return tr('Sous 4 semaines')
  return tr('Plus tard')
}

function groups(tasks: TeamTask[], by: Group): [string, TeamTask[]][] {
  const out = new Map<string, TeamTask[]>()
  const key = (t: TeamTask) => (by === 'projet' ? t.project : by === 'personne' ? t.person ?? tr('Confié à l’équipe') : bucket(t))
  for (const t of tasks) out.set(key(t), [...(out.get(key(t)) ?? []), t])
  const entries = [...out.entries()]
  if (by === 'echeance') {
    const order = [tr('En retard'), tr('Cette semaine'), tr('Sous 4 semaines'), tr('Plus tard')]
    return entries.sort((a, b) => order.indexOf(a[0]) - order.indexOf(b[0]))
  }
  // Par personne : ordre alphabétique, jamais « le plus en retard » ; l'équipe à la fin
  const team = tr('Confié à l’équipe')
  return entries.sort((a, b) => (a[0] === team ? 1 : b[0] === team ? -1 : a[0].localeCompare(b[0], 'fr')))
}

export function TeamPage({ id }: { id: string }) {
  useHashTick()
  const team = useQuery({ queryKey: ['team', id], queryFn: () => api.teams.get(id) })
  return (
    <QueryState query={team} fallback={tr('L’équipe ne s’est pas chargée.')}>
      {(data) => <TeamView team={data} />}
    </QueryState>
  )
}

function TeamView({ team }: { team: TeamDetail }) {
  const asked = hashParam('groupe') as Group | null
  const by: Group = asked === 'personne' && !team.can_see_people ? 'echeance' : asked ?? 'echeance'
  const hidden = useHidden(useMe().data)
  const filter = (hashParam('filtre') as Filter) ?? null
  const project = hashParam('projet')
  const shown = team.tasks.filter((t) => (filter === 'retard' ? t.late : filter === 'bientot' ? !t.late && inWeeks(t.due, 4) : true) && (!project || t.project_id === project))
  const late = shown.filter((t) => t.late).length
  const soon = shown.filter((t) => !t.late && inWeeks(t.due, 4)).length
  const remaining = shown.reduce((s, t) => s + (t.remaining ?? 0), 0)
  const projects = [...new Map(team.tasks.map((t) => [t.project_id, t.project])).entries()].sort((a, b) => a[1].localeCompare(b[1], 'fr'))
  const month = team.months[0]

  const exportXlsx = async () => {
    const params = new URLSearchParams()
    if (filter === 'retard') params.set('late', 'true')
    if (filter === 'bientot') params.set('weeks', '4')
    if (project) params.set('project', project)
    const query = params.toString()
    try {
      download(await api.teams.xlsx(team.id, query ? `?${query}` : ''), `equipe-${team.name.toLowerCase().replace(/[^a-z0-9]+/g, '-')}.xlsx`)
    } catch (e) {
      toast.error((e as Error).message)
    }
  }
  const groupLabel: Record<Group, string> = { echeance: tr('Échéance'), personne: tr('Personne'), projet: tr('Projet') }
  const choices: Group[] = team.can_see_people ? ['echeance', 'personne', 'projet'] : ['echeance', 'projet']

  return (
    <div className="flex flex-col gap-gutter">
      {/* Le retour vers la liste est dans la barre (fil d'Ariane, 0.7.2) ; la phrase garde le service et la capacité */}
      <ScreenHeader
        title={team.name}
        note={[team.org_unit, month ? tr('capacité nette du mois : {n} jours', { n: decimal(month.capacity) }) : null].filter(Boolean).join(' · ') || undefined}
        secondary={[
          ...choices.map((g) => ({ label: tr('Regrouper par {x}', { x: groupLabel[g].toLowerCase() }), onSelect: () => setParam('groupe', g === 'echeance' ? null : g), disabled: by === g })),
          { label: tr('Exporter (Excel)'), onSelect: exportXlsx, group: 'export' as const },
          { label: tr('Charge par personne'), href: '#/equipes?vue=personnes' },
          ...(team.can_arbitrate && !hidden.has('peak') ? [{ label: tr('Ouvrir l’arbitrage'), href: '#/peak' }] : []),
        ]}
      />

      <Metrics label={tr('Travail de l’équipe')}>
        <Total label={tr('tâches ouvertes')} value={shown.length} on={!filter} onClick={() => setParam('filtre', null)} />
        <Total label={tr('en retard')} value={late} on={filter === 'retard'} tone={late ? 'rough' : undefined} onClick={() => setParam('filtre', filter === 'retard' ? null : 'retard')} />
        <Total label={tr('sous 4 semaines')} value={soon} on={filter === 'bientot'} onClick={() => setParam('filtre', filter === 'bientot' ? null : 'bientot')} />
        {remaining > 0 && <Metric label={tr('reste à faire (jours)')} short={tr('reste (jours)')} value={<span className="font-data">{Math.round(remaining)}</span>} />}
        {!!team.time_half_days && <Metric label={tr('temps saisis sur 4 semaines (j)')} short={tr('saisis (j)')} value={<span className="font-data">{(team.time_half_days / 2).toLocaleString(locale())}</span>} />}
      </Metrics>

      <div className="flex gap-2 overflow-x-auto pb-1 [scrollbar-width:none]" role="group" aria-label={tr('Filtrer par projet')}>
        <Chip on={!project} onClick={() => setParam('projet', null)}>
          {tr('Tous les projets')}
        </Chip>
        {projects.map(([pid, name]) => (
          <Chip key={pid} on={project === pid} onClick={() => setParam('projet', project === pid ? null : pid)}>
            {name}
          </Chip>
        ))}
      </div>

      <Card>
        <CardHeader title={tr('Travail')} count={shown.length} subtitle={tr('Regroupé par {x}', { x: groupLabel[by].toLowerCase() })} mobileSubtitle />
        {shown.length === 0 ? (
          <p className="m-0 px-5 py-4 text-muted">{tr('Rien d’ouvert avec ces filtres.')}</p>
        ) : (
          groups(shown, by).map(([name, items]) => (
            <details key={name} open={!(by === 'echeance' && name === tr('Plus tard') && items.length > 5)} className="border-b border-line last:border-b-0">
              <summary className="cursor-pointer px-5 py-2 font-semibold text-ink">
                {name}
                {by !== 'personne' && <span className="ml-2 font-data font-normal text-muted">{items.length}</span>}
              </summary>
              <ul className="m-0 list-none p-0">
                {items.map((t) => (
                  <li key={t.id} className="border-t border-line px-5 py-2.5">
                    <a href={shownLink(t.link, hidden) ?? undefined} className="flex flex-col gap-0.5 text-ink no-underline hover:underline">
                      <span className="font-medium">{t.title}</span>
                      <span className="text-muted">
                        {by !== 'projet' && `${t.project} · `}
                        <span className={cn(t.late && 'font-semibold text-rough')}>{day(t.due, false)}</span>
                        {` · ${asPercent(t.progress)}`}
                        {by !== 'personne' && team.can_see_people && ` · ${t.person ?? tr('Confié à l’équipe')}`}
                      </span>
                    </a>
                  </li>
                ))}
              </ul>
            </details>
          ))
        )}
      </Card>

      <LoadChart team={team} />
      <PeopleLoad team={team} />

      {/* L'analyse d'abord, la gestion (membres, absences) en dernier */}
      <div className="grid gap-gutter lg:grid-cols-2">
        <Card>
          <CardHeader title={tr('Projets portés')} count={team.projects.length} />
          <ul className="m-0 list-none p-0">
            {team.projects.map((p) => (
              <li key={p.id} className="border-t border-line px-5 py-2.5 first:border-t-0">
                <a href={projectPath(p.id)} className="flex items-center gap-2 text-ink no-underline hover:underline">
                  <WeatherIcon weather={p.weather} size={16} />
                  {p.name}
                </a>
              </li>
            ))}
          </ul>
        </Card>
        <Members team={team} />
      </div>
    </div>
  )
}

function Total({ label, value, on, tone: t, onClick }: { label: string; value: number; on: boolean; tone?: 'rough'; onClick: () => void }) {
  return (
    <Metric
      label={label}
      value={
        <ToggleButton variant="tile" pressed={on} onPressedChange={() => onClick()} className={cn('sl-hit font-data underline-offset-4', on && 'underline', t === 'rough' && 'text-rough')}>
          {value}
        </ToggleButton>
      }
    />
  )
}

/** Un graphique, trois lectures (charge, directions, terminées), en barres horizontales : tient au téléphone comme à l'ordinateur. */
function LoadChart({ team }: { team: TeamDetail }) {
  const [view, setView] = useState<'charge' | 'termine' | 'direction'>('charge')
  const monthLabel = (iso: string) => new Date(`${iso}T12:00:00`).toLocaleDateString(locale(), { month: 'short', year: '2-digit' })
  const maxLoad = Math.max(1, ...team.months.map((m) => Math.max(m.load, m.capacity)))
  const maxDone = Math.max(1, ...team.weeks.map((w) => w.count))
  return (
    <Card>
      <CardHeader
        title={view === 'charge' ? tr('Charge et capacité') : view === 'direction' ? tr('Qui sollicite l’équipe') : tr('Terminées par semaine')}
        subtitle={view === 'charge' ? tr('Charge planifiée par l’arbitrage, sur tous les projets, y compris ceux que vous ne lisez pas ; le trait marque la capacité nette.') : view === 'direction' ? tr('Jours/homme prévus sur les 6 prochains mois (plan d’arbitrage), par direction qui porte le projet ; projets que vous pouvez lire.') : tr('Tâches de l’équipe passées à 100 %, sur 12 semaines.')}
        mobileSubtitle
        actions={
          <div className="flex gap-1" role="group" aria-label={tr('Lecture du graphique')}>
            <Chip on={view === 'charge'} onClick={() => setView('charge')}>
              {tr('Charge')}
            </Chip>
            <Chip on={view === 'direction'} onClick={() => setView('direction')}>
              {tr('Par direction')}
            </Chip>
            <Chip on={view === 'termine'} onClick={() => setView('termine')}>
              {tr('Tâches terminées')}
            </Chip>
          </div>
        }
      />
      <ul className="m-0 flex list-none flex-col gap-2 px-5 py-4">
        {view === 'direction' ? (
          <UnitBars teamId={team.id} />
        ) : view === 'charge'
          ? team.months.map((m) => {
              const t = loadTone(m.load, m.capacity)
              return (
                <li key={m.month} className="grid grid-cols-[4.5rem_1fr_5.5rem] items-center gap-3">
                  <span className="text-muted">{monthLabel(m.month)}</span>
                  <span className="relative h-3 rounded-full bg-sunken">
                    <span className={cn('absolute inset-y-0 left-0 rounded-full', bar[t])} style={{ width: `${(m.load / maxLoad) * 100}%` }} />
                    <span aria-hidden className="absolute -inset-y-1 w-0.5 bg-ink" style={{ left: `${(m.capacity / maxLoad) * 100}%` }} />
                  </span>
                  <span className={cn('text-right font-data', tone[t])}>
                    {Math.round(m.load)} / {Math.round(m.capacity)}
                  </span>
                </li>
              )
            })
          : team.weeks.map((w) => (
              <li key={w.week} className="grid grid-cols-[4.5rem_1fr_2.5rem] items-center gap-3">
                <span className="text-muted">{day(w.week, false)}</span>
                <span className="relative h-3 rounded-full bg-sunken">
                  <span className="absolute inset-y-0 left-0 rounded-full bg-accent" style={{ width: `${(w.count / maxDone) * 100}%` }} />
                </span>
                <span className="text-right font-data">{w.count}</span>
              </li>
            ))}
      </ul>
    </Card>
  )
}

function Members({ team }: { team: TeamDetail }) {
  const qc = useQueryClient()
  // Suppléance (0.6.1, Pro) : sous chaque absence, quand le module est montré
  const hiddenHere = useHidden(useMe().data)
  const deputyOn = Boolean(pro.DeputyPicker) && !hiddenHere.has('deputy')
  const refresh = () => {
    qc.invalidateQueries({ queryKey: ['team', team.id] })
    qc.invalidateQueries({ queryKey: ['teams'] })
    qc.invalidateQueries({ queryKey: ['team-demand'] })
  }
  const fail = (e: Error) => toast.error(e.message)
  const [adding, setAdding] = useState('')
  const candidates = useQuery({ queryKey: ['team-candidates', team.id], queryFn: () => api.teams.candidates(team.id), enabled: team.can_manage })
  const add = useMutation({ mutationFn: (userId: string) => api.teams.addMember(team.id, userId), onSuccess: () => (setAdding(''), refresh(), qc.invalidateQueries({ queryKey: ['team-candidates', team.id] })), onError: fail })
  // Retirer un accès (B-39) : la confirmation nomme la personne, puis « Annuler » la remet, avec sa
  // responsabilité et sa part d'allocation (0.7.2)
  type Member = TeamDetail['members'][number]
  const remove = useMutation({
    mutationFn: (m: Member) => api.teams.removeMember(team.id, m.user_id),
    onSuccess: (_, m) => {
      refresh()
      notifyWithUndo(tr('{name} a été retiré(e) de l’équipe.', { name: m.name }), () =>
        void api.teams
          .addMember(team.id, m.user_id)
          .then(() => (m.lead ? api.teams.setLead(team.id, m.user_id, true) : undefined))
          .then(() => (team.can_set_allocation && m.allocation_pct != null ? api.teams.setAllocation(team.id, m.user_id, m.allocation_pct) : undefined))
          .then(refresh, fail),
      )
    },
    onError: fail,
  })
  const lead = useMutation({ mutationFn: ({ userId, on }: { userId: string; on: boolean }) => api.teams.setLead(team.id, userId, on), onSuccess: refresh, onError: fail })
  const [absence, setAbsence] = useState({ user_id: '', start_date: '', end_date: '', half_day: false })
  const addAbsence = useMutation({
    mutationFn: () => api.teams.addAbsence({ ...absence, user_id: absence.user_id || null, end_date: absence.half_day ? absence.start_date : absence.end_date || absence.start_date }),
    onSuccess: () => (setAbsence({ user_id: '', start_date: '', end_date: '', half_day: false }), refresh(), toast.success(tr('Absence enregistrée'))),
    onError: fail,
  })
  const removeAbsence = useMutation({
    mutationFn: (a: TeamAbsence) => api.teams.removeAbsence(a.id),
    onSuccess: (_, a) => {
      refresh()
      // La remise crée une absence neuve : une suppléance posée sur l'ancienne ne la suit pas
      const withDeputy = deputyOn && a.end_date >= localToday()
      notifyWithUndo(withDeputy ? tr('Absence de {name} retirée ; « Annuler » la remet, sans sa suppléance.', { name: a.name }) : tr('Absence de {name} retirée.', { name: a.name }), () =>
        void api.teams.addAbsence({ user_id: a.user_id, start_date: a.start_date, end_date: a.end_date, half_day: a.half_day }).then(refresh, fail),
      )
    },
    onError: fail,
  })
  const field = 'min-h-[var(--sl-control-h)] rounded-ui-sm border border-line bg-surface px-2 text-ink'
  // Un administrateur hors de l'équipe ne déclare pas d'absence pour lui-même ici
  const me = useMe().data
  const member = team.members.some((m) => m.user_id === me?.user.id)
  return (
    <Card>
      <CardHeader title={tr('Membres')} count={team.members.length} />
      <ul className="m-0 list-none p-0">
        {team.members.map((m) => (
          <li key={m.user_id} className="flex flex-wrap items-center justify-between gap-2 border-t border-line px-5 py-2 first:border-t-0">
            <span className="flex items-center gap-2">
              {m.name}
              {m.lead && <Badge tone="accent">{tr('Responsable')}</Badge>}
            </span>
            <span className="flex gap-1">
              {team.can_set_lead && (
                <Button variant="ghost" size="sm" onClick={() => lead.mutate({ userId: m.user_id, on: !m.lead })}>
                  {m.lead ? tr('Retirer la responsabilité') : tr('Nommer responsable')}
                </Button>
              )}
              {team.can_manage && (!m.lead || team.can_set_lead) && (
                <Button variant="ghost" size="sm" aria-label={tr('Retirer {name} de l’équipe', { name: m.name })} onClick={async () => {
                    const ok = await askConfirm(
                      tr('Retirer {name} de l’équipe ?', { name: m.name }),
                      tr('{name} ne verra plus le travail de l’équipe {team} ni les tâches qui lui sont confiées dans Mon travail. Ses tâches restent dans les projets.', { name: m.name, team: team.name }),
                      tr('Retirer'),
                    )
                    if (ok) remove.mutate(m)
                  }}>
                  {tr('Retirer')}
                </Button>
              )}
            </span>
          </li>
        ))}
      </ul>
      {team.can_manage && (
        <form
          className="flex flex-wrap items-end gap-2 border-t border-line px-5 py-3"
          onSubmit={(e) => {
            e.preventDefault()
            if (adding) add.mutate(adding)
          }}
        >
          <div className="flex min-w-0 flex-1 flex-col gap-1">
            <span className="text-muted">{tr('Ajouter une personne')}</span>
            <Combobox aria-label={tr('Ajouter une personne')} placeholder={tr('Choisir…')} value={adding} onChange={setAdding} options={(candidates.data?.people ?? []).map((p) => ({ id: p.user_id, label: p.name }))} recentKey="person" />
          </div>
          <Button type="submit" disabled={!adding || add.isPending}>
            {tr('Ajouter')}
          </Button>
        </form>
      )}
      <div className="border-t border-line px-5 py-3">
        <h3 className="m-0 mb-2 text-[length:var(--sl-card-title)] font-display-style">{tr('Absences à venir')}</h3>
        {team.absences.length === 0 ? (
          <p className="m-0 text-muted">{team.can_manage ? tr('Aucune absence déclarée.') : tr('Aucune absence déclarée pour vous.')}</p>
        ) : (
          <ul className="m-0 list-none p-0">
            {team.absences.map((a) => (
              <li key={a.id} className="flex flex-wrap items-center justify-between gap-2 py-1">
                <span>
                  {a.name} · {a.start_date === a.end_date ? day(a.start_date) : `${day(a.start_date, false)} → ${day(a.end_date)}`}
                  {a.half_day && ` · ${tr('demi-journée')}`}
                </span>
                {deputyOn && pro.DeputyPicker && a.end_date >= localToday() && <pro.DeputyPicker absenceId={a.id} owner={a.name} />}
                <Button variant="ghost" size="sm" onClick={async () => {
                    const ok = await askConfirm(tr('Retirer l’absence de {name} ?', { name: a.name }), tr('La capacité de l’équipe sera recalculée sans elle.'), tr('Retirer'))
                    if (ok) removeAbsence.mutate(a)
                  }}>
                  {tr('Retirer')}
                </Button>
              </li>
            ))}
          </ul>
        )}
        <form
          className="mt-3 flex flex-wrap items-end gap-2"
          onSubmit={(e) => {
            e.preventDefault()
            if (absence.start_date) addAbsence.mutate()
          }}
        >
          {team.can_manage && (
            <label className="flex flex-col gap-1">
              <span className="text-muted">{tr('Personne')}</span>
              <select className={field} required={!member} value={absence.user_id} onChange={(e) => setAbsence({ ...absence, user_id: e.target.value })}>
                <option value="">{member ? tr('Moi') : tr('Choisir…')}</option>
                {team.members.map((m) => (
                  <option key={m.user_id} value={m.user_id}>
                    {m.name}
                  </option>
                ))}
              </select>
            </label>
          )}
          <label className="flex flex-col gap-1">
            <span className="text-muted">{tr('Du')}</span>
            <DayInput required className={field} value={absence.start_date} onChange={(e) => setAbsence({ ...absence, start_date: e.target.value })} />
          </label>
          {!absence.half_day && (
            <label className="flex flex-col gap-1">
              <span className="text-muted">{tr('Au')}</span>
              <DayInput className={field} min={absence.start_date} value={absence.end_date} onChange={(e) => setAbsence({ ...absence, end_date: e.target.value })} />
            </label>
          )}
          <label className="flex min-h-[var(--sl-control-h)] items-center gap-2">
            <input type="checkbox" checked={absence.half_day} onChange={(e) => setAbsence({ ...absence, half_day: e.target.checked })} />
            {tr('Demi-journée')}
          </label>
          <Button type="submit" disabled={!absence.start_date || addAbsence.isPending}>
            {tr('Déclarer l’absence')}
          </Button>
        </form>
        <p className="m-0 mt-2 text-muted">{tr('Une absence ne porte aucun motif ; elle réduit la capacité de l’équipe dans Arbitrage.')}</p>
      </div>
    </Card>
  )
}
