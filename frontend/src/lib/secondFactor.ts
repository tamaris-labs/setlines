/** Second facteur et rafales d'échecs (lot EK) : textes sans interface, testés. */

import type { LoginBurst } from '../api'
import { tr } from './i18n'

/** Clé en base 32 lisible : groupes de quatre caractères. */
export function groupKey(secret: string): string {
  return (secret.replace(/\s+/g, '').match(/.{1,4}/g) ?? []).join(' ')
}

/** « 5 échecs pour Alice Admin » / « 21 échecs dans l'organisation ». */
export function burstLabel(b: LoginBurst): string {
  const n = tr('{count} échec{v}', { count: b.count, v: b.count > 1 ? 's' : '' })
  return b.scope === 'account' ? `${n} pour ${b.name ?? tr('un compte')}` : tr('{n} dans l’organisation', { n })
}
