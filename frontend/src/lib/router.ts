import { useEffect, useState } from 'react'
import { tr } from './i18n'

export type Page =
  | 'dashboard'
  | 'perimeter'
  | 'portfolio'
  | 'map'
  | 'lineup'
  | 'request'
  | 'meeting'
  | 'notifications'
  | 'exchanges'
  | 'project'
  | 'project-plan'
  | 'project-board'
  | 'project-agile'
  | 'project-lots'
  | 'planning'
  | 'plan'
  | 'peak'
  | 'workshop'
  | 'decisions'
  | 'new'
  | 'import'
  | 'crew'
  | 'feedback'
  | 'design'
  | 'help'
  | 'quality'
  | 'setup'
  | 'procurement'
  | 'sessions'
  | 'platform'
  | 'share'
  | 'agenda'
  | 'teams'
  | 'team'
  | 'skills'
  | 'approvals'
  | 'committees'
  | 'authorize'

export interface Route {
  page: Page
  /** Identifiant du projet pour la page « project ». */
  id?: string
}

/** Entrées de navigation (la fiche projet s'ouvre depuis le portefeuille). */
export interface RouteEntry {
  id: Page
  path: string
  label: string
  adminOnly?: boolean
  hidden?: boolean
  /** Réservée à qui peut arbitrer (pilotes, administration) */
  arbitrate?: boolean
  /** Réservée aux membres de l'organisation (ni invités ni prestataires) */
  members?: boolean
  /** Réservée aux opérateurs de la plateforme */
  platform?: boolean
  /** Outil plein écran (0.7.2, lot 1) : le cadre ne borne pas sa largeur. Liste vide à ce jour :
   *  tous les écrans ont la largeur de page ; un ajout se justifie dans le plan de la version. */
  wide?: boolean
}

const allRoutes: RouteEntry[] = [
  { id: 'dashboard', path: '#/tableau-de-bord', label: tr('Tableau de bord') },
  { id: 'portfolio', path: '#/', label: tr('Projets') },
  { id: 'map', path: '#/carte', label: tr('Panorama'), members: true },
  // Vue du périmètre d'un décideur (A1, 0.3.0) : sans entrée de menu, ouverte depuis l'accueil et le portefeuille
  { id: 'perimeter', path: '#/perimetre', label: tr('Mon périmètre'), members: true, hidden: true },
  { id: 'lineup', path: '#/demandes', label: tr('Demandes'), members: true },
  { id: 'planning', path: '#/planning', label: tr('Planning') },
  { id: 'agenda', path: '#/agenda', label: tr('Agenda') },
  { id: 'plan', path: '#/plan', label: tr('Plan pluriannuel'), members: true },
  { id: 'peak', path: '#/peak', label: tr('Arbitrage'), arbitrate: true },
  { id: 'teams', path: '#/equipes', label: tr('Équipes'), members: true },
  { id: 'skills', path: '#/competences', label: tr('Compétences'), members: true },
  // Semaines de temps à valider (0.4.3) : ouvert par la carte du tableau de bord et le rappel
  { id: 'approvals', path: '#/temps/valider', label: tr('Temps à valider'), members: true, hidden: true },
  { id: 'committees', path: '#/comites', label: tr('Comités'), members: true },
  { id: 'workshop', path: '#/atelier', label: tr('Atelier de décision'), arbitrate: true, hidden: true },
  { id: 'decisions', path: '#/decisions', label: tr('Historique des arbitrages'), arbitrate: true, hidden: true },
  { id: 'new', path: '#/nouveau', label: tr('Nouveau projet'), hidden: true },
  { id: 'import', path: '#/import', label: tr('Importer un planning (Excel, CSV, MS Project)'), hidden: true },
  { id: 'crew', path: '#/equipage', label: tr('Équipe et droits'), adminOnly: true },
  { id: 'notifications', path: '#/notifications', label: tr('Notifications'), hidden: true },
  { id: 'exchanges', path: '#/echanges', label: tr('Mes échanges'), hidden: true },
  { id: 'procurement', path: '#/achats', label: tr('Achats et marchés'), members: true },
  { id: 'quality', path: '#/qualite', label: tr('Qualité des données'), members: true },
  { id: 'setup', path: '#/parametrage', label: tr('Réglages'), adminOnly: true },
  { id: 'platform', path: '#/plateforme', label: tr('Plateforme · Organisations'), platform: true },
  { id: 'feedback', path: '#/retours', label: tr('Retours'), adminOnly: true },
  { id: 'sessions', path: '#/mes-sessions', label: tr('Mes sessions'), hidden: true },
  { id: 'help', path: '#/aide', label: tr('Aide') },
  // Autoriser une application (OAuth, 0.3.3) : ouvert par un assistant, hors du menu
  { id: 'authorize', path: '#/autoriser', label: tr('Autoriser une application'), hidden: true },
  { id: 'design', path: '#/design-system', label: tr('Design system') },
]

/** Le « Design system » n'est qu'un outil de développement : absent des versions livrées (rc.25, B-29). */
export const designSystemShown: boolean = import.meta.env.DEV

/** Entrées de navigation pour un mode donné (développement ou livraison). */
export const routesFor = (dev: boolean): RouteEntry[] => allRoutes.filter((r) => dev || r.id !== 'design')

export const routes: RouteEntry[] = routesFor(designSystemShown)

export const projectPath = (id: string) => `#/projets/${id}`
export const planPath = (id: string) => `#/projets/${id}/planning`
export const boardPath = (id: string) => `#/projets/${id}/kanban`
export const teamPath = (id: string) => `#/equipes/${id}`
export const meetingPath =(id: string) => `#/seances/${id}`
export const agilePath = (id: string) => `#/projets/${id}/agile`
export const lotsPath = (id: string) => `#/projets/${id}/lots`
/** Paramètres du projet (rc.27, option A) : fiche, équipe et droits, corbeille. */
export const settingsPath = (id: string) => `#/projets/${id}?onglet=parametres`
/** Corbeille du projet (lot DD) : rangée sous Paramètres depuis la rc.27, ouverte et montrée par cette adresse. */
export const trashPath = (id: string) => `#/projets/${id}?onglet=parametres&section=corbeille`
/** Projet de la page affichée (fiche, planning, Kanban, Scrum, lots), ou null. */
export function currentProjectId(hash = window.location.hash): string | null {
  const route = parse(hash)
  return route.page.startsWith('project') && route.id ? route.id : null
}

export function parse(hash: string): Route {
  const project = /^#\/projets\/([0-9a-f-]{36})(\/planning|\/kanban|\/agile|\/lots)?(\?.*)?$/i.exec(hash)
  if (project)
    return {
      page: project[2] === '/kanban' ? 'project-board' : project[2] === '/agile' ? 'project-agile' : project[2] === '/lots' ? 'project-lots' : project[2] ? 'project-plan' : 'project',
      id: project[1],
    }
  const demand = /^#\/demandes\/([0-9a-f-]{36})$/i.exec(hash)
  if (demand) return { page: 'request', id: demand[1] }
  const team = /^#\/equipes\/([0-9a-f-]{36})(\?.*)?$/i.exec(hash)
  if (team) return { page: 'team', id: team[1] }
  // Comité à suivre au téléphone (0.5.2) : « #/comites/…?presentation=1 »
  const committee = /^#\/comites\/([0-9a-f-]{36})(\?.*)?$/i.exec(hash)
  if (committee) return { page: 'committees', id: committee[1] }
  const meeting = /^#\/seances\/([0-9a-f-]{36})(\?.*)?$/i.exec(hash)
  if (meeting) return { page: 'meeting', id: meeting[1] }
  // Dossier partagé avec un externe : ouvert sans compte, par jeton et code reçu
  const share = /^#\/partage\/([A-Za-z0-9_-]{20,})$/.exec(hash)
  if (share) return { page: 'share', id: share[1] }
  // Les paramètres d'une adresse (« #/connexion?lien=expire ») ne changent pas la page
  const path = (hash || '#/').split('?')[0]
  return { page: routes.find((r) => r.path === path)?.id ?? 'portfolio' }
}

/** Paramètre d'une adresse par ancre : « #/import?projet=… » → hashParam('projet'). */
export function hashParam(name: string, hash = window.location.hash): string | null {
  const query = hash.split('?')[1]
  return query ? new URLSearchParams(query).get(name) : null
}

/** Écran d'une adresse, sans ses paramètres : « #/projets/…/planning?tache=… » → « #/projets/…/planning ». */
export const screenOf = (hash: string) => (hash || '#/').split('?')[0]

/**
 * Défilement d'un changement d'adresse (audit du 1er novembre, U03) :
 * - même écran, autre paramètre (fiche ouverte, vue, filtre) : on ne bouge pas ;
 * - nouvel écran : en haut ;
 * - Retour ou Suivant vers une entrée déjà vue : la position qu'elle avait.
 */
export function scrollTarget(prevHash: string, nextHash: string, saved: number | undefined): number | null {
  if (screenOf(prevHash) === screenOf(nextHash)) return null
  return saved ?? 0
}

const SEQ = 'setlineSeq'
let seqCounter = 0
/** Positions de chaque entrée, gardées aussi dans la session de l'onglet (1.0.5, cause de U03) :
 * un écran qui se recharge (module remplacé, lazyPage.loadOnce ; nouvelle version) vidait la
 * mémoire, et Retour ramenait en haut. Les 50 dernières entrées suffisent. */
const STORE = 'setline-positions'
const positions: Map<number, number> = (() => {
  try {
    const kept = JSON.parse(sessionStorage.getItem(STORE) ?? '[]') as [number, number][]
    return new Map(Array.isArray(kept) ? kept : [])
  } catch {
    return new Map()
  }
})()
function keepPositions() {
  try {
    sessionStorage.setItem(STORE, JSON.stringify([...positions].slice(-50)))
  } catch {
    // stockage indisponible : les positions restent en mémoire
  }
}
const entrySeq = (): number | undefined => (window.history.state as Record<string, unknown> | null)?.[SEQ] as number | undefined
function markEntry(): number {
  const seq = ++seqCounter + Date.now()
  try {
    window.history.replaceState({ ...(window.history.state ?? {}), [SEQ]: seq }, '')
  } catch {
    // historique indisponible
  }
  return seq
}

/** Une fois le contenu chargé, la page est assez haute pour revenir à `top` : on réessaie cinq
 * secondes au plus (1.0.3 : deux ne suffisaient pas à un téléphone lent ni à la CI chargée), et
 * l'on cède dès que la personne défile elle-même. La position est tenue jusqu'à ce que la hauteur
 * de la page ne bouge plus (une demi-seconde environ), ancrage du défilement coupé : sans cela, les
 * cartes qui finissent de se charger au-dessus faisaient glisser la page (1.1.4, U03 après un
 * rechargement : 300 → 585). */
const USER_SCROLL = ['wheel', 'touchstart', 'keydown', 'pointerdown'] as const
const STABLE_FRAMES = 30
function restore(top: number) {
  const started = performance.now()
  const root = document.documentElement
  const anchor = root.style.overflowAnchor
  root.style.overflowAnchor = 'none'
  let stopped = false
  let height = -1
  let stable = 0
  const stop = () => {
    if (stopped) return
    stopped = true
    root.style.overflowAnchor = anchor
    USER_SCROLL.forEach((name) => window.removeEventListener(name, stop))
  }
  USER_SCROLL.forEach((name) => window.addEventListener(name, stop, { passive: true }))
  const step = () => {
    if (stopped) return
    if (Math.abs(window.scrollY - top) > 2) window.scrollTo({ top })
    const reached = Math.abs(window.scrollY - top) <= 2
    stable = reached && root.scrollHeight === height ? stable + 1 : 0
    height = root.scrollHeight
    if (stable < STABLE_FRAMES && performance.now() - started < 5000) requestAnimationFrame(step)
    else stop()
  }
  requestAnimationFrame(step)
}

/** Document chargé par Retour ou Suivant (1.1.4, U03) : la page rechargée entre-temps (nouvelle
 * version vue au changement d'écran, module remplacé), l'entrée d'avant n'a plus son document et
 * Retour en charge un nouveau, sans hashchange. Une seule fois par document, quel que soit le
 * nombre d'écrans qui lisent la route. */
let loadChecked = false

/** Dernier changement d'adresse dont la position de départ est relevée (1.1.7, U03 sous charge) :
 * plusieurs écrans lisent la route et le premier remonte en haut ; les suivants ne doivent pas
 * relever cette position-là à la place de la vraie. */
let recorded: Event | null = null
function loadedByHistory(): boolean {
  try {
    const entry = performance.getEntriesByType('navigation')[0] as PerformanceNavigationTiming | undefined
    return entry?.type === 'back_forward'
  } catch {
    return false
  }
}

/** Routage minimal par ancre : suffisant pour le démonstrateur, sans dépendance. */
export function useRoute(): Route {
  const [route, setRoute] = useState<Route>(() => parse(window.location.hash))
  useEffect(() => {
    try {
      window.history.scrollRestoration = 'manual'
    } catch {
      // ancien navigateur
    }
    let current = entrySeq() ?? markEntry()
    let hash = window.location.hash
    if (!loadChecked) {
      loadChecked = true
      const saved = positions.get(current)
      if (saved && loadedByHistory()) restore(saved)
    }
    const onScroll = () => {
      // Rouvrir la même adresse remplace l'entrée de l'historique et efface son repère : on la
      // marque à nouveau, sans quoi Retour n'y retrouverait plus la position (U03, 0.1.20)
      if (entrySeq() === undefined) current = markEntry()
      positions.delete(current)
      positions.set(current, window.scrollY)
    }
    const onChange = (event: Event) => {
      // Position de l'entrée qu'on quitte, relevée au moment du départ : sous charge, l'événement
      // de défilement arrive après le changement d'adresse, et Retour ramenait en haut (U03)
      if (recorded !== event) {
        recorded = event
        positions.delete(current)
        positions.set(current, window.scrollY)
      }
      keepPositions()
      const known = entrySeq()
      const seq = known ?? markEntry()
      const top = scrollTarget(hash, window.location.hash, known === undefined ? undefined : positions.get(seq))
      current = seq
      if (screenOf(hash) !== screenOf(window.location.hash)) previous = hash
      hash = window.location.hash
      setRoute(parse(hash))
      if (top === 0) window.scrollTo({ top: 0 })
      else if (top !== null) restore(top)
    }
    window.addEventListener('scroll', onScroll, { passive: true })
    window.addEventListener('hashchange', onChange)
    window.addEventListener('pagehide', keepPositions)
    return () => {
      window.removeEventListener('scroll', onScroll)
      window.removeEventListener('hashchange', onChange)
      window.removeEventListener('pagehide', keepPositions)
    }
  }, [])
  return route
}

/**
 * Écran parent de chaque écran de détail (0.7.2, lot 3) : la flèche de retour s'en déduit, jamais
 * écrite à la main dans un écran. Les onglets d'un projet sont des frères : leur parent est la liste.
 */
const PARENT: Partial<Record<Page, Page>> = {
  request: 'lineup',
  team: 'teams',
  project: 'portfolio',
  'project-plan': 'portfolio',
  'project-board': 'portfolio',
  'project-agile': 'portfolio',
  'project-lots': 'portfolio',
  workshop: 'peak',
  decisions: 'peak',
  approvals: 'dashboard',
  perimeter: 'dashboard',
  new: 'portfolio',
  import: 'portfolio',
}

/** L'écran du menu dont un écran de détail dépend (barre du bas au téléphone, 0.7.4) */
export const parentPage = (page: Page): Page | undefined => PARENT[page]

/** Le parent d'un écran (adresse et nom), ou null pour un écran du menu. Un comité ouvert
 *  (« #/comites/… ») a pour parent la liste des comités. */
export type Parent = { href: string; label: string }

export function parentOf(route: Route): { href: string; label: string } | null {
  const page = route.page === 'committees' && route.id ? 'committees' : PARENT[route.page]
  const entry = page ? allRoutes.find((r) => r.id === page) : undefined
  if (!entry) return null
  // Une seule équipe ouvre directement sa fiche : le retour demande la liste (« ?liste »)
  return { href: route.page === 'team' ? `${entry.path}?liste` : entry.path, label: entry.label }
}

/** Écran plein largeur : le cadre ne pose pas la largeur de page (0.7.2, lot 1) */
export const isWide = (route: Route): boolean => allRoutes.some((r) => r.id === route.page && r.wide)

/** L'écran d'où l'on vient dans l'application (null à l'arrivée : lien partagé, favori, rechargement) */
let previous: string | null = null
export const previousScreen = () => previous

export function navigate(page: Page) {
  window.location.hash = routes.find((r) => r.id === page)?.path ?? '#/'
}

/** L'adresse avec (ou sans) « story= », les autres paramètres gardés (audit du 16/11) */
export function withStory(hash: string, story: string | null): string {
  const [path, query = ''] = hash.split('?')
  const params = new URLSearchParams(query)
  if (story) params.set('story', story)
  else params.delete('story')
  const rest = params.toString()
  return rest ? `${path}?${rest}` : path
}
