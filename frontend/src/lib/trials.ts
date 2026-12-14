import type { PlatformTenant } from '../api'

const DAY = 86_400_000

/** Les essais à durée limitée, le plus proche de son échéance d'abord. */
export function trialsByDeadline(tenants: PlatformTenant[]): PlatformTenant[] {
  return tenants
    .filter((t) => t.expires_at)
    .sort((a, b) => Date.parse(a.expires_at!) - Date.parse(b.expires_at!))
}

/** Jours restants, arrondis au jour entamé ; négatif ou nul : échu. */
export function daysLeft(expiresAt: string, now = Date.now()): number {
  return Math.ceil((Date.parse(expiresAt) - now) / DAY)
}

/** Nouvelle échéance : à partir de l'échéance, ou d'aujourd'hui si elle est passée. */
export function extended(expiresAt: string, days: number, now = Date.now()): string {
  return new Date(Math.max(Date.parse(expiresAt), now) + days * DAY).toISOString()
}
