import { tr } from './i18n'
/**
 * Écrans regroupés par question (rc.14, cadrage experts-et-interface § 1) : chaque groupe
 * répond à une question, toujours dans le même ordre d'un écran à l'autre, et se replie.
 * Ouvert par défaut (aucun clic en plus) ; ce que chacun a replié est retenu dans son navigateur.
 */

export const QUESTIONS = {
  blocking: tr('Ce qui coince'),
  status: tr('Où en est-on'),
  people: tr('Avec qui'),
  history: tr('Historique'),
  waiting: tr('Ce qui m’attend'),
  worrying: tr('Ce qui inquiète'),
  scope: tr('Mon périmètre'),
} as const

export type Question = keyof typeof QUESTIONS

const KEY = 'setline.groups.closed'

export function closedGroups(raw: string | null): Set<string> {
  try {
    const list = JSON.parse(raw ?? '[]')
    return new Set(Array.isArray(list) ? list.filter((x) => typeof x === 'string').slice(0, 200) : [])
  } catch {
    return new Set()
  }
}

export function readClosed(): Set<string> {
  try {
    return closedGroups(localStorage.getItem(KEY))
  } catch {
    return new Set()
  }
}

export function toggleClosed(closed: Set<string>, id: string): Set<string> {
  const next = new Set(closed)
  if (next.has(id)) next.delete(id)
  else next.add(id)
  try {
    localStorage.setItem(KEY, JSON.stringify([...next]))
  } catch {
    /* stockage indisponible : le repli vaut pour la session */
  }
  return next
}
