/**
 * Accueil de la console de la plateforme (rc.19, lot SK), sans interface : ce qui demande
 * l'attention de l'exploitant aujourd'hui. Les contacts et la démonstration sur demande sont dans
 * la Console Setlines depuis la rc.22 (lot CF) : il reste ici les essais et la machine.
 */
import type { PlatformMachine, PlatformTenant } from '../api'
import { overall } from './machine'
import { daysLeft } from './trials'
import { tr } from './i18n'

export interface Attention {
  key: string
  text: string
  tone: 'calm' | 'swell' | 'rough'
  /** Identifiant de la carte à montrer (sans « # » : un « #/… » enverrait au routeur). */
  anchor: string
}

/** Rien n'apparaît s'il n'y a rien à faire. */
export function attention(input: { tenants?: PlatformTenant[]; machine?: PlatformMachine }, now = Date.now()): Attention[] {
  const out: Attention[] = []
  const ending = (input.tenants ?? []).filter((t) => t.expires_at && !t.suspended_at && daysLeft(t.expires_at, now) <= 7)
  if (ending.length) {
    out.push({ key: 'trials', text: tr('{length} essai{v} échu{v2} ou finissant sous 7 jours', { length: ending.length, v: ending.length > 1 ? 's' : '', v2: ending.length > 1 ? 's' : '' }), tone: 'swell', anchor: 'console-essais' })
  }
  if (input.machine && input.machine.status !== 'absent') {
    const level = overall(input.machine)
    if (level === 'bad' || level === 'warn' || input.machine.status === 'late') {
      out.push({ key: 'machine', text: input.machine.status === 'late' ? tr('Relevé de la machine en retard') : level === 'bad' ? tr('Machine en défaut') : tr('Machine à surveiller'), tone: level === 'bad' ? 'rough' : 'swell', anchor: 'console-machine' })
    }
  }
  return out
}

/** Courriel au responsable d'un essai : objet prérempli, rien d'autre. */
export function mailto(email: string, subject: string): string {
  return `mailto:${email}?subject=${encodeURIComponent(subject)}`
}
