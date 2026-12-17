import { useEffect, useRef, type ReactNode } from 'react'

import type { ProjectDetail } from '../api'
import { agilePath, lotsPath, boardPath, planPath, projectPath, settingsPath } from '../lib/router'
import { WeatherBadge } from './WeatherIcon'
import { risksOnly, useHidden } from '../lib/modules'
import { useMe } from '../lib/session'
import { placeKey, rememberRecent, viewHref, viewLabel } from '../lib/places'
import { createSwipeController } from '../lib/swipe'
import { adjacentViews, blocksViewSwipe } from '../lib/viewSwipe'
import { EntityIcon } from './Marks'
import { FavoriteStar } from './ui/FavoriteStar'
import { tr } from '../lib/i18n'
import { methodName } from '../lib/method'
import { CodedName, CodeMark, CopyCode } from './ui/CodeMark'

export type ProjectTab = 'synthese' | 'increments' | 'planning' | 'travail' | 'budget' | 'gouvernance' | 'echanges' | 'parametres'

type TabProject = Pick<ProjectDetail, 'id' | 'method' | 'children' | 'access' | 'risks' | 'unread_exchange_ids'> & Partial<Pick<ProjectDetail, 'kind' | 'agile_scale'>>

/** Onglet Paramètres (rc.27) : fiche, équipe et droits, corbeille ; pour qui modifie le projet ou son équipe. */
export const hasSettings = (p: Pick<ProjectDetail, 'access'>) => !p.access.vendor_view && (p.access.can_edit || p.access.can_manage_team)

/** Pastille d'un onglet : les risques élevés alertent, les messages non lus informent. */
export const tabCountTone = (id: ProjectTab) => (id === 'echanges' ? 'bg-accent-soft text-accent' : 'bg-rough/12 text-rough')
export const tabCountLabel = (id: ProjectTab, n: number) =>
  id === 'echanges' ? tr('{n} message{v} non lu{v2}', { n, v: n > 1 ? 's' : '', v2: n > 1 ? 's' : '' }) : tr('{n} risque{v} élevé{v2}', { n, v: n > 1 ? 's' : '', v2: n > 1 ? 's' : '' })

/**
 * Onglets stables de la fiche projet (arbitrage du 29 octobre, maquette « Fiche projet ») :
 * toujours dans le même ordre ; un onglet sans droit n'apparaît pas. Planning et Travail
 * ouvrent leurs écrans, qui gardent ces onglets.
 */
export function projectTabs(p: TabProject, hidden: Set<string> = new Set(), member = true): { id: ProjectTab; label: string; sig?: string; href: string; count?: number }[] {
  const program = p.children.length > 0
  const a = p.access
  const sprints = p.method === 'scrum' && !a.vendor_view && !hidden.has('sprints')
  const highRisks = a.can_see_risks ? p.risks.filter((r) => !r.closed && r.severity === 'high').length : 0
  const tabs: { id: ProjectTab; label: string; sig?: string; href: string; count?: number; show: boolean }[] = [
    { id: 'synthese', label: tr('Synthèse'), href: projectPath(p.id), show: true },
    // Agile à l'échelle (0.6.6) : les incréments du programme qui a l'option, module montré
    { id: 'increments', label: tr('Incréments'), href: `${projectPath(p.id)}?onglet=increments`, show: p.kind === 'program' && Boolean(p.agile_scale) && !a.vendor_view && !hidden.has('agile_scale') },
    // Sans gestion de projets (lot EA) : ni planning détaillé ni travail ; la synthèse garde les jalons
    // Programme (0.4.3) : le Gantt de ses projets, qui remplace le lien de la carte des sous-projets (ergonomie 0.4.3)
    program
      ? { id: 'planning', label: tr('Planning'), href: `#/planning?programme=${p.id}`, show: member && !hidden.has('planning') && !hidden.has('planning_multi') }
      : { id: 'planning', label: p.method === 'scrum' && !a.vendor_view ? tr('Frise') : tr('Planning'), href: planPath(p.id), show: !hidden.has('planning') },
    // Un espace de travail par méthode, fixée à la création (lots BD à BF)
    {
      id: 'travail',
      label: sprints ? tr('Travail · Sprints') : p.method === 'waterfall' && !a.vendor_view ? tr('Travail · Lots') : tr('Travail · Kanban'),
      href: sprints ? agilePath(p.id) : p.method === 'waterfall' && !a.vendor_view ? lotsPath(p.id) : boardPath(p.id),
      show: !program && !hidden.has('work'),
    },
    { id: 'budget', label: tr('Budget'), href: `${projectPath(p.id)}?onglet=budget`, show: a.can_see_amounts && !a.vendor_view && !hidden.has('budget_detail') },
    { id: 'gouvernance', label: viewLabel('gouvernance', p.method, a.vendor_view, risksOnly(hidden)), href: `${projectPath(p.id)}?onglet=gouvernance`, count: highRisks || undefined, show: !a.vendor_view },
    // Prestataire (1.0.4) : les seuls dossiers partagés avec lui, sans les échanges du projet
    { id: 'echanges', label: a.vendor_view ? tr('Fichiers') : tr('Échanges'), href: `${projectPath(p.id)}?onglet=echanges`, count: a.vendor_view ? undefined : p.unread_exchange_ids?.length || undefined, show: true },
    // Paramètres du projet (rc.27, option A) : la structure, à part de l'exécution, pour qui la change
    { id: 'parametres', label: tr('Paramètres'), href: settingsPath(p.id), show: hasSettings(p) },
  ]
  return tabs.filter((t) => t.show)
}

/** Onglets au premier plan sur téléphone et tablette (lot DC, P2.2) ; les autres passent dans « Plus ». */
const MOBILE_PRIMARY: ProjectTab[] = ['synthese', 'travail', 'echanges']

/**
 * Répartition des onglets au téléphone : trois entrées au plus en commande segmentée
 * (Synthèse · Travail · Échanges, dans les droits), le reste dans la feuille « Plus ». Un projet
 * sans écran de travail (programme) remonte les suivants ; un prestataire a ses fichiers (1.0.4).
 */
export function splitMobileTabs<T extends { id: ProjectTab }>(tabs: T[]): { primary: T[]; more: T[] } {
  const preferred = tabs.filter((t) => MOBILE_PRIMARY.includes(t.id))
  // Le Planning remonte en dernier : un programme le garde dans « Plus », comme un projet (0.4.3)
  const rest = tabs.filter((t) => !MOBILE_PRIMARY.includes(t.id))
  const primary = [...preferred, ...rest.filter((t) => t.id !== 'planning'), ...rest.filter((t) => t.id === 'planning')].slice(0, 3)
  const ids = new Set(primary.map((t) => t.id))
  return { primary: tabs.filter((t) => ids.has(t.id)), more: tabs.filter((t) => !ids.has(t.id)) }
}

/**
 * En-tête unique des écrans d'un projet (lots CB et CC, maquette « Navigation ») : 48 px, le
 * même partout, fixé au défilement. Fil d'Ariane (projets › parents › projet › vue), méthode,
 * météo, favori, puis les actions de l'écran. Les vues du projet sont dans la barre latérale ;
 * sur téléphone et tablette, elles restent en onglets sous l'en-tête.
 */
export function ProjectSubHead({
  id,
  name,
  project,
  active,
  subtitle,
  parents = [],
  actions,
  bare = false,
}: {
  id: string
  name?: string
  project?: (TabProject & Pick<ProjectDetail, 'weather' | 'icon' | 'code'>) | null
  active: ProjectTab
  subtitle?: ReactNode
  parents?: { id: string; name: string; code?: string | null }[]
  actions?: ReactNode
  /** Sans fil d'Ariane : l'écran porte déjà son titre (entrée Planning, en-tête commun, 0.4.0) */
  bare?: boolean
}) {
  const vendor = Boolean(project?.access.vendor_view)
  const method = project?.method ?? null
  const hidden = useHidden(useMe().data)
  const label = viewLabel(active, method, vendor, risksOnly(hidden))
  useViewSwipe(project ?? null, active)
  // Sauf quand la vue (Kanban › Kanban, audit A12) ou le sous-titre la disent déjà
  const shownMethod = project ? methodLabelOf(project) : undefined
  const method_ = !bare && shownMethod && shownMethod !== label && !(typeof subtitle === 'string' && subtitle.includes(shownMethod)) ? shownMethod : null
  useEffect(() => {
    if (name) rememberRecent({ key: placeKey(id, active), href: viewHref(id, active, method, vendor), label, detail: name })
  }, [id, name, active, method, vendor, label])
  return (
    <>
      {/* Au téléphone et à la tablette (rc.8), le projet est dans la barre du haut et ses sections
          dans les onglets dessous : cet en-tête ne s'affiche qu'à partir de 1 024 px */}
      {!bare && (
      <header className="sticky top-bar-phone z-30 -mx-gutter -mt-gutter flex min-h-bar flex-wrap items-center gap-x-3 gap-y-1 border-b border-line bg-bg/95 px-gutter py-1.5 backdrop-blur max-lg:hidden lg:top-0">
        <nav aria-label={tr('Fil d\'Ariane')} className="flex min-w-0 flex-1 items-center gap-1.5 text-muted">
          <a href="#/" className="shrink-0 text-muted no-underline hover:text-ink">{tr('Projets')}</a>
          {parents.map((b) => (
            <span key={b.id} className="hidden min-w-[4ch] shrink-[50] items-center gap-1.5 sm:flex">
              <span aria-hidden="true">›</span>
              <a href={projectPath(b.id)} className="flex min-w-0 items-baseline text-muted no-underline hover:text-ink">
                <CodedName code={b.code} name={b.name} />
              </a>
            </span>
          ))}
          <span aria-hidden="true">›</span>
          <EntityIcon name={project?.icon} className="text-muted" />
          {/* Code lisible devant le nom (0.8.4) ; copiable depuis la synthèse */}
          <CodeMark code={project?.code} />
          <h1 className="m-0 min-w-0 truncate lg:min-w-[min(50%,16rem)] text-[length:var(--sl-project-title)] font-semibold tracking-[var(--sl-display-tracking)] text-ink max-lg:line-clamp-2 max-lg:whitespace-normal">
            {active === 'synthese' ? (
              name ?? tr('Projet')
            ) : (
              <a href={projectPath(id)} className="text-ink no-underline hover:underline">
                {name ?? tr('Projet')}
              </a>
            )}
          </h1>
          {active !== 'synthese' && (
            <>
              <span aria-hidden="true">›</span>
              <span aria-current="page" className="shrink-0 text-ink">
                {label}
              </span>
            </>
          )}
          {active === 'synthese' && <CopyCode code={project?.code} />}
          <FavoriteStar projectId={id} view={active} label={`${label} · ${name ?? tr('Projet')}`} />
        </nav>
        {/* La météo reste sous les yeux (en-tête collant), hors du fil d'Ariane ; la méthode descend
            dans le sous-titre (revue des parcours 0.9.2, C8 : sept éléments sur la ligne du titre) */}
        {project && <span className="shrink-0"><WeatherBadge weather={project.weather} /></span>}
        {actions && <div className="flex shrink-0 flex-wrap items-center gap-2">{actions}</div>}
      </header>
      )}
      {/* Sections et vues au téléphone : depuis le titre de la barre du haut (rc.8) */}
      {(subtitle || method_) && (
        <p className="m-0 text-muted max-lg:text-[length:var(--sl-text-min)] max-lg:leading-snug">
          {/* Méthode à l'ordinateur seulement : au téléphone, la barre du haut porte le projet */}
          {method_ && (
            <span className="max-lg:hidden">
              {method_}
              {subtitle && <span aria-hidden="true"> · </span>}
            </span>
          )}
          {subtitle}
        </p>
      )}
    </>
  )
}

/** Pastille de méthode de l'en-tête : un projet simple se dit « Projet simple », comme sur la fiche du téléphone. */
export const methodLabelOf = (p: { method: string; simple?: boolean }): string | undefined => (p.simple ? tr('Projet simple') : methodName(p.method))

/** Balayer l'écran change de vue, au téléphone et à la tablette (rc.17) ; les onglets restent. */
function useViewSwipe(project: TabProject | null, active: ProjectTab) {
  const me = useMe().data
  const hidden = useHidden(me)
  const views = useRef<{ left?: { href: string }; right?: { href: string } }>({})
  views.current = project ? adjacentViews(projectTabs(project, hidden, Boolean(me?.is_member)), active) : {}
  useEffect(() => {
    if (!window.matchMedia('(max-width: 1023.98px)').matches) return
    const ctl = createSwipeController({
      allowed: () => ({ left: Boolean(views.current.left), right: Boolean(views.current.right) }),
      onOffset: () => {},
      onCommit: (dir) => {
        const href = views.current[dir]?.href
        if (href) window.location.hash = href
      },
    })
    const start = (e: TouchEvent) => {
      if (e.touches.length !== 1 || blocksViewSwipe(e.target as Element)) return ctl.cancel()
      ctl.down(e.touches[0].clientX, e.touches[0].clientY, e.timeStamp, window.innerWidth)
    }
    const move = (e: TouchEvent) => ctl.move(e.touches[0].clientX, e.touches[0].clientY, e.timeStamp)
    const end = (e: TouchEvent) => ctl.up(e.changedTouches[0].clientX, e.timeStamp)
    const cancel = () => ctl.cancel()
    document.addEventListener('touchstart', start, { passive: true })
    document.addEventListener('touchmove', move, { passive: true })
    document.addEventListener('touchend', end, { passive: true })
    document.addEventListener('touchcancel', cancel, { passive: true })
    return () => {
      document.removeEventListener('touchstart', start)
      document.removeEventListener('touchmove', move)
      document.removeEventListener('touchend', end)
      document.removeEventListener('touchcancel', cancel)
    }
  }, [])
}
