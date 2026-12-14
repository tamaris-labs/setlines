/**
 * Fonctions de l'organisation : usage (lot EA, rc.12) et taille (lot V).
 *
 * Deux interrupteurs disent l'usage : Pilotage (vue d'ensemble, arbitrage, plan pluriannuel,
 * notation) et Gestion de projets (planning détaillé, Kanban et lots, sprints, temps passés).
 * Ils donnent trois configurations : Projets, Pilotage seul, Complet. La taille (Équipe,
 * Structure, Portefeuille) allège ensuite ce que l'usage montre. Même règle que le serveur
 * (app/organisation/modules.py). Sans gestion de projets, la fiche projet reste entière.
 *
 * Masquer un module le retire des menus, des onglets et de la recherche ; aucune donnée n'est
 * supprimée, aucun droit ne change. En démonstration, chaque visiteur choisit son mode pour
 * lui seul (gardé dans son navigateur) : la démo est partagée, le réglage de l'organisation
 * changerait pour tout le monde.
 */
import { useEffect, useState } from 'react'
import { tr } from './i18n'

export type ModuleId =
  | 'instances'
  | 'map'
  | 'sprints'
  | 'agile_scale'
  | 'peak'
  | 'plan'
  | 'procurement'
  | 'budget_detail'
  | 'scoring'
  | 'planning'
  | 'planning_multi'
  | 'work'
  | 'time'
  | 'teams'
  | 'governance'
  | 'skills'
  | 'absence_import'
  | 'compliance'
  | 'code_link'
  | 'absence_feed'
  | 'entity_margin'
  | 'pptx'
  | 'ai_actions'
  | 'deputy'
  | 'org_groups'
/** Nom d'une fonction, pour dire laquelle n'est pas activée (audit 0.1.9) */
export const MODULE_NAME: Partial<Record<ModuleId, string>> = {
  instances: tr('Instances'),
  map: tr('Panorama'),
  sprints: tr('Sprints'),
  agile_scale: tr('Agile à l’échelle'),
  peak: tr('Arbitrage'),
  plan: tr('Plan pluriannuel'),
  procurement: tr('Achats'),
  budget_detail: tr('Budget détaillé'),
  scoring: tr('Notation des demandes'),
  planning: tr('Planning'),
  planning_multi: tr('Gantt multi-projets'),
  work: tr('Kanban et lots'),
  time: tr('Temps passés'),
  teams: tr('Équipes'),
  governance: tr('Gouvernance'),
  skills: tr('Compétences'),
  absence_import: tr('Import des absences'),
  compliance: tr('Conformité'),
  absence_feed: tr('Synchronisation des absences'),
  entity_margin: tr('Chiffre d’affaires et marge par entité'),
  pptx: tr('Export PowerPoint'),
  ai_actions: tr('Propositions de l’assistant'),
  deputy: tr('Suppléance pendant une absence'),
  org_groups: tr('Mutualisation entre organisations'),
}

export type Preset = 'equipe' | 'structure' | 'portefeuille'
export type Usage = 'projets' | 'pilotage' | 'complet'

/**
 * Taille présélectionnée à la création : selon le nombre de personnes s'il est donné (jusqu'à 20
 * Équipe, jusqu'à 150 Structure, au-delà Portefeuille, public comme privé), sinon Portefeuille pour
 * une collectivité et Équipe pour une entreprise. Mêmes seuils que le serveur (0.6.1, P1).
 */
export const defaultPreset = (sector: 'public' | 'private', headcount?: number | null): Preset => {
  if (headcount) return headcount <= 20 ? 'equipe' : headcount <= 150 ? 'structure' : 'portefeuille'
  return sector === 'public' ? 'portefeuille' : 'equipe'
}

export const PRESET_LABEL: Record<Preset, string> = { equipe: tr('Équipe'), structure: tr('Structure'), portefeuille: tr('Portefeuille') }

export const PRESET_HINT: Record<Preset, string> = {
  equipe: tr('Une petite équipe, une dizaine de projets : projets, planning et Kanban, risques, Mon travail, temps passés, échanges, demandes simples.'),
  structure: tr('Plusieurs équipes ou services : Équipe, plus les instances et comités, la vue d’ensemble, les équipes et les sprints.'),
  portefeuille: tr('Une direction, un bureau des projets, toute une organisation : tout, avec l’arbitrage de capacité, le plan pluriannuel, les achats et le budget détaillé.'),
}

/** Carte de connexion de la démonstration : les jeux en taille Équipe comptent quatre à six projets (audit rc.24, B-05 ; 0.1.14) */
export const LOGIN_PRESET_HINT: Record<Preset, string> = {
  ...PRESET_HINT,
  equipe: tr('Une petite équipe, quelques projets : projets, planning et Kanban, risques, Mon travail, temps passés, échanges, demandes simples.'),
}

/** Taille, réglage secondaire (lot EA) : ce qu'elle retire, quel que soit l'usage */
export const SIZE_HINT: Record<Preset, string> = {
  equipe: tr('L’essentiel : sans instances, comités, achats ni budget détaillé ; le pilotage garde la vue d’ensemble.'),
  structure: tr('Plusieurs équipes ou services : les instances, la vue d’ensemble et les sprints, sans arbitrage de capacité ni plan pluriannuel.'),
  portefeuille: tr('Tout ce que l’usage comprend, avec les achats et le budget détaillé.'),
}

export const USAGE_LABEL: Record<Usage, string> = { projets: tr('Projets'), pilotage: tr('Pilotage seul'), complet: tr('Complet') }

export const USAGE_HINT: Record<Usage, string> = {
  projets: tr('Gestion de projets seule : planning, Kanban et lots, sprints, Mon travail et temps passés, pour les équipes qui conduisent leurs projets.'),
  pilotage:
    tr('Pilotage seul : vue d’ensemble, arbitrage, plan pluriannuel et demandes notées, pour une direction dont les équipes exécutent dans un autre outil. Chaque fiche projet garde sa météo, ses jalons, son budget et ses risques.'),
  complet: tr('Les deux : de la demande au résultat, du portefeuille jusqu’à la tâche.'),
}

/** Modules masqués par taille (même table que le serveur, app/organisation/modules.py) */
export const PRESETS: Record<Preset, ModuleId[]> = {
  equipe: ['agile_scale', 'instances', 'planning_multi', 'map', 'peak', 'plan', 'procurement', 'budget_detail', 'scoring', 'teams', 'governance', 'skills', 'absence_import', 'compliance', 'deputy'],
  structure: ['agile_scale', 'peak', 'plan', 'procurement', 'budget_detail', 'scoring', 'skills', 'absence_import', 'deputy'],
  portefeuille: [],
}

/** Modules ajoutés après coup (0.1.8, 0.4.1, 0.4.3) : une organisation existante garde sa taille sans eux */
const LATER = new Set(['agile_scale', 'teams', 'governance', 'planning_multi', 'skills', 'absence_import', 'compliance', 'absence_feed', 'entity_margin', 'pptx', 'ai_actions', 'deputy', 'org_groups'])

/** Modules de chaque usage ; les autres (instances, achats, budget détaillé) sont communs */
const PILOTAGE: ModuleId[] = ['map', 'peak', 'plan', 'scoring']
const EXECUTION: ModuleId[] = ['planning', 'planning_multi', 'work', 'sprints', 'agile_scale', 'time', 'teams']
/** Ce qu'un usage actif montre toujours, quelle que soit la taille */
const CORE = { pilotage: ['map'], gestion: ['planning', 'work'] }

export const pilotageOn = (hidden: Set<string>) => PILOTAGE.some((m) => !hidden.has(m))
export const gestionOn = (hidden: Set<string>) => EXECUTION.some((m) => !LATER.has(m) && !hidden.has(m))

export function usageOf(hidden: Set<string>): Usage {
  const p = pilotageOn(hidden)
  return p && gestionOn(hidden) ? 'complet' : p ? 'pilotage' : 'projets'
}

export const usageSwitches = (u: Usage) => ({ pilotage: u !== 'projets', gestion: u !== 'pilotage' })

/** Modules masqués pour un usage, à partir d'une taille ou d'un réglage */
export function compose(pilotage: boolean, gestion: boolean, base: Iterable<string>): Set<string> {
  const hidden = new Set(base)
  for (const m of pilotage ? CORE.pilotage : []) hidden.delete(m)
  for (const m of pilotage ? [] : PILOTAGE) hidden.add(m)
  for (const m of gestion ? CORE.gestion : []) hidden.delete(m)
  for (const m of gestion ? [] : EXECUTION) hidden.add(m)
  return hidden
}

/** Au moins un des deux usages reste actif (le serveur refuse sinon) */
export const keepsOneUsage = (hidden: Set<string>) => pilotageOn(hidden) || gestionOn(hidden)

/** Montrer ou masquer un module, module par module ; null si cela couperait les deux usages */
export function toggleModule(hidden: Set<string>, id: string, show: boolean): Set<string> | null {
  const next = new Set(hidden)
  if (show) next.delete(id)
  else next.add(id)
  return keepsOneUsage(next) ? next : null
}

/** Modules qu'une taille montre depuis (0.1.20, D6) : une organisation réglée avant les garde masqués */
const SHOWN_SINCE: Partial<Record<Preset, string[]>> = { equipe: ['sprints'] }
const core = (s: Iterable<string>, size?: Preset) => new Set([...s].filter((m) => !LATER.has(m) && !(size && SHOWN_SINCE[size]?.includes(m))))
const same = (x: Set<string>, y: Set<string>, size?: Preset) => {
  const a = core(x, size)
  const b = core(y, size)
  return a.size === b.size && [...a].every((m) => b.has(m))
}

/** Taille dont l'usage actuel redonne exactement ces modules masqués, s'il y en a une */
export function sizeOf(hidden: Set<string>): Preset | null {
  const p = pilotageOn(hidden)
  const g = gestionOn(hidden)
  return (Object.keys(PRESETS) as Preset[]).find((s) => same(compose(p, g, PRESETS[s]), hidden, s)) ?? null
}

/** Modes proposés en démonstration (« Essayer un réglage ») : les tailles, plus le portefeuille seul,
 *  et la petite équipe (1.1.1) */
export type DemoMode = Preset | 'pilotage' | 'petite'
/**
 * Petite équipe (1.1.1) : la taille Équipe, sans sprints ni fonctions Pro ; le menu se réduit à
 * Mon travail, Projets, Planning et Demandes (`navFor`, `small`), le Kanban et les temps passés
 * restent dans le projet et dans « Ma semaine ».
 */
const SMALL_TEAM: ModuleId[] = [...new Set<ModuleId>([...PRESETS.equipe, 'sprints', 'planning_multi', 'skills', 'code_link', 'absence_feed', 'entity_margin', 'pptx', 'ai_actions', 'deputy', 'org_groups'])]
export const DEMO_MODES: Record<DemoMode, { label: string; hidden: ModuleId[] }> = {
  petite: { label: tr('Petite équipe'), hidden: SMALL_TEAM },
  equipe: { label: tr('Équipe'), hidden: PRESETS.equipe },
  structure: { label: tr('Structure'), hidden: PRESETS.structure },
  portefeuille: { label: tr('Portefeuille'), hidden: PRESETS.portefeuille },
  pilotage: { label: tr('Pilotage seul'), hidden: [...compose(true, false, PRESETS.portefeuille)] as ModuleId[] },
}

const KEY = 'setlines.demo-preset'
const EVENT = 'setlines:modules'

export function demoPreset(): DemoMode | null {
  try {
    const v = localStorage.getItem(KEY)
    return v && v in DEMO_MODES ? (v as DemoMode) : null
  } catch {
    return null
  }
}

export function setDemoPreset(p: DemoMode | null) {
  try {
    if (p) localStorage.setItem(KEY, p)
    else localStorage.removeItem(KEY)
  } catch {
    /* navigation privée : le choix ne dure que la page */
  }
  window.dispatchEvent(new Event(EVENT))
}

/** Mode « Petite équipe » choisi en démonstration (1.1.1) : le menu se réduit */
export function smallTeam(me: { demo_organisation?: boolean } | null | undefined, demo = demoPreset()): boolean {
  return Boolean(me?.demo_organisation) && demo === 'petite'
}

/** Modules masqués pour cette personne : le choix de démonstration l'emporte, en démonstration. */
export function hiddenFor(me: { demo_organisation?: boolean; hidden_modules?: string[] } | null | undefined, demo = demoPreset()): Set<string> {
  if (me?.demo_organisation && demo) return new Set(DEMO_MODES[demo].hidden)
  return new Set(me?.hidden_modules ?? [])
}

/** Recalcule quand le choix de démonstration change */
export function useHidden(me: { demo_organisation?: boolean; hidden_modules?: string[] } | null | undefined): Set<string> {
  const [, tick] = useState(0)
  useEffect(() => {
    const on = () => tick((n) => n + 1)
    window.addEventListener(EVENT, on)
    return () => window.removeEventListener(EVENT, on)
  }, [])
  return hiddenFor(me)
}

// --- Une seule source de vérité pour ce qu'on montre (audit du 30 octobre, A05) ---
// Menu, accueil, premiers pas, aide, palette et liens contextuels lisent ces fonctions : un
// module masqué disparaît partout à la fois. Rien n'est supprimé, aucun droit ne change.

/** Module dont dépend chaque écran ; sans module : toujours là */
export const MODULE_OF_PAGE: Record<string, ModuleId> = {
  map: 'map',
  peak: 'peak',
  workshop: 'peak',
  decisions: 'peak',
  plan: 'plan',
  procurement: 'procurement',
  teams: 'teams',
  team: 'teams',
  skills: 'skills',
  committees: 'governance',
  quality: 'governance',
  // Gestion de projets (lot EA)
  planning: 'planning',
  'project-plan': 'planning',
  'project-board': 'work',
  'project-lots': 'work',
  'project-agile': 'sprints',
}

/** Chemin de chaque écran lié à un module (« #/peak?demande=… » → peak) */
const MODULE_OF_PATH: [string, ModuleId][] = [
  ['#/carte', 'map'],
  ['#/peak', 'peak'],
  ['#/atelier', 'peak'],
  ['#/decisions', 'peak'],
  ['#/plan', 'plan'],
  ['#/planning', 'planning'],
  ['#/achats', 'procurement'],
  ['#/equipes', 'teams'],
  ['#/competences', 'skills'],
  ['#/comites', 'governance'],
  ['#/qualite', 'governance'],
]

/** Écrans de travail d'un projet (« #/projets/<id>/kanban ») */
const PROJECT_VIEW: Record<string, ModuleId> = { planning: 'planning', kanban: 'work', lots: 'work', agile: 'sprints' }

/** Module d'un lien interne, s'il en dépend (« #/plan » : plan pluriannuel ; « #/planning » : planning détaillé) */
export function moduleOfLink(link: string | null | undefined): ModuleId | null {
  if (!link) return null
  const path = link.split('?')[0].replace(/\/$/, '')
  const view = /^#\/projets\/[^/]+\/([a-z]+)$/.exec(path)?.[1]
  if (view) return PROJECT_VIEW[view] ?? null
  return MODULE_OF_PATH.find(([p]) => path === p)?.[1] ?? null
}

/**
 * Un écran, un lien, une étape ou un article est-il montré ? Ni son module, ni l'écran vers
 * lequel il mène ne sont coupés (P11, 0.6.5) : même règle que le serveur (`shown`).
 */
export function isShown(target: { module?: string | null; link?: string | null; page?: string } | string, hidden: Set<string>): boolean {
  const t = typeof target === 'string' ? { link: target } : target
  const modules = [t.module, t.page ? MODULE_OF_PAGE[t.page] : undefined, moduleOfLink(t.link)]
  return modules.every((m) => !m || !hidden.has(m))
}

/**
 * Lien à afficher quand son écran peut être masqué (#327) : tel quel s'il est montré ; une vue de
 * projet masquée (planning, Kanban, lots, sprints) mène à la fiche du projet ; un autre écran
 * masqué ne donne pas de lien (null : le texte seul, ou rien).
 */
export function shownLink(link: string, hidden: Set<string>): string | null {
  if (isShown(link, hidden)) return link
  const project = /^#\/projets\/([^/?]+)\/[a-z]+(?:\?.*)?$/.exec(link)?.[1]
  return project ? `#/projets/${project}` : null
}

/** Ne garde que ce qui est montré (étapes des premiers pas, articles d'aide…) */
export function onlyShown<T extends { module?: string | null; link?: string | null }>(items: T[], hidden: Set<string>): T[] {
  return items.filter((i) => isShown(i, hidden))
}

/** Blocs de l'accueil qui dépendent d'un module (DashboardPage) */
export function homeBlocks(me: { is_member?: boolean; can_arbitrate?: boolean } | null | undefined, hidden: Set<string>) {
  return {
    /** « Voir la carte du portefeuille » : la vue d'ensemble · Spot */
    mapLink: Boolean(me?.is_member) && !hidden.has('map'),
    /** Charge des équipes et « Ouvrir l’arbitrage » : l'arbitrage de capacité */
    teamLoad: !hidden.has('peak'),
    /** Carte au choix « Équipes en surcharge » : le module Équipes (P7, 0.6.5) */
    teamOverload: !hidden.has('teams'),
    /** Bouton « Arbitrer » des équipes en surcharge : l'arbitrage de capacité (P11) */
    arbitrate: !hidden.has('peak'),
    /** Atelier de décision depuis l'alerte des dates protégées */
    workshop: Boolean(me?.can_arbitrate) && !hidden.has('peak'),
    /** « Mon travail » : les tâches confiées (gestion de projets, lot EA) */
    myWork: !hidden.has('work'),
    /** « Ma semaine · temps passés » */
    myWeek: !hidden.has('time'),
  }
}

/** Préréglage qui correspond exactement à une liste de modules masqués, s'il y en a un */
export function presetOf(hidden: Set<string>): Preset | null {
  return (Object.keys(PRESETS) as Preset[]).find((p) => same(new Set(PRESETS[p]), hidden, p)) ?? null
}

/** Sans gouvernance ni instances (taille Équipe), l'onglet Gouvernance d'un projet ne montre que les risques */
export const risksOnly = (hidden: Set<string>) => hidden.has('governance') && hidden.has('instances')

/** Modèles de projet proposés : pas de Scrum quand les sprints sont masqués (taille Équipe), sinon
 *  chaque vue du projet répondrait « fonction non activée » (audit du 16 novembre 2026) */
/**
 * Modèle préchoisi à la création : « Projet simple » pour une petite équipe (taille Équipe : un atelier
 * ou un petit sujet n'a pas besoin des phases du cycle en V), sinon « Par phases » (cycle en V).
 */
export const defaultTemplateId = (templates: { id: string }[], hidden: Set<string>): string =>
  sizeOf(hidden) === 'equipe' && templates.some((t) => t.id === 'simple') ? 'simple' : 'cycle-v'

export const templatesFor = <T extends { method: string }>(templates: T[], hidden: Set<string>): T[] =>
  templates.filter((t) => t.method !== 'scrum' || !hidden.has('sprints'))
