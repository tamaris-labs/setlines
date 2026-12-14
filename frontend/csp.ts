/**
 * Politique de sécurité du contenu (CSP) de l'application, servie par nginx en production et
 * par « vite preview » en recette. Un test vérifie que nginx.conf porte exactement celle-ci.
 *
 * Aucun script en ligne ni externe ; les styles en ligne restent permis (positions du Gantt).
 * Aucun domaine tiers, sauf un : le serveur de tuiles de la carte des sites, choisi par
 * l'installation (SETLINE_MAP_TILES) et ajouté aux seules images au démarrage de nginx
 * (csp-tuiles.sh). Réglage vide : aucun tiers du tout.
 */

/** Serveurs de tuiles connus, par mot-clé ; tout autre réglage est une adresse complète. */
export const TILE_ORIGINS: Record<string, string> = {
  ign: 'https://data.geopf.fr',
  osm: 'https://tile.openstreetmap.org',
}

/** Marque remplacée au démarrage de nginx par l'origine du serveur de tuiles (ou rien). */
export const TILES_MARK = '__SETLINE_TILES__'

/** Origine (https://hôte[:port]) autorisée pour les tuiles ; vide si aucun ou invalide. */
export function tilesOrigin(setting: string | undefined): string {
  const value = (setting ?? 'ign').trim()
  if (!value) return ''
  if (TILE_ORIGINS[value]) return TILE_ORIGINS[value]
  return /^https:\/\/[A-Za-z0-9.-]+(:[0-9]+)?(?=\/|\?|$)/.exec(value)?.[0] ?? ''
}

export function cspFor(tiles: string): string {
  return [
    "default-src 'self'",
    "script-src 'self'",
    "style-src 'self' 'unsafe-inline'",
    "font-src 'self'",
    `img-src 'self' data: blob:${tiles === TILES_MARK ? TILES_MARK : tiles ? ` ${tiles}` : ''}`,
    "media-src 'self' blob:",
    "connect-src 'self'",
    "worker-src 'self'",
    "manifest-src 'self'",
    "frame-ancestors 'none'",
    "base-uri 'self'",
    "form-action 'self'",
    "object-src 'none'",
  ].join('; ')
}

/** CSP telle qu'écrite dans nginx.conf, avant le remplacement de la marque. */
export const CSP_TEMPLATE = cspFor(TILES_MARK)

/** CSP de cette installation (vite preview) : celle que nginx calculerait au démarrage. */
export const CSP = cspFor(tilesOrigin(typeof process !== 'undefined' ? process.env.SETLINE_MAP_TILES : undefined))

const OTHER_HEADERS: Record<string, string> = {
  'X-Content-Type-Options': 'nosniff',
  'X-Frame-Options': 'DENY',
  'Referrer-Policy': 'same-origin',
  'Permissions-Policy': 'camera=(), geolocation=(), microphone=(self)',
}

export const SECURITY_HEADERS: Record<string, string> = { 'Content-Security-Policy': CSP, ...OTHER_HEADERS }

/** En-têtes tels qu'écrits dans nginx.conf. */
export const NGINX_HEADERS: Record<string, string> = { 'Content-Security-Policy': CSP_TEMPLATE, ...OTHER_HEADERS }
