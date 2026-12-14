import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useState, type DragEvent } from 'react'

import { api, type ProjectDetail } from '../api'
import { cn } from '../lib/cn'
import { useHidden } from '../lib/modules'
import { favoritePlace, readableIds, readableRecents, readRecents, viewOfPage, type Place } from '../lib/places'
import { agilePath, boardPath, hashParam, lotsPath, type Route } from '../lib/router'
import { viewHref, WORK_VIEWS } from '../lib/useSubView'
import { askedGovernanceView, budgetBase, budgetViews, governanceBase, governanceViews } from '../lib/projectViews'
import { IconCheck } from '@tabler/icons-react'
import { useMe } from '../lib/session'
import { AGILE_VIEWS } from '../domains/agile/views'
import { projectTabs, tabCountLabel, tabCountTone } from './ProjectTabs'
import { favoritesQuery } from '../lib/useFavorite'
import { WeatherIcon } from './WeatherIcon'
import { TabIcon } from '../lib/navIcons'
import { toast } from './ui/toast'
import { RowMenu } from './ui/ContextMenu'
import { EntityIcon } from './Marks'
import { tr } from '../lib/i18n'
import { consolidatedWeather } from '../lib/portfolio'
import { Count } from './ui/Badge'

/** Échange deux positions d'une liste (favoris : monter, descendre) */
const swap = (ids: string[], i: number, j: number) => {
  const out = [...ids]
  ;[out[i], out[j]] = [out[j], out[i]]
  return out
}

const link = 'flex min-h-9 max-lg:min-h-[var(--sl-target-min)] items-center justify-between gap-2 rounded-ui-sm px-3 py-1.5 no-underline transition-colors'
const on = 'bg-sunken font-semibold text-ink'
const off = 'text-ink hover:bg-sunken'

/** Suit les changements d'adresse qui ne changent pas de page (onglet, vue Scrum). */
export function useHashTick() {
  const [, setTick] = useState(0)
  useEffect(() => {
    const bump = () => setTick((t) => t + 1)
    window.addEventListener('hashchange', bump)
    window.addEventListener('setline-subview', bump)
    return () => {
      window.removeEventListener('hashchange', bump)
      window.removeEventListener('setline-subview', bump)
    }
  }, [])
}

/**
 * Barre contextuelle d'un projet (maquette « Navigation ») : ses vues sous son nom, la vue de
 * travail dépliée pour Scrum, et « ← Tous les projets » pour revenir au global.
 */
/** Vues d'une section, telles que la feuille « Aller à » et la barre latérale les proposent. */
export type SectionViews = { views: readonly (readonly [string, string])[]; base: string; first: string; label: string; short: string }

/**
 * Où l'on est dans un projet : ses sections (dans les droits), la section ouverte, les vues de
 * chaque section qui en a (Travail, Budget, Gouvernance : 0.3.2, PR 4) et la vue ouverte.
 * Partagé par la barre latérale (ordinateur) et la feuille « Aller à » du téléphone, pour qu'elles
 * disent la même chose.
 */
/**
 * Le budget du projet a-t-il une AP (ou une enveloppe) ? Lu dans le cache que remplit l'onglet
 * Budget, sans requête de plus (P8, 0.6.5) : la feuille « Aller à » ne propose la vue qu'alors.
 */
export function useHasAp(projectId: string | null | undefined): boolean {
  const q = useQuery({ queryKey: ['budget', projectId], queryFn: () => api.budget.get(projectId!), enabled: false })
  return Boolean((q.data as { authorisation?: unknown } | undefined)?.authorisation)
}

export function projectLocation(project: ProjectDetail, route: Route, hidden: Set<string>, publicSector = false, member = true, hasAp = false) {
  const tabs = projectTabs(project, hidden, member)
  // Onglet demandé par l'adresse mais hors des droits : la page montre le premier, le sélecteur aussi
  const asked0 = viewOfPage(route.page, hashParam('onglet'))
  const active = asked0 && tabs.length && !tabs.some((t) => t.id === asked0) ? tabs[0].id : asked0
  const work = route.page === 'project-agile' || route.page === 'project-board' || route.page === 'project-lots'
  // Un prestataire n'a pas l'analyse du flux (refusée par le serveur) : ne pas la proposer (audit 0.1.9)
  const workViews = project.access.vendor_view ? WORK_VIEWS.filter(([v]) => v !== 'analyse') : WORK_VIEWS
  const travail = tabs.find((t) => t.id === 'travail')
  // Kanban des tâches d'un projet à phases (#495) : ses propres vues, pas celles des lots
  const onBoard = route.page === 'project-board'
  const workSub: SectionViews | null = !travail
    ? null
    : travail.href === agilePath(project.id)
      ? { views: AGILE_VIEWS, base: agilePath(project.id), first: 'sprint', label: tr('Vues Scrum'), short: tr('Sprints') }
      : travail.href === lotsPath(project.id) && !onBoard
        ? { views: workViews, base: lotsPath(project.id), first: 'travail', label: tr('Vues des lots'), short: tr('Lots') }
        : { views: workViews, base: boardPath(project.id), first: 'travail', label: tr('Vues du Kanban'), short: 'Kanban' }
  const gov = governanceViews(project, hidden)
  const sections: Partial<Record<string, SectionViews>> = {
    ...(workSub ? { travail: workSub } : {}),
    budget: { views: budgetViews(publicSector, hasAp), base: budgetBase(project.id), first: 'synthese', label: tr('Vues du budget'), short: tr('Budget') },
    gouvernance: { views: gov, base: governanceBase(project.id), first: gov[0][0], label: tr('Vues de la gouvernance'), short: tabs.find((t) => t.id === 'gouvernance')?.label ?? tr('Gouvernance') },
  }
  // Vues de l'espace de travail ouvert seulement : Planning n'a pas de vue « travail »
  const subs: SectionViews | null = active === 'travail' ? (work ? workSub : null) : (active ? (sections[active] ?? null) : null)
  const legacy: Record<string, string> = { metrics: 'reports', sprints: 'reports', definitions: 'backlog' }
  const asked = active === 'gouvernance' ? askedGovernanceView() : hashParam('vue')
  const wanted = subs ? (asked && (legacy[asked] ?? asked)) || subs.first : null
  const subView = subs ? (subs.views.some(([v]) => v === wanted) ? wanted : subs.first) : null
  const tab = tabs.find((t) => t.id === active)
  const viewName = subs?.views.find(([v]) => v === subView)?.[1]
  // Titre court de l'écran : « Sprints › Backlog », « Budget › Commandes », « Synthèse »…
  const title = subs && viewName ? `${subs.short} › ${viewName}` : (tab?.label ?? tr('Projet'))
  // Projet à phases (P21, 0.1.20) : ses lots, et son Kanban des tâches, l'un à côté de l'autre
  const phased = project.method === 'waterfall' && !project.access.vendor_view
  const other =
    phased && route.page === 'project-lots'
      ? { href: boardPath(project.id), label: tr('Kanban des tâches') }
      : phased && route.page === 'project-board'
        ? { href: lotsPath(project.id), label: tr('Lots') }
        : null
  return { active, tabs, work, subs, subView, title, other, sections, viewName }
}

/**
 * Vues dépliées sous une section (#497) : sur la feuille « Aller à » du téléphone, celles de
 * chaque section ; dans la barre latérale, celles de l'espace de travail ouvert seulement, jamais
 * celles d'une autre section (Gouvernance ouverte ne déplie pas Travail).
 */
export function unfoldedViews(id: string, sheet: boolean, loc: Pick<ReturnType<typeof projectLocation>, 'active' | 'subs' | 'sections' | 'work'>): SectionViews | null {
  if (sheet) return loc.sections[id] ?? null
  return id === 'travail' && loc.active === 'travail' && loc.work ? loc.subs : null
}

export function ProjectNav({ project, route, onNavigate, sheet = false }: { project: ProjectDetail; route: Route; onNavigate?: (href: string) => void; sheet?: boolean }) {
  useHashTick()
  const me = useMe().data
  const hidden = useHidden(me)
  const hasAp = useHasAp(project.id)
  const loc = projectLocation(project, route, hidden, me?.sector === 'public', Boolean(me?.is_member), hasAp)
  const { active, tabs, work, subView, other } = loc
  // Feuille « Aller à » du téléphone (0.3.2, PR 4) : les vues de chaque section qui en a ; barre
  // latérale de l'ordinateur : celles de l'espace de travail ouvert seulement, comme avant
  const viewsOf = (id: string) => unfoldedViews(id, sheet, loc)
  return (
    <section
      aria-label={tr('Projet {name}', { name: project.name })}
      className="flex flex-col gap-1"
      onClick={(e) => {
        const a = (e.target as HTMLElement).closest('a')
        if (!a || !onNavigate) return
        e.preventDefault()
        onNavigate(a.getAttribute('href') ?? '#/')
      }}
    >
      <a href="#/" className="px-3 py-1 text-[length:var(--sl-text-small)] text-muted no-underline hover:text-ink">{tr('← Tous les projets')}</a>
      <p className="m-0 flex items-center gap-2 px-3 pt-1 pb-1 font-semibold text-ink">
        <WeatherIcon weather={consolidatedWeather(project)} size={16} />
        <EntityIcon name={project.icon} className="text-muted" />
        <span className="min-w-0 truncate" title={project.name}>
          {project.name}
        </span>
      </p>
      <ul className={cn('m-0 flex list-none flex-col gap-0.5 p-0', sheet && 'border-t border-line pt-1')}>
        {tabs.map((t) => {
          const views = viewsOf(t.id)
          const here = active === t.id && (t.id !== 'travail' || work)
          const current = here && views ? subView : null
          return (
            <li key={t.id}>
              <a href={t.href} aria-current={active === t.id && !current && !(t.id === 'travail' && work) ? 'page' : undefined} className={cn(link, active === t.id ? on : off)}>
                <span className="flex min-w-0 items-center gap-2">
                  <TabIcon id={t.id} />
                  <span>{t.label}</span>
                </span>
                {t.count !== undefined && (
                  <Count tone="plain" size="wide" className={tabCountTone(t.id)} aria-label={tabCountLabel(t.id, t.count)}>
                    {t.count}
                  </Count>
                )}
              </a>
              {views && (
                <ul aria-label={views.label} className="m-0 mt-0.5 ml-4 flex list-none flex-col gap-0.5 border-l border-line p-0 pl-2">
                  {views.views.map(([v, label]) => (
                    <li key={v}>
                      <a
                        href={viewHref(views.base, v, views.first)}
                        aria-current={current === v ? 'page' : undefined}
                        className={cn(link, 'min-h-8 py-1 text-[length:var(--sl-text-small)]', current === v ? on : 'text-muted hover:bg-sunken hover:text-ink')}
                      >
                        <span>{label}</span>
                        {sheet && current === v && <IconCheck size={16} stroke={2} aria-hidden="true" className="shrink-0 text-accent" />}
                      </a>
                    </li>
                  ))}
                  {t.id === 'travail' && other && (
                    <li>
                      <a href={other.href} className={cn(link, 'min-h-8 py-1 text-[length:var(--sl-text-small)] text-muted hover:bg-sunken hover:text-ink')}>
                        {other.label}
                      </a>
                    </li>
                  )}
                </ul>
              )}
            </li>
          )
        })}
      </ul>
    </section>
  )
}

/**
 * Favoris (enregistrés pour la personne, sur tous ses appareils ; réordonnables par glisser) et
 * récents (les cinq derniers écrans de ce navigateur).
 */
export function Places({ currentHref }: { currentHref: string }) {
  useHashTick()
  const qc = useQueryClient()
  const favs = useQuery(favoritesQuery)
  const [recents, setRecents] = useState<Place[]>(readRecents)
  // Liste des projets lisibles : demandée dès qu'un récent porte un projet, qui ne s'affiche
  // qu'une fois cette liste connue (fuite du 13/12, 1.0.9)
  const projects = useQuery({ queryKey: ['projects'], queryFn: api.projects, enabled: recents.some((r) => r.key.includes(':')), staleTime: 60_000 })
  const [dragging, setDragging] = useState<string | null>(null)
  useEffect(() => {
    const sync = () => setRecents(readRecents())
    window.addEventListener('setline-recents', sync)
    window.addEventListener('storage', sync)
    return () => {
      window.removeEventListener('setline-recents', sync)
      window.removeEventListener('storage', sync)
    }
  }, [])
  const order = useMutation({
    mutationFn: (ids: string[]) => api.favorites.order(ids),
    onSuccess: (list) => qc.setQueryData(['favorites'], list),
    onError: (e: Error) => toast.error(e.message),
  })
  const remove = useMutation({
    mutationFn: (id: string) => api.favorites.remove(id),
    onSuccess: (list) => qc.setQueryData(['favorites'], list),
    onError: (e: Error) => toast.error(e.message),
  })
  const pinned = (favs.data ?? []).map((f) => ({ f, place: favoritePlace(f) })).filter((x): x is { f: (typeof x)['f']; place: Place } => x.place !== null)
  const pinnedKeys = new Set(pinned.map((x) => x.place.key))
  const seenProjects = new Set<string>()
  const recent = readableRecents(recents, projects.data ? readableIds(projects.data) : null)
    .filter((r) => !pinnedKeys.has(r.key) && r.href !== currentHref)
    .filter((r) => {
      // Projets seulement (#311, USA-11) : les écrans sont déjà dans le menu ; une entrée par
      // projet, la dernière vue ouverte suffit
      if (!r.detail) return false
      if (seenProjects.has(r.detail)) return false
      seenProjects.add(r.detail)
      return true
    })
    .slice(0, 3)
  const drop = (e: DragEvent, target: string) => {
    e.preventDefault()
    if (!dragging || dragging === target) return
    const ids = pinned.map((x) => x.f.id).filter((id) => id !== dragging)
    ids.splice(ids.indexOf(target), 0, dragging)
    setDragging(null)
    order.mutate(ids)
  }
  if (!pinned.length && !recent.length) return null
  return (
    <div className="flex flex-col gap-3">
      {pinned.length > 0 && (
        <section aria-labelledby="menu-favoris" className="flex flex-col gap-0.5">
          <p id="menu-favoris" className="m-0 px-3 text-[length:var(--sl-text-min)] font-semibold tracking-[0.06em] text-muted uppercase">{tr('Favoris')}</p>
          <ul className="m-0 flex list-none flex-col gap-0.5 p-0">
            {pinned.map(({ f, place }, i) => (
              <RowMenu
                key={f.id}
                actions={[
                  { heading: place.detail ? `${place.label} · ${place.detail}` : place.label },
                  { label: tr('Ouvrir'), onSelect: () => (window.location.hash = place.href) },
                  { label: tr('Monter'), disabled: i === 0, onSelect: () => order.mutate(swap(pinned.map((x) => x.f.id), i, i - 1)) },
                  { label: tr('Descendre'), disabled: i === pinned.length - 1, onSelect: () => order.mutate(swap(pinned.map((x) => x.f.id), i, i + 1)) },
                  'separator',
                  { label: tr('Retirer des favoris'), onSelect: () => remove.mutate(f.id) },
                ]}
              >
              <li
                draggable
                onDragStart={() => setDragging(f.id)}
                onDragEnd={() => setDragging(null)}
                onDragOver={(e) => e.preventDefault()}
                onDrop={(e) => drop(e, f.id)}
                className={cn('group flex items-center rounded-ui-sm', dragging === f.id && 'opacity-50')}
              >
                <a href={place.href} aria-current={place.href === currentHref ? 'page' : undefined} className={cn(link, 'min-w-0 flex-1', place.href === currentHref ? on : off)}>
                  <span className="min-w-0 truncate">
                    <span aria-hidden="true" className="mr-1.5 text-swell">
                      ★
                    </span>
                    {place.label}
                    {place.detail && <span className="text-muted"> · {place.detail}</span>}
                  </span>
                </a>
                <button
                  type="button"
                  aria-label={tr('Retirer des favoris : {label}{v}', { label: place.label, v: place.detail ? ` · ${place.detail}` : '' })}
                  title={tr('Retirer des favoris')}
                  onClick={() => remove.mutate(f.id)}
                  className="invisible shrink-0 rounded-ui-sm px-1.5 text-muted group-hover:visible [@media(hover:none)]:visible hover:text-ink focus:visible"
                >
                  ×
                </button>
              </li>
              </RowMenu>
            ))}
          </ul>
        </section>
      )}
      {recent.length > 0 && (
        <section aria-labelledby="menu-recents" className="flex flex-col gap-0.5">
          <p id="menu-recents" className="m-0 px-3 text-[length:var(--sl-text-min)] font-semibold tracking-[0.06em] text-muted uppercase">{tr('Récents')}</p>
          <ul className="m-0 flex list-none flex-col gap-0.5 p-0">
            {recent.map((r) => (
              <li key={r.key}>
                <a href={r.href} className={cn(link, 'text-muted hover:bg-sunken hover:text-ink')}>
                  <span className="min-w-0 truncate">
                    {r.detail ? `${r.detail} · ` : ''}
                    {r.label}
                  </span>
                </a>
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  )
}
