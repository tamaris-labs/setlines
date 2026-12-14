/**
 * Échanges (lot DK, rc.10) : libellés de « Mes échanges » et contrôle du modèle de lien de
 * l'outil délégué. Module pur. Le serveur reste l'arbitre : il refuse tout modèle douteux et ne
 * construit le lien « Discuter » qu'avec ce que la personne peut lire.
 */
import type { DiscussionTool, Exchange, ThreadKind } from '../api'
import { tr } from './i18n'

export const kindLabel: Record<ThreadKind, string> = {
  project: tr('Projet'),
  task: tr('Tâche'),
  meeting: tr('Séance'),
  request: tr('Demande'),
  story: tr('Story'),
}

export const toolLabel: Record<DiscussionTool, string> = {
  teams: tr('Microsoft Teams'),
  slack: 'Slack',
  mattermost: 'Mattermost',
  other: tr('Autre outil'),
}

/** Pourquoi le fil est là : « Vous avez écrit · mentionné(e) ». */
export function whyText(why: Exchange['why']): string {
  const words = { wrote: tr('vous avez écrit'), mentioned: tr('vous êtes mentionné·e'), followed: tr('vous suivez') }
  const text = why.map((w) => words[w]).join(' · ')
  return text ? text[0].toUpperCase() + text.slice(1) : ''
}

/** Problème d'un modèle de lien, ou null (mêmes règles que le serveur). */
export function templateProblem(template: string): string | null {
  const t = template.trim()
  if (!t) return tr('Indiquez le modèle de lien')
  if (!/^https:\/\//i.test(t) || /javascript:/i.test(t)) return tr('Le lien commence par https://')
  if (/[\s<>"'\\`]/.test(t)) return tr('Le lien ne contient ni espace ni guillemet')
  if (/[{}]/.test(t.replace(/\{(emails|topic|url)\}/g, ''))) return tr('Variables possibles : {emails}, {topic}, {url}')
  const host = t.slice(8).split(/[/?#]/)[0]
  if (!host || host.includes('{') || host.includes('@')) return tr('L’adresse du serveur est fixe')
  return null
}

/** Exemple de modèle pour chaque outil (aide à la saisie, jamais enregistré tel quel). */
export const templateExample: Record<Exclude<DiscussionTool, 'teams'>, string> = {
  slack: 'https://votre-espace.slack.com/app_redirect?channel=projets&text={topic}%20{url}',
  mattermost: 'https://chat.exemple.fr/equipe/messages/{emails}',
  other: 'https://chat.exemple.fr/nouveau?a={emails}&sujet={topic}&lien={url}',
}
