/**
 * Démonstration en deux temps (1.1.1, découpage « A » du 13/12, `docs/etudes/preparation-1.1.md`).
 * Module pur : deux questions simples (public ou privé, petite équipe ou toute l'organisation)
 * mènent au bon jeu et au bon profil, avec un parcours de dix minutes. La petite équipe s'ouvre
 * dans le mode « Petite équipe » (menu réduit : Mon travail, Projets, Planning, Demandes ; le
 * Kanban et les temps dans le projet et dans « Ma semaine ») ; elle passe au mode complet sur les
 * mêmes données, sans rien ressaisir. « Tous les profils » garde l'entrée d'avant.
 */
import type { Persona } from '../api'
import { tr } from './i18n'
import { isShown, type DemoMode } from './modules'

export type Sector = 'public' | 'private'
export type Reach = 'team' | 'organisation'
export type PathKey = `${Sector}-${Reach}`

export interface PathStep {
  label: string
  detail: string
  /** Écran à ouvrir ; vide : l'étape est un geste (passer au mode complet) */
  link?: string
}

export interface DemoPath {
  key: PathKey
  /** Personne de la démonstration qui porte le parcours */
  person: string
  /** Mode d'affichage pour ce visiteur (« Essayer un réglage ») ; null : celui de l'organisation */
  mode: DemoMode | null
  steps: PathStep[]
}

/** Dernière étape de la petite équipe : la montée vers le mode complet, sans ressaisie */
export const FULL_STEP: PathStep = {
  label: tr('Passer au mode complet'),
  detail: tr('Les mêmes projets, avec le portefeuille, l’arbitrage et le plan pluriannuel : rien à ressaisir.'),
}

const teamSteps = (requests: string): PathStep[] => [
  { label: tr('Mon travail'), detail: tr('Vos tâches, en retard puis à venir, et ce qui attend une réponse.'), link: '#/tableau-de-bord' },
  { label: tr('Projets'), detail: tr('Ouvrez un projet : sa fiche, puis son Kanban, une carte par tâche.'), link: '#/' },
  { label: tr('Planning'), detail: tr('Décalez une tâche : celles qui la suivent se décalent avec elle.'), link: '#/planning' },
  { label: tr('Demandes'), detail: requests, link: '#/demandes' },
  { label: tr('Temps passés'), detail: tr('Dans « Ma semaine », un appui : une demi-journée ; deux : la journée.'), link: '#/tableau-de-bord' },
  FULL_STEP,
]

export const DEMO_PATHS: Record<PathKey, DemoPath> = {
  'public-team': {
    key: 'public-team',
    person: 'Claire Morel',
    mode: 'petite',
    steps: teamSteps(tr('Une demande des services entre ; acceptée, elle devient un projet.')),
  },
  'private-team': {
    key: 'private-team',
    person: 'Camille Morel',
    mode: 'petite',
    steps: teamSteps(tr('Une demande de client entre ; acceptée, elle devient un chantier.')),
  },
  'public-organisation': {
    key: 'public-organisation',
    person: 'Sophie Garnier',
    mode: null,
    steps: [
      { label: tr('Tableau de bord'), detail: tr('Ce qui a changé cette semaine et ce qui attend une décision.'), link: '#/tableau-de-bord' },
      { label: tr('Panorama'), detail: tr('Tout le portefeuille d’un coup d’œil, par direction et par état.'), link: '#/carte' },
      { label: tr('Arbitrage'), detail: tr('La capacité des équipes face aux projets : où ça déborde, que décaler.'), link: '#/peak' },
      { label: tr('Plan pluriannuel'), detail: tr('Les projets sur plusieurs années, avec leurs montants.'), link: '#/plan' },
      { label: tr('Demandes'), detail: tr('Les demandes des directions, notées et classées avant l’arbitrage.'), link: '#/demandes' },
    ],
  },
  'private-organisation': {
    key: 'private-organisation',
    person: 'Olivier Marchand',
    mode: null,
    steps: [
      { label: tr('Tableau de bord'), detail: tr('Ce qui a changé cette semaine et ce qui attend une décision.'), link: '#/tableau-de-bord' },
      { label: tr('Projets'), detail: tr('Les projets clients par filiale, avec chiffre d’affaires et marge.'), link: '#/' },
      { label: tr('Panorama'), detail: tr('Tout le portefeuille d’un coup d’œil, par filiale et par état.'), link: '#/carte' },
      { label: tr('Arbitrage'), detail: tr('La capacité des équipes face aux projets : où ça déborde, que décaler.'), link: '#/peak' },
      { label: tr('Demandes'), detail: tr('Les demandes notées et classées, jusqu’au comité.'), link: '#/demandes' },
    ],
  },
}

/** Personne qui porte un parcours, parmi les profils proposés (absente : le parcours ne se propose pas) */
export function pathPersona(list: Persona[], key: PathKey): Persona | undefined {
  return list.find((p) => p.user.name === DEMO_PATHS[key].person && p.account_type === 'member')
}

/** Parcours proposés : ceux dont la personne est dans la démonstration (et dans sa langue) */
export function availablePaths(list: Persona[]): PathKey[] {
  return (Object.keys(DEMO_PATHS) as PathKey[]).filter((k) => pathPersona(list, k))
}

/** Étapes à montrer : celles dont l'écran est affiché dans le mode en cours */
export function shownSteps(path: DemoPath, hidden: Set<string>): PathStep[] {
  return path.steps.filter((s) => !s.link || isShown({ link: s.link }, hidden))
}

const KEY = 'setlines.demo-path'

/** Parcours choisi à l'entrée, gardé dans le navigateur le temps de la visite */
export function demoPath(): DemoPath | null {
  try {
    const v = localStorage.getItem(KEY)
    return v && v in DEMO_PATHS ? DEMO_PATHS[v as PathKey] : null
  } catch {
    return null
  }
}

export function setDemoPath(key: PathKey | null) {
  try {
    if (key) localStorage.setItem(KEY, key)
    else localStorage.removeItem(KEY)
  } catch {
    /* navigation privée : le parcours ne dure que la page */
  }
}
