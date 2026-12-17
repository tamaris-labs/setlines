import { describe, expect, it } from 'vitest'

import { dashboardLead } from './dashboardLead'
import { leadText } from './projectLead'

const quiet = { arbitrations: { count: 0, late: 0 }, work: { late: 0, chase: 0 } }

describe('phrase d’état du tableau de bord', () => {
  it('dit l’état du portefeuille, puis ce qui attend la direction', () => {
    const parts = dashboardLead({
      portfolio: { total: 24, rough: 5, protectedRisk: 4 },
      arbitrations: { count: 2, late: 1, lateSince: '2026-11-12' },
      work: { late: 0, chase: 0 },
    })
    expect(leadText(parts)).toBe('5 projets en grosse mer sur les 24 de la collectivité et 4 dates protégées menacées. 2 arbitrages vous attendent, dont 1 en retard depuis le 12 nov.')
    expect(parts[0].tone).toBe('rough')
    expect(parts.at(-1)?.tone).toBe('rough')
  })

  it('dit le travail de la cheffe de projet, sans chiffres de portefeuille', () => {
    const parts = dashboardLead({ ...quiet, work: { late: 1, chase: 1 }, nextMilestoneDays: 7, nextMeeting: '2026-11-20' })
    expect(leadText(parts)).toBe('1 échéance dépassée et 1 tâche à relancer. Prochain jalon dans 7 jours, séance le 20 nov.')
  })

  it('rassure quand rien n’est en retard', () => {
    expect(leadText(dashboardLead({ ...quiet, nextMilestoneDays: 3 }))).toBe('Rien en retard. Prochain jalon dans 3 jours.')
    expect(leadText(dashboardLead(quiet))).toBe('Rien n’attend de réponse aujourd’hui.')
    expect(leadText(dashboardLead({ ...quiet, portfolio: { total: 12, rough: 0, protectedRisk: 0 } }))).toBe('Aucun projet en grosse mer sur les 12 de la collectivité.')
    // 0.2.1, C1 : un périmètre se nomme, pour ne pas contredire la liste des projets
    expect(leadText(dashboardLead({ ...quiet, portfolio: { total: 10, rough: 2, protectedRisk: 0, scope: true } }))).toBe('2 projets en grosse mer sur les 10 de votre périmètre.')
    // Un élu a sa délégation : jamais « les 11 de la collectivité »
    expect(leadText(dashboardLead({ ...quiet, portfolio: { total: 11, rough: 0, protectedRisk: 0, scope: true, delegation: true } }))).toBe('Aucun projet en grosse mer sur les 11 de votre délégation.')
    // L'écart avec la page Projets se dit à côté du chiffre (1.2.0)
    expect(leadText(dashboardLead({ ...quiet, portfolio: { total: 8, rough: 2, protectedRisk: 0, scope: true, delegation: true, whole: 11 } }))).toBe('2 projets en grosse mer sur les 8 de votre délégation (11 en cours dans toute la collectivité).')
    // Sans grosse mer, la parenthèse ne prend pas le ton calme : elle ne parle pas des 11 (ergonome, 1.2.0)
    const calm = dashboardLead({ ...quiet, portfolio: { total: 8, rough: 0, protectedRisk: 0, scope: true, delegation: true, whole: 11 } })
    expect(leadText(calm)).toBe('Aucun projet en grosse mer sur les 8 de votre délégation (11 en cours dans toute la collectivité).')
    expect(calm.find((p) => p.text.startsWith('(11'))?.tone).toBeUndefined()
    expect(leadText(dashboardLead({ ...quiet, portfolio: { total: 2, rough: 0, protectedRisk: 0, scope: true } }))).toBe('Aucun projet en grosse mer sur les 2 de votre périmètre.')
    // Jamais « sur les 1 » (passe de design 0.3.0, § 3.3)
    expect(leadText(dashboardLead({ ...quiet, portfolio: { total: 1, rough: 0, protectedRisk: 0, scope: true } }))).toBe('Aucun projet en grosse mer sur le seul projet de votre périmètre.')
  })

  it('accorde les singuliers', () => {
    const parts = dashboardLead({ portfolio: { total: 9, rough: 1, protectedRisk: 1 }, arbitrations: { count: 1, late: 1 }, work: { late: 0, chase: 0 } })
    expect(leadText(parts)).toBe('1 projet en grosse mer sur les 9 de la collectivité et 1 date protégée menacée. 1 arbitrage vous attend, en retard.')
  })
  it('ne compte pas « sur 0 » dans une organisation neuve', () => {
    const parts = dashboardLead({ portfolio: { total: 0, rough: 0, protectedRisk: 0 }, arbitrations: { count: 0, late: 0 }, work: { late: 0, chase: 0 } })
    expect(parts.map((p) => p.text).join(' ')).toContain('Aucun projet pour l’instant.')
    expect(parts.map((p) => p.text).join(' ')).not.toContain('sur 0')
  })
})
