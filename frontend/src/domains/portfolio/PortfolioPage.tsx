import { useQuery } from '@tanstack/react-query'
import { Fragment, Suspense, useEffect, useState } from 'react'

import { api, type Meta, type Project, type ViewConfig, type Weather } from '../../api'
import { AddRow } from '../../components/ui/AddRow'
import { Button } from '../../components/ui/Button'
import { Card, CardHeader } from '../../components/ui/Card'
import { Checkbox, Select } from '../../components/ui/Field'
import { Segmented } from '../../components/ui/Tabs'
import { ToggleButton } from '../../components/ui/ToggleButton'
import { WeatherBadge, WeatherIcon, WeatherTrend, weatherLabel, weatherMeaning } from '../../components/WeatherIcon'
import { cn } from '../../lib/cn'
import { day, euros, localToday, pct } from '../../lib/format'
import { expectedProgress } from '../../lib/expected'
import { DEFAULT_SORT, nextSort, sortProjects, weatherSeverity, type Sort } from '../../lib/portfolioSort'
import { Initials } from '../../components/ui/Initials'
import {
  childrenInFilter,
  consolidatedWeather,
  filterProjects,
  filtersChildren,
  fiscalYear,
  hasProtectedRisk,
  isFiltered,
  leaves,
  projectCount,
  totalBudget,
  weightedProgress,
  type PortfolioFilter,
} from '../../lib/portfolio'
import { visibilityLabel, visibilityMeaning } from '../../lib/access'
import { hashParam, projectPath } from '../../lib/router'
import { QueryState } from '../../components/ui/QueryState'
import { ScreenHeader } from '../../components/ui/ScreenHeader'
import { BulkImportDialog } from '../../components/BulkImport'
import { Metric, Metrics } from '../../components/ui/Metrics'
import { useHidden } from '../../lib/modules'
import { useMe } from '../../lib/session'
import { EmptyState } from '../../components/ui/EmptyState'
import { closeHashParam, openHashParam, useHashParam } from '../../lib/sheetParam'
import { ProjectPeek } from './ProjectPeek'
import { PerimeterNote, usePerimeter } from './WeekViews'
import { EntityIcon } from '../../components/Marks'
import { ActionsButton, RowMenu, type Action } from '../../components/ui/ContextMenu'
import { viewHref, viewLabel } from '../../lib/places'
import { copyLink, useFavorite } from '../../lib/useFavorite'
import { ByDevice } from '../../components/ui/ByDevice'
import { useMobile } from '../../lib/breakpoint'
import { Places } from '../../components/SideNav'
import { PriorityMatrix } from './PriorityMatrix'
import { ViewGrid, ViewsBar } from './ViewsBar'
import { DEFAULT_COLUMNS, isDefaultColumns } from '../../lib/viewColumns'
import { pro } from '../../lib/extensions'
import { exportProjects } from './exportProjects'
import { methodName } from '../../lib/method'
import { labelColon, tr } from '../../lib/i18n'
import { asideText } from '../../lib/portfolioCount'
import { Badge } from '../../components/ui/Badge'
import { CodedName, CodeMark } from '../../components/ui/CodeMark'
import { coded } from '../../lib/codes'
import { download } from '../../lib/download'
import { fileName, stem } from '../../lib/exports'
import { toast } from '../../components/ui/toast'
import { RankOrPick, useProjectSelection } from './ProjectSelection'

const weatherText: Record<Weather, string> = { calm: 'text-calm', swell: 'text-swell', rough: 'text-rough' }
const weatherFill: Record<Weather, string> = { calm: 'bg-calm', swell: 'bg-swell', rough: 'bg-rough' }

/**
 * Ruban météo du portefeuille (0.1.7, D-32) : la part de chaque état de la mer, d'un coup d'œil ;
 * il se remplit à l'arrivée. Les chiffres au-dessus filtrent ; le ruban montre la météo choisie.
 * Un projet confidentiel masqué compte dans « en cours » sans montrer sa météo (D-22) : il a son
 * segment neutre et le ruban le dit, pour que la somme tombe juste, au téléphone aussi.
 */
function WeatherRibbon({ counts, masked = 0, chosen }: { counts: Record<Weather, number>; masked?: number; chosen?: Weather }) {
  const total = counts.calm + counts.swell + counts.rough
  if (!total) return null
  return (
    <div className="flex flex-col gap-1.5">
      <div aria-hidden="true" data-weather-ribbon className="sl-weather-ribbon flex h-1.5 gap-[3px]">
        {(['calm', 'swell', 'rough'] as Weather[])
          .filter((w) => counts[w] > 0)
          .map((w) => (
            <span key={w} style={{ flexGrow: counts[w] }} className={cn('basis-0 rounded-full transition-opacity duration-200', weatherFill[w], chosen && chosen !== w && 'opacity-25')} />
          ))}
        {masked > 0 && <span style={{ flexGrow: masked }} className={cn('basis-0 rounded-full bg-line-strong transition-opacity duration-200', chosen && 'opacity-25')} />}
      </div>
      {masked > 0 && (
        <p className="m-0 text-[length:var(--sl-metric-label)] text-muted">
          {tr(masked > 1 ? '{n} projets confidentiels, sans météo affichée' : '{n} projet confidentiel, sans météo affichée', { n: masked })}
        </p>
      )}
    </div>
  )
}

// Un pictogramme par météo (la vague porte le risque, pas seulement la couleur)
const weatherOptions = [
  ['all', tr('Toutes')],
  ['calm', tr('Calme'), <WeatherIcon key="calm" weather="calm" size={14} />],
  ['swell', tr('Houle'), <WeatherIcon key="swell" weather="swell" size={14} />],
  ['rough', tr('Grosse mer'), <WeatherIcon key="rough" weather="rough" size={14} />],
] as const

// Téléphone : une carte par projet (rang, nom, puis météo, avancement et budget sur une ligne) ;
// à partir de 768 px, le tableau à cinq colonnes (audit du 28 octobre, UI-004)
// Revue du design (0.1.18, règle 5) : sur grand écran, une ligne par projet et une colonne par
// propriété (responsable, direction, thème) au lieu d'une chaîne à points sous le nom
const COLUMNS = 'lg:grid-cols-[40px_minmax(0,2.4fr)_150px_170px_110px] xl:grid-cols-[40px_minmax(16rem,2.4fr)_minmax(0,1.1fr)_minmax(0,1.1fr)_minmax(0,0.9fr)_132px_150px_100px]'
const grid = `grid grid-cols-[28px_minmax(0,1fr)] items-start lg:items-center gap-x-3 gap-y-1.5 px-4 ${COLUMNS} lg:gap-4 lg:px-5`
/** Cellule d'une propriété, présente seulement sur grand écran */
const wide = 'hidden min-w-0 truncate xl:block'
/** Météo, avancement et budget : sous le nom sur téléphone, en colonnes au-delà */
const facts = 'col-start-2 flex flex-wrap items-center gap-x-4 gap-y-1 lg:contents'

/**
 * Projet confidentiel vu d'au-dessus (cahier des charges, 8 bis ; #301) : le pilote voit combien,
 * jamais quoi. Ni nom, ni lien, ni météo, ni avancement ; son budget s'affiche et compte.
 */
function MaskedRow({ project, child = false }: { project: Project; child?: boolean }) {
  return (
    <div className={cn(grid, 'min-h-row border-t border-line py-2 text-muted', child && 'bg-sunken/60')}>
      <div className="font-data">{child ? '' : project.rank}</div>
      <div className={cn('flex min-w-0 flex-col gap-0.5', child && 'pl-4')}>
        <span className="flex items-center gap-1.5 font-semibold">
          <LockIcon />{' '}{tr('Projet confidentiel')}</span>
        <span className="text-[length:var(--sl-text-small)]">{tr('Visible par son équipe seulement ; le budget est compté dans les totaux')}</span>
      </div>
      <div aria-hidden="true" className={wide} />
      <div aria-hidden="true" className={wide} />
      <div aria-hidden="true" className={wide} />
      <div className={facts}>
        <div aria-hidden="true" className="max-lg:hidden">—</div>
        <div aria-hidden="true" className="max-lg:hidden">—</div>
        <div className="font-data lg:text-right">
          <span className="sr-only">{tr('Budget')}</span>
          {euros(totalBudget(project))}
        </div>
      </div>
    </div>
  )
}

export function LockIcon({ size = 14 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 16 16" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="1.6">
      <rect x="3" y="7" width="10" height="7" rx="1.5" />
      <path d="M5.5 7V5a2.5 2.5 0 0 1 5 0v2" />
    </svg>
  )
}

/** Actions d'une ligne de projet (lot CP) : clic droit, appui long ou « … ». */
function useProjectActions(project: Project): Action[] {
  const fav = useFavorite(project.id, 'synthese', tr('Synthèse · {name}', { name: project.name }))
  const program = project.children.length > 0
  const go = (hash: string) => () => {
    window.location.hash = hash
  }
  return [
    { heading: project.name },
    // Aperçu (revue du design, 0.1.18) : l'état du projet dans un volet, sans quitter la liste
    { label: tr('Aperçu'), onSelect: () => openHashParam('apercu', project.id) },
    { label: tr('Ouvrir la fiche'), onSelect: go(projectPath(project.id)) },
    ...(!program
      ? [
          { label: viewLabel('planning', project.method), onSelect: go(viewHref(project.id, 'planning', project.method)) },
          { label: tr('Travail · {viewLabel}', { viewLabel: viewLabel('travail', project.method) }), onSelect: go(viewHref(project.id, 'travail', project.method)) },
        ]
      : []),
    { label: tr('Échanges et documents'), onSelect: go(viewHref(project.id, 'echanges', project.method)) },
    'separator',
    { label: fav.on ? tr('Retirer des favoris') : tr('Ajouter aux favoris'), onSelect: fav.toggle, disabled: !fav.ready },
    { label: tr('Copier le lien'), onSelect: () => copyLink(projectPath(project.id)) },
  ]
}

function ProjectRow({ project, child = false, filter = {} }: { project: Project; child?: boolean; filter?: PortfolioFilter }) {
  // Filtre de météo ou de dates menacées : les sous-projets en cause sont montrés d'emblée (audit
  // 0.1.18, DSI A4), eux seuls ; les autres sur demande (retour du 08/12, 0.9.5)
  const [open, setOpen] = useState(filtersChildren(filter))
  const [all, setAll] = useState(false)
  // Le lien « Voir la suite » disparaît au clic : le focus passe au premier sous-projet révélé
  const [reveal, setReveal] = useState<string | null>(null)
  useEffect(() => {
    if (reveal) document.querySelector<HTMLElement>(`[data-row="${reveal}"] a`)?.focus()
  }, [reveal])
  const actions = useProjectActions(project)
  if (project.masked) return <MaskedRow project={project} child={child} />
  const progress = weightedProgress(project)
  const expected = project.status === 'active' ? expectedProgress(project.start_date, project.end_date, localToday()) : null
  const primary = project.themes.find((t) => t.is_primary)
  const shownChildren = all ? project.children : childrenInFilter(project, filter)
  const others = project.children.length - shownChildren.length
  const more = others > 1 ? tr('Voir la suite : {n} autres', { n: others }) : tr('Voir la suite : 1 autre')

  return (
    <Fragment>
      <RowMenu actions={actions}>
      <div
        data-row={project.id}
        className={cn(grid, 'relative min-h-row cursor-pointer border-t border-line py-2 hover:bg-sunken/40', child && 'bg-sunken/60')}
        // Un clic sur la ligne, hors de ses liens et boutons, ouvre l'aperçu ; le nom ouvre la fiche
        onClick={(e) => {
          if ((e.target as HTMLElement).closest('a, button, input, select, label, [role="menu"], [role="menuitem"]')) return
          openHashParam('apercu', project.id)
        }}
      >
        <div className="font-data text-muted"><RankOrPick project={project} child={child} /></div>
        <div className={cn('flex min-w-0 flex-col gap-0.5', child && 'pl-4')}>
          <span className="flex min-w-0 items-center gap-1.5">
            <a href={projectPath(project.id)} className="flex min-w-0 items-center gap-1.5 font-semibold text-ink no-underline hover:text-accent hover:underline max-lg:pr-9">
              <EntityIcon name={project.icon} className="text-muted" /><CodeMark code={project.code} fixed className="font-normal" />
              <span className="truncate max-lg:line-clamp-2 max-lg:whitespace-normal" title={project.name}>{project.name}</span>
              {project.status === 'draft' && <Badge tone="swell">{tr('En préparation')}</Badge>}
              {project.visibility !== 'open' && (
                <span role="img" className="shrink-0 text-muted" title={visibilityMeaning[project.visibility]} aria-label={visibilityLabel[project.visibility]}>
                  <LockIcon size={12} />
                </span>
              )}
            </a>
            {/* Grand écran : les actions au bout du nom, la ligne reste seule */}
            <ActionsButton actions={actions} label={tr('Actions sur {name}', { name: project.name })} className="max-xl:hidden" />
          </span>
          <span className="flex items-center gap-1 text-[length:var(--sl-text-small)] text-muted xl:hidden">
            <ActionsButton actions={actions} label={tr('Actions sur {name}', { name: project.name })} className="order-last max-lg:absolute max-lg:top-1 max-lg:right-0" />
            {project.manager && (
              <span className="flex shrink-0 items-center gap-1.5 pr-1.5 text-ink max-lg:hidden">
                <Initials name={project.manager} size={20} />
                <span className="max-lg:hidden">{project.manager}</span>
                <span aria-hidden="true" className="text-muted max-lg:hidden">·</span>
              </span>
            )}
            <span className="truncate max-lg:hidden">
            {[child ? null : project.portfolio?.org_unit?.name, project.type_name, primary?.name, methodName(project.method)]
              .filter(Boolean)
              .join(' · ')}
              </span>
          </span>
          {project.children.length > 0 && (
            <button type="button" aria-expanded={open} onClick={() => setOpen(!open)} className="w-fit p-0 text-left text-accent hover:underline">{project.children.length === 1 ? (open ? tr('Masquer le sous-projet') : tr('Afficher le sous-projet')) : tr('{v} les {length} sous-projets', { v: open ? tr('Masquer') : tr('Afficher'), length: project.children.length })}</button>
          )}
          {project.children_total != null && (
            <span className="text-[length:var(--sl-text-min)] text-muted">
              {tr('chiffres partiels : vous lisez {n} sous-projet{s} sur {total}', { n: project.children.length, s: project.children.length > 1 ? 's' : '', total: project.children_total })}
            </span>
          )}
        </div>
        <div className={wide}>
          {project.manager && (
            <span className="flex min-w-0 items-center gap-1.5">
              <Initials name={project.manager} size={20} />
              <span className="truncate" title={project.manager}>{project.manager}</span>
            </span>
          )}
        </div>
        <div className={cn(wide, 'text-muted')} title={project.portfolio?.org_unit?.name ?? undefined}>{child ? '' : project.portfolio?.org_unit?.name}</div>
        <div className={cn(wide, 'text-muted')} title={primary?.name}>{primary?.name}</div>
        <div className={facts}>
        <div className="flex items-center gap-1.5">
          <WeatherBadge weather={consolidatedWeather(project)} />
          <WeatherTrend trend={project.weather_trend} />
          {hasProtectedRisk(project) && (
            <span role="img" title={tr('Date protégée menacée')} aria-label={tr('Date protégée menacée')} className="h-2.5 w-2.5 rotate-45 bg-rough" />
          )}
        </div>
        <div className="flex items-center gap-2">
          <div className="sl-progress relative h-1.5 w-20 rounded-full bg-sunken max-lg:hidden lg:w-auto lg:flex-1">
            <div className="h-1.5 rounded-full bg-accent" style={{ width: `${progress}%` }} />
            {expected !== null && (
              <span aria-hidden="true" title={tr('prévu à date : {expected} %', { expected })} className="absolute -top-1 h-3.5 w-1 -translate-x-1/2 rounded-full bg-swell ring-2 ring-bg" style={{ left: `${expected}%` }} />
            )}
          </div>
          <span className="w-12 text-right font-data whitespace-nowrap text-muted">{pct(progress)}</span>
        </div>
        <div className="font-data lg:text-right">
          <span className="sr-only">{tr('Budget')}</span>
          {euros(totalBudget(project))}
        </div>
        {/* Téléphone : le responsable au bout de la ligne de la météo, pas sur une ligne à lui */}
        {project.manager && (
          <span className="ml-auto flex items-center lg:hidden">
            <Initials name={project.manager} size={20} />
            <span className="sr-only">{tr('Responsable : {name}', { name: project.manager })}</span>
          </span>
        )}
        </div>
      </div>
      </RowMenu>
      {open && shownChildren.map((c) => <ProjectRow key={c.id} project={c} child filter={all ? undefined : filter} />)}
      {open && others > 0 && (
        <div className={cn(grid, 'border-t border-line bg-sunken/60 py-1')}>
          <span />
          <div className="pl-2">
            <Button
              variant="link"
              size="word"
              aria-label={tr('Voir les {n} autres sous-projets de {name}, hors filtre', { n: others, name: project.name })}
              onClick={() => {
                setReveal(project.children.find((c) => !c.masked && !shownChildren.includes(c))?.id ?? null)
                setAll(true)
              }}
            >
              {more}
            </Button>
          </div>
        </div>
      )}
    </Fragment>
  )
}

/**
 * Retour du 12 novembre : un filtre ne propose que les valeurs portées par au moins un projet de la
 * liste (un thème sans projet donnait une liste vide). La valeur choisie reste proposée.
 */
function usedBy(projects: Project[] | undefined, key: keyof PortfolioFilter, current: string | undefined) {
  if (!projects) return () => true
  const ids = new Set(
    projects.flatMap((p) =>
      key === 'themeId' ? p.themes.map((t) => t.id) : key === 'typeId' ? [p.type_id ?? ''] : [p.portfolio?.org_unit?.id ?? ''],
    ),
  )
  return (o: { id: string }) => ids.has(o.id) || o.id === current
}

function Filters({ meta, filter, onChange, projects }: { meta?: Meta; filter: PortfolioFilter; onChange: (f: PortfolioFilter) => void; projects?: Project[] }) {
  const mobile = useMobile()
  const select = (key: keyof PortfolioFilter, label: string, all: { id: string; name: string }[]) => {
    const options = all.filter(usedBy(projects, key, filter[key] as string | undefined))
    return (
    <Select
      aria-label={label}
      value={(filter[key] as string | undefined) ?? ''}
      onChange={(e) => onChange({ ...filter, [key]: e.target.value || undefined })}
      className="w-auto min-w-40"
    >
      <option value="">{tr('{label} : tout afficher', { label })}</option>
      {options.map((o) => (
        <option key={o.id} value={o.id}>
          {o.name}
        </option>
      ))}
    </Select>
    )
  }
  const fields = (
    <div className="flex flex-wrap items-center gap-2 border-t border-line px-5 py-3 max-lg:border-t-0">
      {/* Sans structure (taille Équipe, ou aucun projet rattaché), pas de filtre « Entité » vide (0.2.5) */}
      {(filter.orgUnitId || (meta?.org_units ?? []).some(usedBy(projects, 'orgUnitId', undefined))) &&
        select('orgUnitId', meta?.unit_label ? tr(meta.unit_label) : tr('Direction'), meta?.org_units ?? [])}
      {select('themeId', tr('Thème'), meta?.themes ?? [])}
      {select('typeId', tr('Type'), meta?.types ?? [])}
      <Segmented
        label={tr('Météo')}
        value={filter.weather ?? 'all'}
        options={weatherOptions}
        onChange={(v) => onChange({ ...filter, weather: v === 'all' ? undefined : (v as Weather) })}
      />
      {/* P12 (0.1.20) : arrivé par « Dates menacées » du tableau de bord, le filtre se voit et se retire */}
      <label className="flex min-h-[var(--sl-target-min)] items-center gap-2 text-muted">
        <input type="checkbox" checked={Boolean(filter.atRisk)} onChange={(e) => onChange({ ...filter, atRisk: e.target.checked || undefined })} />
        {tr('Dates menacées')}
      </label>
      <Checkbox label={tr('Au-delà du prévu')} checked={Boolean(filter.overBudget)} onChange={(v) => onChange({ ...filter, overBudget: v || undefined })} />
      {/* Clôture qui fige (CL, 0.1.20) : un projet archivé ne revient qu'à la demande */}
      {(filter.archived || projects?.some((p) => p.archived_at)) && (
        <label className="flex min-h-[var(--sl-target-min)] items-center gap-2 text-muted">
          <input type="checkbox" checked={Boolean(filter.archived)} onChange={(e) => onChange({ ...filter, archived: e.target.checked || undefined })} />
          {tr('Archivés')}
        </label>
      )}
      {isFiltered(filter) && (
        <Button size="sm" variant="ghost" onClick={() => onChange({})}>{tr('Effacer les filtres')}</Button>
      )}
    </div>
  )
  // Au téléphone, les filtres se replient : la liste commence dès le premier écran
  return mobile ? (
    <details className="px-5 py-1" open={isFiltered(filter) || undefined}>
      <summary className="cursor-pointer text-muted">{tr('Filtres{v}', { v: isFiltered(filter) ? ' (actifs)' : '' })}</summary>
      {fields}
    </details>
  ) : (
    fields
  )
}

const MONTHS = ['J', 'F', 'M', 'A', 'M', 'J', 'J', 'A', 'S', 'O', 'N', 'D']
function position(iso: string | null, fallback: number, year: number): number {
  if (!iso) return fallback
  const start = Date.UTC(year, 0, 1)
  const days = (Date.UTC(year + 1, 0, 1) - start) / 86_400_000
  const d = (Date.parse(iso.slice(0, 10)) - start) / 86_400_000
  return Math.min(100, Math.max(0, (d / days) * 100))
}

/** Roadmap annuelle : une barre par projet de premier niveau, couleur = météo consolidée. */
function Roadmap({ projects, year }: { projects: Project[]; year: number }) {
  return (
    <Card className="overflow-hidden">
      <CardHeader title={tr('Feuille de route {year}', { year })} subtitle={tr('Une barre par projet ; losange rouge : date protégée menacée')} />
      <div role="region" tabIndex={0} aria-label={tr('Feuille de route, frise défilante')} className="overflow-x-auto px-5 py-4">
        <div className="min-w-[720px]">
          <div className="grid grid-cols-[220px_minmax(0,1fr)] pb-2 text-[length:var(--sl-text-min)] text-muted">
            <span />
            <div className="grid grid-cols-12">
              {MONTHS.map((m, i) => (
                <span key={i} className="border-l border-line pl-1">
                  {m}
                </span>
              ))}
            </div>
          </div>
          {projects.map((p) => {
            // Ligne masquée : ni dates ni barre ; elle reste nommée pour garder le rang lisible
            if (p.masked)
              return (
                <div key={p.id} className="grid grid-cols-[220px_minmax(0,1fr)] items-center py-1">
                  <span className="flex items-center gap-1.5 truncate pr-3 text-muted">
                    <LockIcon size={12} /> {p.name}
                  </span>
                  <span className="text-[length:var(--sl-text-min)] text-muted">{tr('dates non communiquées')}</span>
                </div>
              )
            const from = position(p.start_date, 0, year)
            const to = position(p.end_date, 100, year)
            const w = consolidatedWeather(p)
            return (
              <div key={p.id} className="grid grid-cols-[220px_minmax(0,1fr)] items-center py-1">
                {p.masked ? (
                  <span className="flex items-center gap-1.5 truncate pr-3 text-muted">
                    <LockIcon size={12} /> {p.name}
                  </span>
                ) : (
                  <a href={projectPath(p.id)} className="truncate pr-3 text-ink no-underline hover:text-accent">
                    <CodedName code={p.code} name={p.name} />
                  </a>
                )}
                <div className="relative h-6" style={{ backgroundImage: 'repeating-linear-gradient(90deg, var(--sl-line) 0 1px, transparent 1px calc(100% / 12))' }}>
                  <a
                    href={p.masked ? undefined : projectPath(p.id)}
                    title={`${coded(p)} : ${day(p.start_date)} → ${day(p.end_date)}, ${weatherLabel[w]}`}
                    className="absolute top-1.5 h-3 rounded-full opacity-85 hover:opacity-100"
                    style={{ left: `${from}%`, width: `${Math.max(to - from, 1)}%`, background: `var(--sl-${w})` }}
                  />
                  {hasProtectedRisk(p) && (
                    <span role="img" className="absolute top-1 h-3 w-3 -translate-x-1/2 rotate-45 border-2 border-surface bg-rough" style={{ left: `${to}%` }} aria-label={tr('Date protégée menacée')} />
                  )}
                </div>
              </div>
            )
          })}
          {projects.length === 0 && <p className="m-0 py-2 text-muted">{tr('Aucun projet ne correspond aux filtres.')}</p>}
        </div>
      </div>
    </Card>
  )
}

type PortfolioView = 'liste' | 'feuille-de-route' | 'priorisation'

function viewFromHash(v: string | null): PortfolioView {
  return v === 'feuille-de-route' || v === 'priorisation' ? v : 'liste'
}

export function PortfolioPage() {
  // « #/?meteo=rough » (Vue d'ensemble, « en grosse mer ») ouvre la liste déjà filtrée (audit des liens 0.1.9)
  const [filter, setFilter] = useState<PortfolioFilter>(() => {
    const asked = hashParam('meteo')
    // P12 (0.1.20) : « Dates menacées » du tableau de bord ouvre « #/?menace=1 »
    const atRisk = hashParam('menace') === '1' ? { atRisk: true } : {}
    // « Budget » de « Où regarder » ouvre « #/?budget=depasse » : les projets au-delà du prévu
    const overBudget = hashParam('budget') === 'depasse' ? { overBudget: true } : {}
    const open = { ...atRisk, ...overBudget }
    return asked === 'calm' || asked === 'swell' || asked === 'rough' ? { weather: asked, ...open } : open
  })
  // Sélecteur de vues (lot CP) : une vue à la fois, mémorisée dans l'adresse
  const me = useMe().data
  const hiddenModules = useHidden(me)
  // Priorisation (lot EB) : avec la notation des demandes seulement (module « scoring »)
  const scoring = !hiddenModules.has('scoring')
  const [chosen, setView] = useState<PortfolioView>(() => viewFromHash(hashParam('vue')))
  const view: PortfolioView = chosen === 'priorisation' && !scoring ? 'liste' : chosen
  const pickView = (v: PortfolioView) => {
    setView(v)
    window.history.replaceState(null, '', v === 'liste' ? '#/' : `#/?vue=${v}`)
  }
  const meta = useQuery({ queryKey: ['meta'], queryFn: api.meta })
  // Les indicateurs suivent le filtre d'entité, de thème ou de type (audit privé, C29)
  const scope = { orgUnitId: filter.orgUnitId, themeId: filter.themeId, typeId: filter.typeId }
  const summary = useQuery({ queryKey: ['summary', scope], queryFn: () => api.summary(scope), placeholderData: (prev) => prev })
  const projects = useQuery({ queryKey: ['projects'], queryFn: api.projects })
  // Portefeuille existant en Excel (E23)
  const [importing, setImporting] = useState(false)
  const options = useQuery({ queryKey: ['create-options'], queryFn: api.create.options })
  const canCreate = Boolean(options.data && (options.data.portfolios.length || options.data.parents.length))
  // Tableau de bord sur une page PDF, fait par le serveur pour la réunion (P13, 0.3.0)
  const dashboardPdf = async () => {
    try {
      download(await api.dashboardPdf(filter.orgUnitId), `${fileName(stem('tableau-de-bord'), localToday())}.pdf`)
    } catch (e) {
      toast.error((e as Error).message)
    }
  }
  const s = summary.data
  const visible = filterProjects(projects.data ?? [], filter)
  const shownCount = projectCount(visible, filter)
  const totalCount = projectCount(filterProjects(projects.data ?? [], { archived: filter.archived }))
  const [sort, setSort] = useState<Sort>(DEFAULT_SORT)
  // Vues (0.4.3) : colonnes au choix (null : la grille habituelle), hors taille Équipe
  const [columns, setColumns] = useState<string[] | null>(null)
  const views = Boolean(me?.is_member) && !hiddenModules.has('map')
  const applyView = (c: ViewConfig | null) => {
    setColumns(c && !isDefaultColumns(c.columns) ? c.columns : null)
    setFilter((c?.filters ?? {}) as PortfolioFilter)
    setSort((c?.sort as Sort | undefined) ?? DEFAULT_SORT)
  }
  const sorted = sortProjects(visible, sort, (p, key) =>
    p.masked && key !== 'rank'
      ? null
      : key === 'rank'
        ? p.rank
        : key === 'name'
          ? p.name
          : key === 'weather'
            ? weatherSeverity(consolidatedWeather(p))
            : key === 'progress'
              ? weightedProgress(p)
              : key === 'score'
                ? (p.score ?? null)
                : p.budget_planned === null
                  ? null
                  : totalBudget(p),
  )
  // Projets confidentiels masqués (feuilles) : comptés dans le nombre et les montants seulement
  const hidden = (projects.data ?? []).flatMap((p) => leaves(p)).filter((p) => p.masked).length
  // Sans programme, ne pas dire « programmes consolidés, non comptés » (vérification par profils, 0.6.9)
  const hasProgram = (projects.data ?? []).some((p) => p.kind === 'program')
  // Exercice de l'organisation, pas des seuls projets lus (0.2.1, C2)
  const year = meta.data?.fiscal_year ?? fiscalYear(projects.data ?? [])
  const mobile = useMobile()
  const peek = useHashParam('apercu')
  // Vue du périmètre d'un décideur (A1, 0.3.0) : ouverte depuis l'en-tête, sans entrée de menu
  const perimeter = usePerimeter()
  const { selectToggle, provide, bar } = useProjectSelection(sorted, JSON.stringify([filter, sort, view, columns]), Boolean(me?.is_member && view === 'liste' && !columns), (picked) => exportProjects(picked, filter))

  return (
    <div className="flex flex-col gap-6">
      <BulkImportDialog kind="projects" open={importing} onOpenChange={setImporting} />
      <ProjectPeek id={view === 'liste' ? peek : null} ids={sorted.filter((p) => !p.masked).map((p) => p.id)} onClose={() => closeHashParam('apercu')} />
      <ScreenHeader
        title={tr('Projets')}
        sig={tr('Portefeuille')}
        primary={canCreate ? { label: tr('Nouveau projet'), href: '#/nouveau' } : undefined}
        primaryShort={tr('+ Nouveau')}
        secondary={[
          ...(canCreate
            ? [
                { label: tr('Importer un planning'), href: '#/import', group: 'import' as const },
                { label: tr('Importer une liste de projets'), onSelect: () => setImporting(true), group: 'import' as const },
              ]
            : []),
          ...(me?.is_member ? [{ label: tr('Tableau de bord (PDF)'), onSelect: () => void dashboardPdf(), group: 'export' as const }] : []),
        ]}
        inline={2}
      >
        <p className="m-0 text-muted max-lg:hidden">{tr('{v} · Exercice {year}', { v: meta.data?.tenant ?? '', year })}</p>
        <PerimeterNote perimeter={perimeter} />
      </ScreenHeader>

      {/* Téléphone et tablette (lot DC, P2.5) : les projets suivis, en un appui ; repliés pour
          laisser la liste à l'écran */}
      {mobile && (
        <details className="hidden has-[li]:block">
          <summary className="cursor-pointer text-muted">{tr('Favoris et récents')}</summary>
          <Places currentHref={window.location.hash} />
        </details>
      )}

      <Metrics label={tr('Indicateurs')}>
        {/* Périmètre dit près du chiffre : il diffère de la carte et du tableau de bord (UX-009) */}
        {/* Règle unique (D-22, #302) : le même chiffre que la Vue d'ensemble et le tableau de bord */}
        <Metric label={tr('Projets en cours')} short={tr('en cours')} value={s ? String(s.projects) : '…'} note={(s && asideText(s)) || (hasProgram ? tr('programmes consolidés, non comptés') : undefined)} />
        <Metric
          label={tr('Météo{v}', { v: hidden ? tr(' (projets lisibles)') : '' })}
          short={tr('météo')}
          value={
            // Les trois compteurs passent à la ligne plutôt que de chevaucher le chiffre voisin
            // (panel « après » de la 0.7.2, 1024 px)
            <span className="flex flex-wrap items-center gap-x-2">
              {(['calm', 'swell', 'rough'] as Weather[]).map((w) => (
                <ToggleButton
                  key={w}
                  variant="tile"
                  pressed={filter.weather === w}
                  onPressedChange={() => setFilter({ ...filter, weather: filter.weather === w ? undefined : w })}
                  className={cn('sl-hit flex items-center gap-1 rounded-ui-sm px-0.5 font-[inherit] hover:bg-sunken', weatherText[w], filter.weather === w && 'bg-sunken underline')}
                  title={tr('{weatherLabel} : {weatherMeaning}. Cliquer pour filtrer', { weatherLabel: weatherLabel[w], weatherMeaning: weatherMeaning[w] })}
                >
                  <span className="sr-only">{labelColon(weatherLabel[w])}</span>
                  {/* Revue du design (0.1.18) : le pictogramme de la mer dit de quel chiffre il s'agit */}
                  <span aria-hidden="true" className="inline-flex"><WeatherIcon weather={w} size={18} /></span>
                  {s?.weather[w] ?? '…'}
                </ToggleButton>
              ))}
            </span>
          }
        />
        <Metric
          label={tr('Budget prévu')}
          short={tr('budget')}
          value={s ? euros(s.budget_planned) : '…'}
          note={
            s
              ? s.budget_planned === null
                ? tr('Montants réservés aux responsables, aux pilotes et à la direction')
                : // Une partie seulement des montants est visible (#302, USA-06) : on dit sur combien
                  s.amounts_projects !== undefined && s.amounts_projects < s.projects
                  ? tr('sur les {n} projets dont vous voyez les montants', { n: s.amounts_projects })
                  : tr('{euros} engagés{v}', { euros: euros(s.budget_committed), v: s.budget_spent ? tr(' · {euros} facturés', { euros: euros(s.budget_spent) }) : '' })
              : undefined
          }
        />
        <Metric
          label={tr('Avancement pondéré par la charge')}
          short={tr('avancement')}
          value={s ? pct(s.progress_weighted) : '…'}
          note={s ? tr(s.protected_milestones_at_risk > 1 ? '{n} dates protégées menacées' : '{n} date protégée menacée', { n: s.protected_milestones_at_risk }) : undefined}
          noteClass="text-rough"
        />
        {/* Projets clients (lot PB, rc.20) : chiffre d'affaires et marge consolidés */}
        {s && (s.client_projects ?? 0) > 0 && (
          <Metric
            label={tr('Chiffre d’affaires des projets clients')}
            short={tr('CA')}
            value={s.revenue_planned == null ? '—' : euros(s.revenue_planned)}
            note={
              s.revenue_planned == null
                ? tr('{client_projects} projets clients · montants réservés', { client_projects: s.client_projects })
                : tr('{euros} réalisés · marge {euros2}{v}', { euros: euros(s.revenue_actual), euros2: euros(s.margin_actual ?? s.margin_planned), v: s.margin_actual == null ? tr(' prévue') : '' })
            }
          />
        )}
      </Metrics>

      {s && <WeatherRibbon counts={s.weather} masked={s.masked ?? 0} chosen={filter.weather} />}

      <div className="flex flex-wrap items-center justify-between gap-3">
        <Segmented
          label={tr('Vue du portefeuille')}
          value={view}
          className={mobile ? 'sl-one-line' : undefined} options={[
            ['liste', tr('Liste par priorité')],
            ['feuille-de-route', mobile ? tr('Feuille de route') : tr('Feuille de route {year}', { year })],
            ...(scoring ? ([['priorisation', tr('Priorisation')]] as const) : []),
          ]}
          onChange={pickView}
        />
        {/* Une seule barre qui passe à la ligne : la vue, ses réglages et les exports alignés */}
        <span className="flex flex-wrap items-center gap-2">
          {views && view === 'liste' && <ViewsBar config={{ columns: columns ?? DEFAULT_COLUMNS, sort, filters: { ...filter } }} onApply={applyView} projects={sorted} />}
          {me?.is_member && view === 'liste' && (
            <Button size="sm" variant="ghost" disabled={!sorted.length} onClick={() => void exportProjects(sorted, filter)}>{tr('Exporter (CSV)')}</Button>
          )}
          {selectToggle}
        </span>
      </div>

      {view === 'priorisation' ? (
        <PriorityMatrix />
      ) : view === 'liste' ? (
      <Card className="overflow-hidden">
        <CardHeader
          title={tr('Projets par priorité')}
          mobileHidden
          // Revue du design (0.1.18, règle 8) : sous le titre, un résultat (le compte filtré) ;
          // le sens du rang et le geste passent derrière « ? »
          // En projets, sous-projets d'un programme compris, comme le tableau de bord (rejeu du 18/11)
          subtitle={isFiltered(filter) ? tr('{length} projet{v} sur {v2}', { length: shownCount, v: shownCount > 1 ? 's' : '', v2: totalCount }) : undefined}
          help={
            <>
              {hiddenModules.has('peak') ? tr('Le rang donne l’ordre de priorité') : tr('Le rang décide de l\'ordre de service dans Arbitrage')}
              {'. '}
              <ByDevice pointer={tr('Clic droit sur un projet : ses actions')} touch={tr('Appui long sur un projet : ses actions')} />
              {'.'}
            </>
          }
        />
        <Filters meta={meta.data} filter={filter} onChange={setFilter} projects={projects.data} />
        <div role="region" tabIndex={0} aria-label={tr('Liste des projets, tableau défilant')} className="overflow-x-auto">
          <div className="lg:min-w-[760px]">
            <div className={cn('sl-thead hidden items-center gap-4 border-t border-line px-5 py-2.5 text-[length:var(--sl-text-min)] tracking-wide text-muted uppercase', !columns && 'lg:grid', COLUMNS)}>
              {/* Tri par colonne (#311) : un clic trie, un second inverse ; le rang reste le défaut */}
              {(
                [
                  ['rank', tr('Rang')],
                  ['name', tr('Projet')],
                  [null, tr('Responsable')],
                  [null, meta.data?.unit_label ? tr(meta.data.unit_label) : tr('Direction')],
                  [null, tr('Thème')],
                  ['weather', tr('Météo')],
                  ['progress', tr('Avancement')],
                  ['budget', tr('Budget')],
                ] as const
              ).map(([key, label]) =>
                key === null ? (
                  <div key={label} className={wide}>
                    {label}
                  </div>
                ) : (
                  <div key={key} className={key === 'budget' ? 'lg:flex lg:justify-end' : undefined}>
                    <button type="button" className="flex items-center gap-1 bg-transparent p-0 uppercase tracking-wide text-inherit hover:text-ink" onClick={() => setSort(nextSort(sort, key))} title={tr('Trier par {label}', { label: label.toLowerCase() })}>
                      {label}
                      <span aria-hidden="true" className={cn('text-[length:var(--sl-text-small)]', sort.key !== key && 'invisible')}>{sort.dir === 'asc' ? '↑' : '↓'}</span>
                      {/* aria-sort n'est admis que sur un en-tête de tableau : le tri se dit dans le bouton */}
                      {sort.key === key && <span className="sr-only">{sort.dir === 'asc' ? tr('trié par ordre croissant') : tr('trié par ordre décroissant')}</span>}
                    </button>
                  </div>
                ),
              )}
            </div>
            {/* Aucun projet du tout, ou aucun résultat des filtres : deux invitations différentes (#290) */}
            <QueryState
              query={projects}
              shape="table"
              lines={3}
              fallback={tr('La liste des projets n’a pas pu être chargée. Rechargez la page ; si cela continue, prévenez votre administrateur.')}
              isEmpty={() => visible.length === 0}
              empty={
                projects.data?.length === 0 ? (
                  <EmptyState
                    size="block"
                    className="border-t border-line px-5"
                    action={
                      <span className="flex flex-wrap gap-x-4 gap-y-1">
                        <a href="#/nouveau" className="sl-link">{tr('Créer un projet')}</a>
                        <a href="#/import" className="sl-link">{tr('Importer un planning')}</a>
                      </span>
                    }
                  >
                    {tr('Aucun projet pour l’instant : créez le premier, ou importez un planning existant.')}
                  </EmptyState>
                ) : (
                  <EmptyState
                    size="block"
                    className="border-t border-line px-5"
                    action={<button type="button" className="sl-link bg-transparent p-0" onClick={() => setFilter({})}>{tr('Effacer les filtres')}</button>}
                  >
                    {tr('Aucun projet ne correspond aux filtres.')}
                  </EmptyState>
                )
              }
            >
              {() => (
                <>
                  {columns && <ViewGrid projects={sorted} columns={columns} sort={sort} onSort={(key) => setSort(nextSort(sort, key))} />}
                  {!columns && provide(sorted.map((p) => (
                    <ProjectRow key={`${p.id}-${filter.weather ?? ''}-${filter.atRisk ? 1 : 0}-${filter.overBudget ? 1 : 0}`} project={p} filter={filter} />
                  )))}
                  {canCreate && !columns && <AddRow label={tr('Nouveau projet')} href="#/nouveau" />}
                </>
              )}
            </QueryState>
          </div>
        </div>
        {bar}
      </Card>
      ) : (
        <>
          <Card className="overflow-hidden">
            <Filters meta={meta.data} filter={filter} onChange={setFilter} projects={projects.data} />
          </Card>
          <Roadmap projects={visible} year={year} />
        </>
      )}
      {pro.GroupPanorama && <Suspense fallback={null}><pro.GroupPanorama /></Suspense>}
    </div>
  )
}
