import { describe, expect, it } from 'vitest'

import { fullLabel, navFor, thirdTab } from './nav'

const base = { account_type: 'member' as const, is_member: true, is_admin: false, can_arbitrate: false, platform_admin: false, top_role: null }
const ids = (items: { id: string }[]) => items.map((i) => i.id)

describe('menu par usage (arbitrage A5, option B)', () => {
  // Accueil unique (0.1.18, revue du design) : le tableau de bord pour tous ; la Vue d'ensemble
  // (carte, tableau, sites) se range dans « Explorer »
  it('direction : le tableau de bord en accueil, l’arbitrage en tête, l’administration à part', () => {
    const nav = navFor({ ...base, is_admin: true, can_arbitrate: true, top_role: 'admin' })
    expect(nav.home).toBe('dashboard')
    expect(ids(nav.main)).toEqual(['dashboard', 'portfolio', 'lineup', 'peak', 'plan', 'planning'])
    expect(ids(nav.explore)[0]).toBe('map')
    expect(ids(nav.admin)).toEqual(['crew', 'setup', 'feedback'])
    expect(fullLabel(nav.main[3])).toBe('Arbitrage')
  })

  it('contributeur : Mon travail en accueil, sans Arbitrage ni administration', () => {
    const nav = navFor({ ...base, top_role: 'contributor' })
    expect(nav.home).toBe('dashboard')
    expect(nav.main[0].label).toBe('Mon travail')
    expect([...ids(nav.main), ...ids(nav.explore)]).not.toContain('peak')
    expect(nav.admin).toEqual([])
  })

  it('lectrice : pas de Qualité des données, ses demandes en tête', () => {
    const nav = navFor(base)
    expect(nav.profile).toBe('reader')
    expect(nav.main.map((i) => i.label)).toEqual(['Tableau de bord', 'Mes demandes', 'Projets'])
    expect(nav.home).toBe('dashboard')
    expect(ids(nav.explore)).toContain('map')
    expect(ids(nav.explore)).not.toContain('quality')
  })

  it('prestataire : jamais une page réservée aux membres', () => {
    const nav = navFor({ ...base, account_type: 'vendor', is_member: false, top_role: 'contributor' })
    expect(ids(nav.main)).toEqual(['dashboard', 'portfolio', 'planning', 'agenda'])
    expect(nav.explore).toEqual([])
  })

  it('invité responsable : menu de responsable, sans les pages des membres', () => {
    const nav = navFor({ ...base, account_type: 'guest', is_member: false, top_role: 'manager' })
    expect(nav.profile).toBe('manager')
    expect(ids(nav.main)).toEqual(['dashboard', 'portfolio', 'planning', 'agenda'])
    expect(nav.explore).toEqual([])
  })

  it('Agenda : pour tous les profils, en tête pour qui travaille sur les projets', () => {
    expect(ids(navFor({ ...base, top_role: 'contributor' }).main)).toContain('agenda')
    expect(ids(navFor({ ...base, is_admin: true, can_arbitrate: true, top_role: 'admin' }).explore)).toContain('agenda')
    expect(ids(navFor(base).explore)).toContain('agenda')
  })
  it('responsable d’équipe (E12) : Arbitrage dans Explorer, pas pour un simple membre', () => {
    const lead = navFor({ ...base, top_role: 'contributor', in_team: true, can_read_peak: true })
    expect(ids(lead.explore)).toContain('peak')
    expect(ids([...navFor({ ...base, top_role: 'contributor', in_team: true }).main, ...navFor({ ...base, top_role: 'contributor', in_team: true }).explore])).not.toContain('peak')
  })
})

describe('barre du bas au téléphone : le troisième bouton par profil (retour du 12 novembre)', () => {
  const third = (who: Parameters<typeof navFor>[0]) => thirdTab(navFor(who))?.id
  it('direction : les comités qu’elle lit, sinon l’agenda', () => {
    expect(third({ ...base, can_arbitrate: true, can_read_committees: true, top_role: 'pilot' })).toBe('committees')
    expect(third({ ...base, can_arbitrate: true, can_read_committees: false, top_role: 'pilot' })).toBe('agenda')
  })
  it('cheffe de projet, contributeur, prestataire : l’agenda', () => {
    expect(third({ ...base, top_role: 'manager' })).toBe('agenda')
    expect(third({ ...base, top_role: 'contributor' })).toBe('agenda')
    expect(third({ ...base, account_type: 'vendor', is_member: false, top_role: 'contributor' })).toBe('agenda')
  })
  it('lectrice : les comités (élue, DGS), sinon ses demandes', () => {
    expect(third({ ...base, can_read_committees: true })).toBe('committees')
    const asker = thirdTab(navFor({ ...base, can_read_committees: false }))
    expect(asker?.id).toBe('lineup')
    expect(asker?.label).toBe('Mes demandes')
  })
  it('cheffe de projet avec une demande en cours : « Demandes » (N41)', () => {
    expect(third({ ...base, top_role: 'manager', has_open_requests: true })).toBe('lineup')
    expect(third({ ...base, top_role: 'contributor', has_open_requests: true })).toBe('lineup')
    expect(third({ ...base, top_role: 'manager', has_open_requests: false })).toBe('agenda')
  })
})

describe('menus selon l’usage réel (P7, 0.6.5)', () => {
  const all = (nav: ReturnType<typeof navFor>) => [...ids(nav.main), ...ids(nav.explore)]
  const director = { ...base, is_admin: true, can_arbitrate: true, can_read_committees: true, top_role: 'admin' as const, reads_procurement: true }

  it('direction : Achats, Qualité et Compétences restent au menu', () => {
    const nav = navFor(director)
    expect(all(nav)).toEqual(expect.arrayContaining(['procurement', 'quality', 'skills']))
    expect(nav.more).toEqual([])
  })

  it('responsable de projet : Qualité et Compétences ; Achats seulement s’il lit un marché', () => {
    const without = navFor({ ...base, top_role: 'manager' })
    expect(all(without)).toEqual(expect.arrayContaining(['quality', 'skills']))
    expect(all(without)).not.toContain('procurement')
    expect(ids(without.more)).toEqual(['procurement'])
    expect(all(navFor({ ...base, top_role: 'manager', reads_procurement: true }))).toContain('procurement')
  })

  it('contributeur sans marché ni compétence : ni Achats, ni Compétences, ni Qualité au menu, tout dans la palette', () => {
    const nav = navFor({ ...base, top_role: 'contributor' })
    for (const gone of ['procurement', 'quality', 'skills']) expect(all(nav)).not.toContain(gone)
    expect(ids(nav.more).sort()).toEqual(['procurement', 'quality', 'skills'])
  })

  it('contributeur qui a des compétences saisies ou lit un marché : l’entrée revient', () => {
    expect(all(navFor({ ...base, top_role: 'contributor', has_skills: true }))).toContain('skills')
    expect(all(navFor({ ...base, top_role: 'contributor', reads_procurement: true }))).toContain('procurement')
  })

  it('lectrice : Achats seulement si elle lit un marché ; jamais Qualité ni Compétences', () => {
    expect(all(navFor(base))).not.toContain('procurement')
    expect(ids(navFor(base).more)).toEqual(['procurement'])
    const reads = navFor({ ...base, reads_procurement: true })
    expect(all(reads)).toContain('procurement')
    for (const gone of ['quality', 'skills']) expect([...all(reads), ...ids(reads.more)]).not.toContain(gone)
  })

  it('prestataire et invité : rien de réservé aux membres, même hors menu', () => {
    for (const who of [
      { ...base, account_type: 'vendor' as const, is_member: false, top_role: 'contributor' as const, reads_procurement: true },
      { ...base, account_type: 'guest' as const, is_member: false, top_role: 'manager' as const, has_skills: true },
    ]) {
      const nav = navFor(who)
      expect(nav.more).toEqual([])
      expect(all(nav)).not.toContain('procurement')
    }
  })

  it('libellés et ordre inchangés pour qui garde tout', () => {
    expect(ids(navFor(director).explore)).toEqual(['map', 'committees', 'teams', 'skills', 'agenda', 'procurement', 'quality'])
    expect(ids(navFor({ ...base, top_role: 'manager', reads_procurement: true }).explore)).toEqual(['map', 'plan', 'skills', 'procurement', 'quality'])
  })
})
