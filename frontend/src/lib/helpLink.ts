import type { Page } from './router'

/**
 * Article d'aide de chaque écran (audit formateur 0.1.9, F12) : le « ? » du titre y mène.
 * Les identifiants sont ceux des articles de `backend/app/collaboration/help.py`.
 */
const ARTICLE: Partial<Record<Page, string>> = {
  dashboard: 'demarrer',
  portfolio: 'fiche',
  map: 'carte',
  lineup: 'demandes',
  request: 'demandes',
  planning: 'planning',
  agenda: 'mon-travail',
  plan: 'plan',
  peak: 'peak',
  workshop: 'arbitrages',
  decisions: 'arbitrages',
  teams: 'equipes',
  team: 'equipes',
  new: 'preparation',
  import: 'import',
  crew: 'droits',
  notifications: 'echanges',
  exchanges: 'echanges',
  procurement: 'budget',
  quality: 'qualite',
  setup: 'fonctions',
  sessions: 'securite',
  project: 'fiche',
  'project-lots': 'fiche',
  'project-plan': 'planning',
  'project-board': 'kanban',
  'project-agile': 'agile',
  meeting: 'instances',
  committees: 'comites',
}

/** Adresse de l'article d'aide de l'écran, ou null (aide elle-même, écrans sans article). */
export function helpHref(page: Page): string | null {
  const id = ARTICLE[page]
  return id ? `#/aide?article=${id}` : null
}
