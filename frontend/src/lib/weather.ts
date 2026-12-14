/**
 * Météo consolidée d'un ensemble (programme, direction, portefeuille) : une seule règle pour
 * tous les écrans (cahier des charges, section 6). Un projet seul garde sa météo déclarée ;
 * au-delà, la couleur suit la part du budget en difficulté (grosse mer) : plus de 25 % → grosse
 * mer, plus de 10 % → houle, sinon calme. Sans montants visibles, chaque projet compte pour un.
 */
import type { Weather } from '../api'

export const THRESHOLDS = { swell: 0.1, rough: 0.25 } as const

export interface WeatherShare {
  weather: Weather
  /** Part du poids en grosse mer, puis en houle (0–1) */
  rough: number
  swell: number
}

export function consolidateWeather(items: { weather: Weather | null; weight: number | null }[]): WeatherShare {
  const known = items.filter((i): i is { weather: Weather; weight: number | null } => i.weather !== null)
  if (known.length === 1) {
    const w = known[0].weather
    return { weather: w, rough: w === 'rough' ? 1 : 0, swell: w === 'swell' ? 1 : 0 }
  }
  const hidden = known.some((i) => i.weight === null)
  const weight = (i: { weight: number | null }) => (hidden ? 1 : i.weight || 0)
  const total = known.reduce((s, i) => s + weight(i), 0) || 1
  const rough = known.filter((i) => i.weather === 'rough').reduce((s, i) => s + weight(i), 0) / total
  const swell = known.filter((i) => i.weather === 'swell').reduce((s, i) => s + weight(i), 0) / total
  const weather: Weather = rough > THRESHOLDS.rough ? 'rough' : rough > THRESHOLDS.swell ? 'swell' : 'calm'
  return { weather, rough, swell }
}

/** Ce que fait le choix d'une météo (retour du 15 novembre 2026) : une autre météo la change ; la
 * même avec un commentaire, ce sont des nouvelles qui partent ; la même sans commentaire, une
 * confirmation datée (passe de design 0.3.0 : « toujours calme » compte pour la semaine). */
export function weatherSend(previous: Weather | null | undefined, value: Weather, comment?: string): 'change' | 'news' | 'confirm' | 'nothing' {
  if (!previous) return 'nothing'
  if (previous !== value) return 'change'
  return comment?.trim() ? 'news' : 'confirm'
}

/** Jours sans météo au-delà desquels un projet est « sans nouvelles » (choix du 24/11 : 7 au lieu de 30) */
const QUIET_DAYS = 7

/** Sans nouvelles : aucune météo ni lancement connus, ou la dernière il y a au moins QUIET_DAYS jours */
export const isQuiet = (days: number | null | undefined) => days === null || days === undefined || days >= QUIET_DAYS
