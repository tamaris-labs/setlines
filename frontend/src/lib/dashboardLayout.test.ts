import { describe, expect, it } from 'vitest'

import { arrange, CARD_KEYS, eligibleCards, isDefault, move, moveTo, toggle, toLayout, visibleCards, type CardRights } from './dashboardLayout'
import { CARD_KEYS as ALL_KEYS, groupCards, OPT_IN } from './dashboardLayout'

const all = { myWork: true, myWeek: true, teamLoad: true, teamOverload: true }
const direction: CardRights = { profile: 'direction', isMember: true, blocks: all, topRisks: true, pendingArbitrations: true, teams: true }
const vendor: CardRights = { profile: 'vendor', isMember: false, blocks: all, topRisks: false, pendingArbitrations: false, teams: false }

describe('eligibleCards', () => {
  it('donne tout à la direction, dans l’ordre par défaut, avec un seul bloc de risques', () => {
    expect(eligibleCards(direction)).toEqual(CARD_KEYS.filter((k) => k !== 'top_risks'))
    expect(eligibleCards({ ...direction, isMember: false })).toContain('top_risks')
    expect(eligibleCards({ ...direction, isMember: false })).not.toContain('risk_matrix')
  })

  it('ne propose jamais à un prestataire les cartes d’un autre profil', () => {
    const cards = eligibleCards(vendor)
    for (const k of ['counts', 'watch', 'top_risks', 'risk_matrix', 'pending_arbitrations', 'meetings', 'my_arbitrations', 'benefits', 'team_load'] as const) {
      expect(cards).not.toContain(k)
    }
    expect(cards).toEqual(['my_work', 'my_week', 'onboarding', 'deadlines', 'my_projects'])
  })

  it('retire les cartes d’un module masqué', () => {
    const cards = eligibleCards({ ...direction, blocks: { myWork: false, myWeek: false, teamLoad: false, teamOverload: false } })
    expect(cards).not.toContain('my_work')
    expect(cards).not.toContain('my_week')
    expect(cards).not.toContain('team_load')
  })

  it('montre les récifs à une lectrice par la matrice, pas à un contributeur', () => {
    expect(eligibleCards({ ...vendor, profile: 'reader', isMember: true })).toContain('risk_matrix')
    const contributor = eligibleCards({ ...vendor, profile: 'contributor', isMember: true })
    expect(contributor).not.toContain('risk_matrix')
    expect(contributor).not.toContain('top_risks')
  })
})

describe('arrange', () => {
  const eligible = eligibleCards(direction)

  it('sans disposition : l’ordre par défaut, tout visible sauf les cartes au choix', () => {
    expect(visibleCards(eligible, null)).toEqual(eligible.filter((k) => !OPT_IN.has(k)))
    expect(isDefault(arrange(eligible, null))).toBe(true)
  })

  it('une carte au choix (0.4.3) ne paraît qu’une fois ajoutée', () => {
    expect(eligible).toContain('my_load')
    expect(visibleCards(eligible, { order: [], hidden: [] })).not.toContain('my_load')
    const added = toLayout(toggle(arrange(eligible, null), 'my_load'))
    expect(visibleCards(eligible, added)).toContain('my_load')
    expect(visibleCards(eligible, added)).not.toContain('time_to_validate')
  })

  it('suit l’ordre choisi et masque', () => {
    const out = visibleCards(eligible, { order: ['deadlines', 'counts'], hidden: ['watch'] })
    expect(out[0]).toBe('deadlines')
    expect(out.indexOf('deadlines')).toBeLessThan(out.indexOf('counts'))
    expect(out).not.toContain('watch')
    expect(out).toHaveLength(eligible.filter((k) => !OPT_IN.has(k)).length - 1)
  })

  it('place une carte inconnue de la disposition après celle qui la précède par défaut', () => {
    const order = eligible.filter((k) => k !== 'risk_matrix').reverse()
    const out = visibleCards(eligible, { order, hidden: [] })
    expect(out[out.indexOf('my_projects') + 1]).toBe('risk_matrix')
    // Sans prédécesseur placé : en tête
    expect(visibleCards(eligible, { order: ['deadlines'], hidden: [] })[0]).toBe('counts')
  })

  it('ignore une clé inconnue, en double ou non permise : composer n’ouvre rien', () => {
    const v = eligibleCards(vendor)
    const out = visibleCards(v, { order: ['team_load', 'admin', 'deadlines', 'deadlines'], hidden: [] })
    expect(out).not.toContain('team_load')
    expect(out.filter((k) => k === 'deadlines')).toHaveLength(1)
    expect(new Set(out)).toEqual(new Set(v))
  })
})

describe('gestes', () => {
  const cards = arrange(['counts', 'watch', 'deadlines'], null)

  it('monte, descend, sans effet aux bords', () => {
    expect(move(cards, 'watch', -1).map((c) => c.key)).toEqual(['watch', 'counts', 'deadlines'])
    expect(move(cards, 'watch', 1).map((c) => c.key)).toEqual(['counts', 'deadlines', 'watch'])
    expect(move(cards, 'counts', -1)).toEqual(cards)
    expect(move(cards, 'deadlines', 1)).toEqual(cards)
  })

  it('glisse une carte à la place d’une autre', () => {
    expect(moveTo(cards, 'deadlines', 'counts').map((c) => c.key)).toEqual(['deadlines', 'counts', 'watch'])
  })

  it('masque, réaffiche, enregistre, et garde masqué ce qui n’est plus dans le choix', () => {
    const off = toggle(cards, 'watch')
    expect(off.find((c) => c.key === 'watch')?.visible).toBe(false)
    expect(isDefault(off)).toBe(false)
    expect(toggle(off, 'watch')).toEqual(cards)
    expect(toLayout(off, { order: [], hidden: ['team_load', 'deadlines', 'nope'] })).toEqual({
      order: ['counts', 'watch', 'deadlines'],
      hidden: ['watch', 'team_load'],
    })
  })
})


describe('regroupement par question (rc.14)', () => {
  it('range chaque carte sous une seule question, en gardant l’ordre choisi', () => {
    const order = ['deadlines', 'watch', 'counts', 'my_projects', 'my_work'] as const
    expect(groupCards(order)).toEqual({
      summary: ['counts'],
      waiting: ['deadlines', 'my_work'],
      worrying: ['watch'],
      scope: ['my_projects'],
    })
    const all = groupCards(ALL_KEYS)
    expect(all.summary.length + all.waiting.length + all.worrying.length + all.scope.length).toBe(ALL_KEYS.length)
  })
})
