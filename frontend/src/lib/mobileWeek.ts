/**
 * « Ma semaine » au téléphone, en trois gestes (0.3.1, maquette C2) : ce qui a changé, ce qui
 * attend une décision, ce qu'il y a à faire. Module pur : il compose les trois cartes à partir de
 * données déjà filtrées par les droits de la personne (semaine, arbitrages, travail).
 */
import type { ArbitrationItem, WeekOut, WorkItem } from '../api'
import { weatherLabel } from '../components/WeatherIcon'
import { decisionsDueLabel } from './decisionsDue'
import { tr } from './i18n'
import { plainText } from './richText'
import { projectPath } from './router'

/** Même cible qu'à l'ordinateur : l'arbitrage ouvert dans l'onglet Arbitrages de son projet */
const arbitrationPath = (projectId: string, id: string) => `${projectPath(projectId)}?onglet=arbitrages&arbitrage=${id}`
import { changeText, sinceLastWeek } from './week'

export interface WeekCardItem {
  key: string
  /** Code de l'objet cité, en gris devant son nom (règle des codes courts, 1.2.1) */
  code?: string | null
  label: string
  hint?: string
  href: string
  tone?: 'rough' | 'swell' | 'calm'
}

export interface WeekCard {
  key: 'changed' | 'decide' | 'do'
  title: string
  /** Chiffre en tête de la carte ; 0 : la carte dit que rien n'attend */
  count: number
  summary: string
  tone?: 'rough' | 'swell' | 'calm'
  items: WeekCardItem[]
}

/** Nombre de lignes montrées par carte : de quoi agir sans défiler. */
export const CARD_ITEMS = 3

export function weekCards({
  week,
  arbitrations,
  todo,
}: {
  week: WeekOut | null | undefined
  arbitrations: ArbitrationItem[]
  todo: WorkItem[]
}): WeekCard[] {
  const moved = (week?.projects ?? []).filter((p) => p.change !== 'same')
  const late = todo.filter((w) => w.late).length
  return [
    {
      key: 'changed',
      title: tr('Ce qui a changé'),
      count: moved.length,
      summary: week ? sinceLastWeek(week) : tr('Aucun projet n’a changé de météo.'),
      // La mer la plus grosse parmi les projets qui ont bougé
      tone: moved.some((p) => p.weather === 'rough') ? 'rough' : moved.some((p) => p.weather === 'swell') ? 'swell' : moved.length ? 'calm' : undefined,
      items: [...moved]
        .sort((a, b) => Number(b.change === 'worse') - Number(a.change === 'worse'))
        .slice(0, CARD_ITEMS)
        // Couleur de la mer du projet, jamais celle du sens du changement (revue des parcours 0.9.2) :
        // un projet passé de grosse mer à houle reste ambre
        .map((p) => ({ key: p.id, code: p.code, label: p.name, hint: `${weatherLabel[p.weather]} · ${changeText(p)}`, href: projectPath(p.id), tone: p.weather })),
    },
    {
      key: 'decide',
      title: tr('À décider'),
      count: arbitrations.length,
      summary: arbitrations.length ? decisionsDueLabel(arbitrations.length) : tr('Aucune décision ne vous attend.'),
      tone: arbitrations.some((r) => r.late) ? 'rough' : undefined,
      items: arbitrations.slice(0, CARD_ITEMS).map((r) => ({ key: r.id, code: r.code, label: plainText(r.question), hint: r.project, href: arbitrationPath(r.project_id, r.id), tone: r.late ? 'rough' : undefined })),
    },
    {
      key: 'do',
      title: tr('À faire'),
      count: todo.length,
      summary: todo.length ? (late ? tr('{n} en retard sur {total}', { n: late, total: todo.length }) : tr('{n} à faire, aucune en retard', { n: todo.length })) : tr('Rien à faire pour l’instant.'),
      tone: late ? 'rough' : undefined,
      items: [...todo]
        .sort((a, b) => Number(b.late) - Number(a.late))
        .slice(0, CARD_ITEMS)
        .map((w) => ({ key: w.id, code: w.code, label: w.title, hint: w.project, href: w.link || projectPath(w.project_id), tone: w.late ? 'rough' : undefined })),
    },
  ]
}
