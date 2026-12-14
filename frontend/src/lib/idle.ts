/**
 * RGAA 13.1 (grille de la 0.9.1, daté en 0.9.2) : la session se ferme après `session_idle_hours`
 * sans échange avec le serveur ; l'interface prévient avant et propose de rester connecté.
 *
 * Le serveur n'inscrit la dernière activité qu'au plus toutes les cinq minutes : la fin réelle
 * peut arriver jusqu'à cinq minutes plus tôt que la dernière requête vue d'ici. On compte donc
 * la fin à partir de la dernière requête, moins ce décalage.
 */
const MINUTE = 60_000
export const SERVER_LAG_MS = 5 * MINUTE
/** Avertir dix minutes avant la fin : de quoi revenir à l'écran et répondre (RGAA : 20 s au moins). */
export const WARN_BEFORE_MS = 10 * MINUTE

/** Instant estimé de la fin de session, en millisecondes. */
export function idleDeadline(lastActivity: number, idleHours: number): number {
  return lastActivity + idleHours * 60 * MINUTE - SERVER_LAG_MS
}

/** Minutes restantes à annoncer, ou null tant qu'il est trop tôt pour avertir (ou sans limite). */
export function minutesLeftToWarn(lastActivity: number, now: number, idleHours: number | undefined): number | null {
  if (!idleHours || idleHours <= 0) return null
  const left = idleDeadline(lastActivity, idleHours) - now
  if (left > WARN_BEFORE_MS) return null
  return Math.max(0, Math.ceil(left / MINUTE))
}

/**
 * Activité partagée entre onglets (mineur du panel 0.9.2) : la session vaut pour tout le navigateur ;
 * un onglet inactif n'avertit pas tant qu'un autre onglet garde la session active. Seul l'instant
 * est rangé, rien de personnel.
 */
const ACTIVITY_KEY = 'setline:last-activity'

export function shareActivity(at: number): void {
  try {
    localStorage.setItem(ACTIVITY_KEY, String(at))
  } catch {
    // Stockage refusé (navigation privée stricte) : l'onglet compte seul
  }
}

/** La plus récente des activités : celle de cet onglet ou celle d'un autre. */
export function sharedActivity(local: number): number {
  try {
    const other = Number(localStorage.getItem(ACTIVITY_KEY))
    return Number.isFinite(other) && other > local ? other : local
  } catch {
    return local
  }
}

/**
 * Appels qui repoussent la fin de session : ceux que le serveur authentifie (il n'inscrit l'activité
 * qu'à ce moment-là). Le bandeau de maintenance, lu sans session toutes les cinq minutes, tenait
 * sinon l'avertissement à distance pour une session qui se fermait quand même (panel 0.9.2).
 * `/auth/` est exclu sauf `/auth/me` : compter trop peu avertit plus tôt, jamais trop tard.
 */
export function countsAsActivity(path: string): boolean {
  if (path.startsWith('/public/') || path === '/maintenance' || path.startsWith('/maintenance?')) return false
  return !path.startsWith('/auth/') || path === '/auth/me'
}
