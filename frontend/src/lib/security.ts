import { tr, locale } from './i18n'
/**
 * Sécurité (V1) : libellés des sessions et du journal des connexions. Module pur.
 */

export type LoginKind = 'login' | 'failure' | 'logout' | 'revoked' | 'platform'

export const kindLabel: Record<LoginKind, string> = {
  login: tr('Connexion'),
  failure: tr('Échec'),
  logout: tr('Déconnexion'),
  revoked: tr('Session fermée'),
  platform: tr('Plateforme'),
}

export const kindTone: Record<LoginKind, 'calm' | 'rough' | 'neutral' | 'swell'> = {
  login: 'calm',
  failure: 'rough',
  logout: 'neutral',
  revoked: 'swell',
  platform: 'neutral',
}

/**
 * Moyen de connexion d'une session, tel que le serveur l'enregistre (« démonstration », « lien
 * par courriel + code »…), dans la langue de l'écran (rejeu du 18/11 : resté en français).
 */
export function methodLabel(method: string | null | undefined): string {
  if (!method) return tr('Connexion')
  if (method.startsWith('SSO ')) return method
  const words: Record<string, string> = {
    'démonstration': tr('démonstration'),
    'lien par courriel': tr('lien par courriel'),
    'lien': tr('lien'),
    'code': tr('code'),
    'code de secours': tr('code de secours'),
    passkey: tr('passkey'),
    'mot de passe': tr('mot de passe'),
    'second facteur': tr('second facteur'),
    administration: tr('administration'),
    personne: tr('personne'),
    plateforme: tr('plateforme'),
    "changement d'organisation": tr('changement d’organisation'),
  }
  return method
    .split(' + ')
    .map((part) => words[part] ?? part)
    .join(' + ')
}

/** « Firefox sur Windows » à partir de l'en-tête User-Agent ; « Appareil inconnu » sinon. */
export function device(agent: string | null | undefined): string {
  if (!agent) return tr('Appareil inconnu')
  const a = agent
  const browser = /Edg\//.test(a) ? 'Edge' : /OPR\/|Opera/.test(a) ? 'Opera' : /Firefox\//.test(a) ? 'Firefox' : /Chrome\/|CriOS\//.test(a) ? 'Chrome' : /Safari\//.test(a) ? 'Safari' : null
  const system = /iPhone|iPad|iPod/.test(a) ? 'iOS' : /Android/.test(a) ? 'Android' : /Windows/.test(a) ? 'Windows' : /Mac OS X|Macintosh/.test(a) ? 'macOS' : /Linux/.test(a) ? 'Linux' : null
  if (browser && system) return tr('{browser} sur {system}', { browser, system })
  return browser ?? system ?? a.slice(0, 40)
}

/** « à l'instant », « il y a 12 min », « il y a 3 h », puis la date. */
export function ago(iso: string | null | undefined, now = Date.now()): string {
  if (!iso) return '—'
  const minutes = Math.round((now - new Date(iso).getTime()) / 60000)
  if (minutes < 2) return tr('à l’instant')
  if (minutes < 60) return tr('il y a {minutes} min', { minutes })
  const hours = Math.round(minutes / 60)
  if (hours < 24) return tr('il y a {hours} h', { hours })
  return new Date(iso).toLocaleDateString(locale(), {
    day: 'numeric',
    month: 'short',
    year: 'numeric',
  })
}
