import type { Weather } from '../api'
import { day } from './format'
import { tr } from './i18n'

/**
 * Phrase d'état en tête de la synthèse d'un projet (revue du design, 0.1.18, règle 1 : un verdict
 * avant les chiffres). Elle dit la météo, où en est le projet face au prévu, si la fin glisse, et
 * ce qui attend une réponse. Pure : elle ne cite que ce que la fiche et la projection ont déjà
 * donné à la personne, dans ses droits.
 */
export type LeadTone = 'calm' | 'swell' | 'rough'
export interface LeadPart {
  text: string
  tone?: LeadTone
  /** Le mot de la météo : il porte le pictogramme de la mer */
  weather?: Weather
}

export interface LeadInput {
  /** Absente pour un projet en préparation : pas de météo avant le lancement */
  weather: Weather | null
  progress: number
  /** Avancement prévu à ce jour, en % ; null sans repère */
  expected: number | null
  end: string | null
  forecastEnd?: string | null
  slipDays?: number | null
  /** Points à traiter, dont ceux en retard */
  toHandle: number
  late: number
}

const weatherWord: Record<Weather, () => string> = {
  calm: () => tr('Calme.'),
  swell: () => tr('Houle.'),
  rough: () => tr('Grosse mer.'),
}

export function projectLead(i: LeadInput): LeadPart[] {
  const parts: LeadPart[] = []
  if (i.weather) parts.push({ text: weatherWord[i.weather](), tone: i.weather, weather: i.weather })
  else parts.push({ text: tr('En préparation.') })

  const slip = i.slipDays ?? 0
  const done = i.expected === null ? tr('{progress} % fait', { progress: i.progress }) : tr('{progress} % fait pour {expected} % prévus', { progress: i.progress, expected: i.expected })
  if (slip > 0 && i.forecastEnd) {
    parts.push({ text: tr('{done} : la fin glisse de', { done }) })
    parts.push({ text: slip > 1 ? tr('{n} jours', { n: slip }) : tr('1 jour'), tone: slip > 14 ? 'rough' : 'swell' })
    parts.push({ text: tr(', au {date}.', { date: day(i.forecastEnd) }) })
  } else if (i.end) {
    parts.push({ text: tr('{done}, fin prévue le {date}.', { done, date: day(i.end) }) })
  } else {
    parts.push({ text: `${done}.` })
  }

  if (i.late > 0) {
    parts.push({ text: i.late > 1 ? tr('{n} points en retard', { n: i.late }) : tr('1 point en retard'), tone: 'rough' })
    parts.push({ text: i.late > 1 ? tr('attendent une réponse.') : tr('attend une réponse.') })
  } else if (i.toHandle > 0) {
    parts.push({ text: i.toHandle > 1 ? tr('{n} points à traiter.', { n: i.toHandle }) : tr('1 point à traiter.') })
  }
  return parts
}

/** La même phrase en texte simple (lecteur d'écran, copie). */
export const leadText = (parts: LeadPart[]) =>
  parts
    .map((p) => p.text)
    .join(' ')
    .replace(/ ,/g, ',')
