import { day } from './format'
import { tr } from './i18n'
import type { LeadPart } from './projectLead'

/**
 * Phrase d'état du tableau de bord (revue du design, 0.1.18, règle 1) : l'état du portefeuille
 * pour qui le pilote, puis ce qui attend la personne elle-même. Pure : elle ne compte que ce que
 * le tableau de bord a déjà reçu, dans les droits de la personne.
 */
export interface DashboardLeadInput {
  /** Portefeuille ou périmètre : absent pour qui ne voit que son travail */
  portfolio?: { total: number; rough: number; protectedRisk: number; scope?: boolean; /** Le périmètre est une délégation (élu) : « de votre délégation » */ delegation?: boolean; /** Projets en cours de toute l'organisation, dits à côté d'une délégation (1.2.0) */ whole?: number } | null
  /** Arbitrages qu'on attend de la personne */
  arbitrations: { count: number; late: number; lateSince?: string | null }
  /** Son travail : en retard, et à relancer chez d'autres */
  work: { late: number; chase: number }
  /** Prochain jalon et prochaine séance, dans les quinze jours */
  nextMilestoneDays?: number | null
  nextMeeting?: string | null
}

const n = (count: number, one: string, many: string) => (count > 1 ? tr(many, { n: count }) : tr(one))
/** Point final, sauf après une abréviation qui en porte déjà un (« 12 nov. ») */
const dot = (text: string) => (text.endsWith('.') ? text : `${text}.`)

export function dashboardLead(i: DashboardLeadInput): LeadPart[] {
  const parts: LeadPart[] = []
  const p = i.portfolio
  if (p && p.total === 0) {
    // Organisation neuve : le tableau de bord est le premier écran, il ne compte pas « sur 0 »
    parts.push({ text: tr('Aucun projet pour l’instant.') })
  } else if (p) {
    // Un périmètre se nomme (0.2.1, C1) : « sur 10 » contre 14 projets dans la liste semblait faux
    // Le tout se nomme aussi (passe de design 0.3.0, § 3.3) : l'élu lisait « sur 11 » sans savoir
    // que c'était toute la collectivité ; et jamais « sur les 1 »
    const of =
      p.total === 1
        ? p.scope
          ? tr('sur le seul projet de votre périmètre')
          : tr('sur le seul projet en cours')
        : p.scope
          ? p.delegation
            ? tr('sur les {total} de votre délégation', { total: p.total })
            : tr('sur les {total} de votre périmètre', { total: p.total })
          : tr('sur les {total} de la collectivité', { total: p.total })
    // L'élue lisait 8 ici et 11 dans Projets (vérification de la 1.0.8, tri du 16/12) : l'écart
    // se dit à part, sans le ton du morceau qui précède (relecture ergonomique de la 1.2.0)
    const whole = p.delegation && p.whole && p.whole > p.total ? tr('({whole} en cours dans toute la collectivité)', { whole: p.whole }) : ''
    const end = p.protectedRisk ? '' : '.'
    if (p.rough > 0) {
      parts.push({ text: n(p.rough, '1 projet en grosse mer', '{n} projets en grosse mer'), tone: 'rough' })
      parts.push({ text: of + (whole ? '' : end) })
    } else {
      parts.push({ text: tr('Aucun projet en grosse mer') + ' ' + of + (whole ? '' : end), tone: 'calm' })
    }
    if (whole) parts.push({ text: whole + end })
    if (p.protectedRisk) parts.push({ text: n(p.protectedRisk, 'et 1 date protégée menacée.', 'et {n} dates protégées menacées.') })
  }

  const a = i.arbitrations
  if (a.count > 0) {
    parts.push({ text: n(a.count, '1 arbitrage vous attend', '{n} arbitrages vous attendent') + (a.late ? ',' : '.') })
    if (a.late) {
      const since = a.lateSince ? tr(' depuis le {date}', { date: day(a.lateSince, false) }) : ''
      parts.push({ text: dot((a.late === a.count ? n(a.late, 'en retard', 'tous en retard') : n(a.late, 'dont 1 en retard', 'dont {n} en retard')) + since), tone: 'rough' })
    }
  }

  const w = i.work
  if (w.late > 0) parts.push({ text: n(w.late, '1 échéance dépassée', '{n} échéances dépassées') + (w.chase ? '' : '.'), tone: 'rough' })
  if (w.chase > 0) parts.push({ text: (w.late ? tr('et ') : '') + n(w.chase, '1 tâche à relancer.', '{n} tâches à relancer.') })

  // Avec des arbitrages à rendre, la phrase est déjà pleine : la suite se lit dans la file
  const meeting = a.count > 0 ? null : i.nextMeeting
  const days = a.count > 0 ? null : i.nextMilestoneDays
  if (days !== null && days !== undefined) {
    const when = days <= 0 ? tr('Prochain jalon aujourd’hui') : days === 1 ? tr('Prochain jalon demain') : tr('Prochain jalon dans {n} jours', { n: days })
    parts.push({ text: when + (meeting ? ',' : '.') })
  }
  if (meeting) parts.push({ text: dot(days !== null && days !== undefined ? tr('séance le {date}', { date: day(meeting, false) }) : tr('Prochaine séance le {date}', { date: day(meeting, false) })) })

  if (!parts.length) parts.push({ text: tr('Rien n’attend de réponse aujourd’hui.'), tone: 'calm' })
  else if (!p && a.count === 0 && w.late === 0 && w.chase === 0) parts.unshift({ text: tr('Rien en retard.'), tone: 'calm' })
  return parts
}
