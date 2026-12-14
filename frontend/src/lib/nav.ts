/**
 * Menu par usage (arbitrage du 29 octobre, A5, option B ; audit du 28 octobre, UX-005 à UX-007).
 *
 * La fonction se lit seule (rc.14, marque discrète : plus de signature surf dans le menu).
 * Chaque profil a ses destinations fréquentes en tête ; le reste de ce qu'il peut ouvrir est
 * dans « Explorer », l'administration dans son propre groupe. Le menu ne donne aucun droit :
 * il ne montre que les pages autorisées, et le serveur reste l'arbitre.
 *
 * Menus selon l'usage réel (P7, 0.6.5) : Achats, Qualité des données et Compétences ne restent
 * au menu que pour qui s'en sert. « Affiché » n'est pas « autorisé » : une page retirée du menu
 * reste dans `more`, que la palette de commandes garde (Ctrl K), comme son adresse directe.
 * Module pur : `Shell`, la palette de commandes et la visite guidée lisent la même liste.
 */
import type { Me, Role } from '../api'
import { isShown } from './modules'
import type { Page } from './router'
import { tr } from './i18n'

export type Profile = 'direction' | 'manager' | 'contributor' | 'reader' | 'external'

export interface NavItem {
  id: Page
  label: string
  /** Signature affichée en petites capitales à côté de la fonction ; plus de mot surf depuis la rc.14 (marque discrète) */
  sig?: string
}

export interface Nav {
  profile: Profile
  main: NavItem[]
  explore: NavItem[]
  admin: NavItem[]
  /** Écran d'arrivée après la connexion */
  home: Page
  /** Pages autorisées que le menu ne montre pas (P7) : la palette de commandes les garde */
  more: NavItem[]
  /** Demandes en cours déposées par la personne (N41) */
  openRequests?: boolean
}

type Who = Pick<Me, 'account_type' | 'is_member' | 'is_admin' | 'can_arbitrate' | 'can_read_peak' | 'can_read_committees' | 'platform_admin'> & {
  top_role?: Role | null
  in_team?: boolean
  has_open_requests?: boolean
  /** Gère ou lit les marchés, ou lit un projet passé sur un marché (P7, calculé par le serveur) */
  reads_procurement?: boolean
  /** Compétences saisies pour la personne (P7) */
  has_skills?: boolean
}

export function profileOf(me: Who): Profile {
  if (me.account_type === 'vendor') return 'external'
  if (me.can_arbitrate || me.is_admin || me.top_role === 'pilot') return 'direction'
  if (me.top_role === 'manager') return 'manager'
  if (me.top_role === 'contributor') return 'contributor'
  return me.is_member ? 'reader' : 'external'
}

const ITEMS: Record<string, NavItem> = {
  map: { id: 'map', label: tr('Panorama') },
  portfolio: { id: 'portfolio', label: tr('Projets') },
  lineup: { id: 'lineup', label: tr('Demandes') },
  peak: { id: 'peak', label: tr('Arbitrage') },
  teams: { id: 'teams', label: tr('Équipes') },
  skills: { id: 'skills', label: tr('Compétences') },
  committees: { id: 'committees', label: tr('Comités') },
  plan: { id: 'plan', label: tr('Plan pluriannuel') },
  planning: { id: 'planning', label: tr('Planning') },
  agenda: { id: 'agenda', label: tr('Agenda') },
  procurement: { id: 'procurement', label: tr('Achats et marchés') },
  quality: { id: 'quality', label: tr('Qualité des données') },
  crew: { id: 'crew', label: tr('Équipe et droits') },
  setup: { id: 'setup', label: tr('Réglages') },
  feedback: { id: 'feedback', label: tr('Retours') },
  platform: { id: 'platform', label: tr('Plateforme') },
}

/**
 * Le tableau de bord porte un seul nom (retour du 1er novembre : « Mon suivi », « À suivre » et
 * « Mon tableau de bord » désignaient le même écran) ; « Mon travail » pour qui exécute. Depuis la
 * 0.1.18, c'est l'accueil de tous les profils (accueil unique, revue du design).
 */
const dashboard = (label: string): NavItem => ({ id: 'dashboard', label })

/** Pages réservées aux membres de l'organisation (ni invités ni prestataires). */
const MEMBERS: Page[] = ['map', 'lineup', 'plan', 'procurement', 'quality', 'skills']

/** Rôles qui modifient au moins un projet (fiche, planning : responsable et au-dessus) */
const EDITORS: Role[] = ['manager', 'pilot', 'admin']

/**
 * Au menu seulement pour qui s'en sert (P7, 0.6.5) ; ailleurs, la page reste ouverte selon les
 * droits. Achats : qui gère ou lit un marché ; Qualité : qui modifie au moins un projet ;
 * Compétences : responsables et direction, et qui a des compétences saisies.
 */
function listed(id: Page, me: Who, profile: Profile): boolean {
  if (id === 'procurement') return Boolean(me.reads_procurement)
  if (id === 'quality') return me.is_admin || EDITORS.includes(me.top_role as Role)
  if (id === 'skills') return profile === 'direction' || profile === 'manager' || Boolean(me.has_skills)
  return true
}


/**
 * `small` : mode « Petite équipe » de la démonstration (1.1.1) : Mon travail, Projets, Planning et
 * Demandes, rien à explorer ; l'administration garde son groupe, la palette toutes les pages.
 */
export function navFor(me: Who, hidden: Set<string> = new Set(), small = false): Nav {
  const profile = profileOf(me)
  const pick = (...ids: string[]) => ids.map((id) => ITEMS[id])
  // Sans gestion de projets (lot EA), l'accueil n'a plus de tâches : c'est un suivi
  const myWork = hidden.has('work') ? tr('Tableau de bord') : tr('Mon travail')
  let main: NavItem[]
  let explore: NavItem[]
  if (small && profile !== 'external') {
    main = [dashboard(myWork), ...pick('portfolio', 'planning', 'lineup')]
    explore = []
  } else switch (profile) {
    case 'direction':
      // Accueil unique (0.1.18) : le tableau de bord en tête ; la Vue d'ensemble (carte, tableau,
      // sites) passe dans « Explorer », sa synthèse vit dans « Mon portefeuille »
      main = [dashboard(tr('Tableau de bord')), ...pick('portfolio', 'lineup', 'peak', 'plan', 'planning')]
      explore = pick('map', 'committees', 'teams', 'skills', 'agenda', 'procurement', 'quality')
      break
    case 'manager':
      main = [dashboard(tr('Tableau de bord')), ...pick('portfolio', 'planning', 'teams', 'agenda', 'lineup')]
      explore = pick('peak', 'map', 'plan', 'skills', 'procurement', 'quality')
      break
    case 'contributor':
      main = [dashboard(myWork), ...pick('portfolio', 'planning', 'teams', 'agenda', 'lineup')]
      explore = pick('peak', 'map', 'plan', 'skills', 'procurement', 'quality')
      break
    case 'reader':
      // Qualité des données n'ouvre que des projets modifiables : rien pour une lectrice
      main = [dashboard(tr('Tableau de bord')), { ...ITEMS.lineup, label: tr('Mes demandes') }, ITEMS.portfolio]
      explore = pick('map', 'committees', 'plan', 'agenda', 'procurement')
      break
    default:
      main = [dashboard(myWork), ITEMS.portfolio, ITEMS.planning, ITEMS.agenda]
      explore = []
  }
  // Module masqué (lot V) : même règle que l'accueil, les premiers pas et l'aide (lib/modules)
  const shown = (i: NavItem) => isShown({ page: i.id }, hidden)
  const allowed = (i: NavItem) => shown(i) && (me.is_member || !MEMBERS.includes(i.id)) && (i.id !== 'peak' || me.can_arbitrate || me.can_read_peak) && (i.id !== 'committees' || Boolean(me.can_read_committees)) && (i.id !== 'teams' || (me.is_member && (me.in_team || me.can_arbitrate)))
  const admin = [...(me.is_admin ? pick('crew', 'setup', 'feedback') : []), ...(me.platform_admin ? [ITEMS.platform] : [])]
  const onMenu = (i: NavItem) => listed(i.id, me, profile)
  return {
    profile,
    main: main.filter(allowed),
    explore: explore.filter((i) => allowed(i) && onMenu(i)),
    more: explore.filter((i) => allowed(i) && !onMenu(i)),
    admin,
    // Un seul accueil : le tableau de bord ; une lectrice invitée, qui n'en a pas, arrive sur les projets
    home: profile === 'reader' && !me.is_member ? 'portfolio' : 'dashboard',
    openRequests: Boolean(me.has_open_requests),
  }
}

/**
 * Pages de la palette de commandes (Ctrl K) : toutes les pages autorisées, celles du menu, celles
 * qu'il ne montre pas à la personne (P7) et celles qui n'y figurent jamais (aide, notifications…).
 * Un module coupé n'y paraît pas (P11) : le menu l'a déjà retiré.
 */
export function palettePages(me: Who, hidden: Set<string> = new Set(), designSystem = false): NavItem[] {
  const nav = navFor(me, hidden)
  return [
    ...nav.main,
    ...nav.explore,
    ...nav.more,
    ...nav.admin,
    ...(me.is_member ? [{ id: 'new', label: tr('Nouveau projet') } as NavItem, { id: 'import', label: tr('Importer un planning') } as NavItem] : []),
    { id: 'notifications', label: tr('Notifications') },
    { id: 'exchanges', label: tr('Mes échanges') },
    { id: 'help', label: tr('Aide') },
    ...(designSystem ? [{ id: 'design', label: tr('Design system') } as NavItem] : []),
  ]
}

/** Libellé complet d'une entrée, pour la recherche et les annonces : « Arbitrage ». */
export const fullLabel = (i: NavItem) => (i.sig ? `${i.label} · ${i.sig}` : i.label)

/**
 * Troisième bouton de la barre du bas, au téléphone (retour du 12 novembre) : ce qu'un profil
 * ouvre le plus souvent, toujours au même endroit pour lui. « À traiter » passe en cloche dans
 * la barre du haut, avec son compte : une alerte se voit quand il y a quelque chose.
 */
const THIRD: Record<Profile, Page[]> = {
  direction: ['committees', 'agenda', 'planning'],
  manager: ['agenda', 'planning'],
  contributor: ['agenda', 'planning'],
  // Une élue ou une DGS lit les comités ; une demandeuse suit ses demandes
  reader: ['committees', 'lineup', 'agenda'],
  external: ['agenda', 'planning'],
}

export function thirdTab(nav: Nav): NavItem | null {
  const all = [...nav.main, ...nav.explore]
  // Référent métier ou demandeur qui gère aussi des projets (N41, 0.2.4) : tant qu'une de ses
  // demandes est en cours, « Demandes » passe en troisième bouton
  const order: Page[] = nav.openRequests && nav.profile !== 'reader' ? ['lineup', ...THIRD[nav.profile]] : THIRD[nav.profile]
  for (const id of order) {
    const item = all.find((i) => i.id === id)
    if (item) return item
  }
  return null
}
