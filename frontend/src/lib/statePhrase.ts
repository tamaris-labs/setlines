import type { Weather } from '../api'
import { coded } from './codes'
import { day } from './format'
import { tr } from './i18n'

const label: Record<Weather, () => string> = {
  calm: () => tr('Calme'),
  swell: () => tr('Houle'),
  rough: () => tr('Grosse mer'),
}

/**
 * Phrase d'état d'un projet, à coller dans un message ou un compte rendu (0.1.12, N37) : nom, état
 * de la mer, avancement, fin prévue et, si elle glisse, la fin projetée. Pure : ne lit que ce que
 * la personne voit déjà à l'écran.
 */
export function statePhrase(p: { code?: string | null; name: string; weather: Weather; progress: number; end: string | null; forecastEnd?: string | null; slipDays?: number }): string {
  const parts = [tr('{name} : {weather}, {progress} % réalisé', { name: coded(p), weather: label[p.weather]().toLowerCase(), progress: p.progress })]
  if (p.end) parts.push(tr('fin prévue le {date}', { date: day(p.end) }))
  if ((p.slipDays ?? 0) > 0 && p.forecastEnd) parts.push(tr('fin projetée le {date} (+{n} j)', { date: day(p.forecastEnd), n: p.slipDays ?? 0 }))
  return parts.join(', ') + '.'
}
