/**
 * Où l'on est et où l'on peut revenir (lots CB et CC) : vues d'un projet, favoris et récents.
 * Logique sans interface, testée à part.
 */
import type { Method } from '../api'
import { agilePath, boardPath, lotsPath, planPath, projectPath, routes, type Page } from './router'
import { tr } from './i18n'

export type ProjectView = 'synthese' | 'increments' | 'planning' | 'travail' | 'budget' | 'gouvernance' | 'echanges' | 'parametres'

/** Libellé court d'une vue, selon la méthode du projet. */
/** `risksOnly` : sans gouvernance ni instances (taille Équipe), l'onglet ne montre que les risques et en prend le nom. */
export function viewLabel(view: ProjectView, method: Method | null, vendor = false, risksOnly = false): string {
  if (view === 'gouvernance' && risksOnly) return tr('Risques')
  if (view === 'planning') return method === 'scrum' && !vendor ? tr('Frise') : tr('Planning')
  if (view === 'travail') return method === 'scrum' && !vendor ? tr('Sprints') : method === 'waterfall' && !vendor ? tr('Lots') : 'Kanban'
  return { synthese: tr('Synthèse'), increments: tr('Incréments'), budget: tr('Budget'), gouvernance: tr('Gouvernance'), echanges: vendor ? tr('Fichiers') : tr('Échanges'), parametres: tr('Paramètres') }[view]
}

/** Adresse d'une vue d'un projet. */
export function viewHref(id: string, view: ProjectView, method: Method | null, vendor = false): string {
  if (view === 'synthese') return projectPath(id)
  if (view === 'planning') return planPath(id)
  if (view === 'travail') return method === 'scrum' && !vendor ? agilePath(id) : method === 'waterfall' && !vendor ? lotsPath(id) : boardPath(id)
  return `${projectPath(id)}?onglet=${view}`
}

/** Onglet demandé par l'adresse ; les anciens liens (notifications, à traiter) ouvrent le bon onglet. */
export function tabFromHash(value?: string | null): Extract<ProjectView, 'synthese' | 'increments' | 'budget' | 'gouvernance' | 'echanges' | 'parametres'> {
  if (value === 'parametres' || value === 'equipe' || value === 'corbeille') return 'parametres'
  if (value === 'instances' || value === 'arbitrages' || value === 'risques' || value === 'gouvernance') return 'gouvernance'
  if (value === 'budget' || value === 'echanges' || value === 'increments') return value
  return 'synthese'
}

/** Vue d'un projet correspondant à une page de l'application (null hors d'un projet). */
export function viewOfPage(page: Page, tab?: string | null): ProjectView | null {
  if (page === 'project-plan') return 'planning'
  if (page === 'project-board' || page === 'project-agile' || page === 'project-lots') return 'travail'
  if (page === 'project') return tabFromHash(tab)
  return null
}

export interface Place {
  /** Clé stable : identifiant du projet et vue, ou page globale */
  key: string
  href: string
  label: string
  /** Second libellé discret (nom du projet pour une vue) */
  detail?: string
}

export const placeKey = (projectId: string | null, view: string) => (projectId ? `${projectId}:${view}` : view)

/** Un favori renvoyé par le serveur, prêt à afficher ; null si l'écran n'existe plus. */
export function favoritePlace(f: { project_id: string | null; project: string | null; method: Method | null; view: string; name?: string | null; query?: string | null }): Place | null {
  if (f.project_id) {
    const view = f.view as ProjectView
    return { key: placeKey(f.project_id, view), href: viewHref(f.project_id, view, f.method), label: viewLabel(view, f.method), detail: f.project ?? '' }
  }
  const route = routes.find((r) => r.id === f.view)
  if (!route) return null
  // Vue enregistrée (lot CM) : l'écran avec ses réglages, sous le nom choisi
  if (f.query) return { key: `${f.view}?${f.query}`, href: `${route.path}?${f.query}`, label: f.name || route.label }
  return { key: f.view, href: route.path, label: f.name || route.label }
}

export const RECENT_MAX = 5

/** Ajoute un écran en tête des récents, sans doublon, en gardant les cinq derniers. */
export function pushRecent(list: Place[], place: Place, max = RECENT_MAX): Place[] {
  return [place, ...list.filter((p) => p.key !== place.key)].slice(0, max)
}

/** Ancienne clé, commune au navigateur (jusqu'à la 1.0.8) : effacée dès qu'on la croise. */
const LEGACY = 'setline-recents'
/** Derniers choix des listes déroulantes (`lib/combobox.ts`) : identifiants seulement, oubliés avec les récents. */
const CHOICES = 'setlines.recent.'

/**
 * Personne à qui appartiennent les récents (organisation et identifiant), ou null sans session.
 * Fuite du 13 décembre (vérification de la 1.0.8) : sur un navigateur partagé, la personne
 * suivante voyait les noms des projets ouverts par la précédente. Les récents sont rangés sous
 * une clé propre à chaque personne et rien n'est lu tant que la personne n'est pas connue.
 */
let owner: string | null = null

const store = () => (owner ? `${LEGACY}:${owner}` : null)

export function setRecentsOwner(next: string | null): void {
  owner = next
  try {
    // Ancienne clé commune, et récents d'une autre personne restés là sans déconnexion (session
    // expirée, connexion unique qui recharge la page) : seuls ceux de la personne connue restent
    const own = store()
    const keys = Array.from({ length: localStorage.length }, (_, i) => localStorage.key(i) ?? '')
    for (const k of keys) if (k === LEGACY || (k.startsWith(`${LEGACY}:`) && k !== own)) localStorage.removeItem(k)
    window.dispatchEvent(new Event('setline-recents'))
  } catch {
    /* navigation privée */
  }
}

/** Oublie les récents de toutes les personnes de ce navigateur (déconnexion, autre profil). */
export function clearRecents(): void {
  try {
    const keys = Array.from({ length: localStorage.length }, (_, i) => localStorage.key(i) ?? '')
    for (const k of keys) if (k === LEGACY || k.startsWith(`${LEGACY}:`) || k.startsWith(CHOICES)) localStorage.removeItem(k)
    window.dispatchEvent(new Event('setline-recents'))
  } catch {
    /* navigation privée */
  }
}

/** Récents de la personne connectée, dans ce navigateur (commodité locale : rien de partagé ni d'indispensable). */
export function readRecents(): Place[] {
  const key = store()
  if (!key) return []
  try {
    const raw = JSON.parse(localStorage.getItem(key) ?? '[]')
    // La console de la plateforme ne figure jamais dans les récents (déjà enregistrée par la rc.3)
    return Array.isArray(raw)
      ? raw.filter((p) => p && typeof p.key === 'string' && typeof p.href === 'string' && p.href.startsWith('#/') && p.key !== 'platform').slice(0, RECENT_MAX)
      : []
  } catch {
    return []
  }
}

function writeRecents(next: Place[]): void {
  const key = store()
  if (!key) return
  try {
    localStorage.setItem(key, JSON.stringify(next))
    window.dispatchEvent(new Event('setline-recents'))
  } catch {
    /* navigation privée : pas de récents */
  }
}

/** Projet d'un lieu récent (clé « projet:vue »), ou null pour un écran global */
const projectOfPlace = (place: Place): string | null => (place.key.includes(':') ? place.key.split(':')[0] : null)

/** Identifiants des projets lisibles, sous-projets compris, d'après la liste des projets */
export function readableIds(projects: { id: string; children?: unknown[] | null }[]): Set<string> {
  const ids = new Set<string>()
  const walk = (list: { id: string; children?: unknown[] | null }[]) => {
    for (const p of list) {
      ids.add(p.id)
      if (p.children?.length) walk(p.children as { id: string; children?: unknown[] | null }[])
    }
  }
  walk(projects)
  return ids
}

/**
 * Récents à montrer : seulement les projets que la personne lit encore (suivi, ajout de la
 * 1.0.8). `readable` vaut null tant que la liste n'est pas connue : aucun projet n'est montré,
 * même un instant (1.0.9) ; les écrans globaux restent.
 */
export function readableRecents(list: Place[], readable: Set<string> | null): Place[] {
  return list.filter((p) => {
    const id = projectOfPlace(p)
    return id === null || (readable !== null && readable.has(id))
  })
}

/** Oublie un projet devenu introuvable pour la personne (ouvert, il répond « introuvable »). */
export function forgetProject(id: string): void {
  writeRecents(readRecents().filter((p) => projectOfPlace(p) !== id))
}

export function rememberRecent(place: Place): Place[] {
  if (!store()) return []
  const next = pushRecent(readRecents(), place)
  writeRecents(next)
  return next
}
