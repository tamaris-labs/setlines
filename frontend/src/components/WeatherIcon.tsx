import type { Weather } from '../api'
import { Badge } from './ui/Badge'
import { tr } from '../lib/i18n'

export const weatherLabel: Record<Weather, string> = {
  calm: tr('Calme'),
  swell: tr('Houle'),
  rough: tr('Grosse mer'),
}

export const weatherMeaning: Record<Weather, string> = {
  calm: tr('dans les temps'),
  swell: tr('à surveiller'),
  rough: tr('en difficulté'),
}

const paths: Record<Weather, string> = {
  calm: 'M4 28 Q12 24 20 28 T36 28 T52 28',
  swell: 'M4 30 Q12 16 20 30 T36 30 T52 30',
  rough: 'M4 34 C14 34 18 8 32 8 C42 8 46 18 39 21 C35 23 32 19 35 16 M44 34 H52',
}

/** Météo en état de la mer : la hauteur de la vague porte le risque, pas seulement la couleur. */
export function WeatherIcon({ weather, size = 20 }: { weather: Weather; size?: number }) {
  return (
    <svg
      viewBox="0 0 56 40"
      width={size * 1.4}
      height={size}
      role="img"
      aria-label={`${weatherLabel[weather]}, ${weatherMeaning[weather]}`}
      className="shrink-0"
      style={{ color: `var(--sl-${weather})` }}
    >
      <path
        d={paths[weather]}
        fill="none"
        stroke="currentColor"
        strokeWidth="4.5"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  )
}

export function WeatherBadge({ weather }: { weather: Weather }) {
  return (
    <Badge tone={weather} sign={false} className="sl-weather">
      <WeatherIcon weather={weather} size={16} />
      {weatherLabel[weather]}
    </Badge>
  )
}

/**
 * Flèche de tendance à côté de la météo (#311) : la mer s'est calmée (↗, vert) ou creusée
 * (↘, rouge) depuis la déclaration précédente ; rien si elle n'a pas changé.
 */
export function WeatherTrend({ trend }: { trend: 'better' | 'worse' | null | undefined }) {
  if (!trend) return null
  const label = trend === 'better' ? tr('s’améliore depuis la déclaration précédente') : tr('se dégrade depuis la déclaration précédente')
  return (
    <span role="img" aria-label={label} title={label} className={trend === 'better' ? 'font-semibold text-calm' : 'font-semibold text-rough'}>
      {trend === 'better' ? '↗' : '↘'}
    </span>
  )
}
