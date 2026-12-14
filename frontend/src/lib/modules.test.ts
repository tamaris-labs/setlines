import { describe, expect, it } from 'vitest'

import { compose, DEMO_MODES, gestionOn, hiddenFor, homeBlocks, isShown, defaultTemplateId, keepsOneUsage, pilotageOn, PRESETS, presetOf, risksOnly, shownLink, sizeOf, templatesFor, toggleModule, usageOf } from './modules'
import { moduleDenial } from './pageGuard'
import type { Page } from './router'
import { navFor } from './nav'

const sophie = { account_type: 'member' as const, is_member: true, is_admin: true, can_arbitrate: true, platform_admin: false, top_role: 'admin' as const }

describe('préréglages de l’organisation (lot V)', () => {
  it('Équipe : ni arbitrage, ni plan, ni achats, ni carte dans le menu', () => {
    const nav = navFor(sophie, new Set(PRESETS.equipe))
    const ids = [...nav.main, ...nav.explore].map((i) => i.id)
    for (const gone of ['peak', 'plan', 'procurement', 'map']) expect(ids).not.toContain(gone)
    expect(ids).toEqual(expect.arrayContaining(['portfolio', 'planning', 'lineup', 'dashboard']))
    expect(nav.home).toBe('dashboard') // la carte est masquée : on arrive sur son suivi
  })

  it('reconnaît un préréglage, sinon personnalisé', () => {
    expect(presetOf(new Set(PRESETS.structure))).toBe('structure')
    expect(presetOf(new Set(['peak']))).toBeNull()
  })

  it('en démonstration, le choix du visiteur l’emporte ; ailleurs, celui de l’organisation', () => {
    expect([...hiddenFor({ demo_organisation: true, hidden_modules: [] }, 'equipe')]).toEqual(PRESETS.equipe)
    expect([...hiddenFor({ demo_organisation: false, hidden_modules: ['plan'] }, 'equipe')]).toEqual(['plan'])
  })
})

describe('usage de l’organisation : Pilotage et Gestion de projets (lot EA)', () => {
  const contributor = { ...sophie, is_admin: false, can_arbitrate: false, top_role: 'contributor' as const }
  const menu = (me: typeof sophie | typeof contributor, hidden: Set<string>) => {
    const nav = navFor(me, hidden)
    return [...nav.main, ...nav.explore].map((i) => i.id as string)
  }

  it('les anciens préréglages se lisent comme avant : rien ne change pour une organisation existante', () => {
    expect(usageOf(new Set(PRESETS.equipe))).toBe('projets')
    expect(sizeOf(new Set(PRESETS.equipe))).toBe('equipe')
    expect(usageOf(new Set(PRESETS.structure))).toBe('complet')
    expect(sizeOf(new Set(PRESETS.structure))).toBe('structure')
    expect(usageOf(new Set())).toBe('complet')
    expect(sizeOf(new Set())).toBe('portefeuille')
    expect([...compose(false, true, PRESETS.equipe)].sort()).toEqual([...PRESETS.equipe].sort())
  })

  it('Pilotage seul : le pilotage sans planning, Kanban ni temps', () => {
    const hidden = compose(true, false, PRESETS.portefeuille)
    expect(usageOf(hidden)).toBe('pilotage')
    expect(pilotageOn(hidden) && !gestionOn(hidden)).toBe(true)
    const ids = menu(sophie, hidden)
    expect(ids).toEqual(expect.arrayContaining(['map', 'portfolio', 'lineup', 'peak', 'plan', 'dashboard']))
    expect(ids).not.toContain('planning')
    expect(homeBlocks(sophie, hidden)).toMatchObject({ mapLink: true, myWork: false, myWeek: false })
    // L'accueil d'un contributeur devient un suivi : il n'a plus de tâches
    expect(navFor(contributor, hidden).main[0]).toMatchObject({ id: 'dashboard', label: 'Tableau de bord' })
    expect(navFor(contributor, new Set()).main[0].label).toBe('Mon travail')
  })

  it('Projets : la gestion seule, sans carte ni arbitrage', () => {
    const hidden = compose(false, true, PRESETS.portefeuille)
    expect(usageOf(hidden)).toBe('projets')
    const ids = menu(sophie, hidden)
    expect(ids).toContain('planning')
    for (const gone of ['map', 'peak', 'plan']) expect(ids).not.toContain(gone)
  })

  it('un usage actif garde son cœur, même en taille Équipe', () => {
    const pilot = compose(true, false, PRESETS.equipe)
    expect(pilot.has('map')).toBe(false)
    expect(sizeOf(pilot)).toBe('equipe')
    expect(compose(true, true, PRESETS.equipe).has('map')).toBe(false)
  })

  it('au moins un des deux usages reste actif, module par module aussi', () => {
    const pilot = compose(true, false, PRESETS.equipe) // seule la carte reste du pilotage
    expect(toggleModule(pilot, 'map', false)).toBeNull()
    expect(toggleModule(pilot, 'planning', true)?.has('planning')).toBe(false)
    expect(keepsOneUsage(new Set(['map', 'peak', 'plan', 'scoring', 'planning', 'work', 'sprints', 'time']))).toBe(false)
  })

  it('en démonstration, « Pilotage seul » se choisit pour soi seul', () => {
    expect(hiddenFor({ demo_organisation: true, hidden_modules: [] }, 'pilotage').has('planning')).toBe(true)
    expect(hiddenFor({ demo_organisation: false, hidden_modules: [] }, 'pilotage').size).toBe(0)
    expect(DEMO_MODES.pilotage.label).toContain('Pilotage seul')
  })
})

describe('module masqué : liens et adresses directes (#327)', () => {
  it('un lien vers un écran masqué disparaît ; une vue de projet masquée mène à la fiche', () => {
    expect(shownLink('#/peak', new Set(['peak']))).toBeNull()
    expect(shownLink('#/peak', new Set(['plan']))).toBe('#/peak')
    expect(shownLink('#/carte?v=carte&c=risk', new Set(['map']))).toBeNull()
    expect(shownLink('#/projets/p1/planning?tache=t1', new Set(['planning']))).toBe('#/projets/p1')
    expect(shownLink('#/projets/p1/kanban', new Set(['planning']))).toBe('#/projets/p1/kanban')
    expect(shownLink('#/projets/p1', new Set(['planning', 'work']))).toBe('#/projets/p1')
  })

  it('chaque écran d’un module masqué refuse de s’ouvrir, et dit pourquoi', () => {
    const pages: [Page, string][] = [['map', 'map'], ['peak', 'peak'], ['workshop', 'peak'], ['decisions', 'peak'], ['plan', 'plan'], ['planning', 'planning'], ['procurement', 'procurement'], ['teams', 'teams'], ['team', 'teams'], ['project-plan', 'planning'], ['project-board', 'work'], ['project-lots', 'work'], ['project-agile', 'sprints']]
    for (const [page, module] of pages) {
      expect(moduleDenial(page, 'p1', new Set([module]), { is_admin: false })?.title).toMatch(/fonction non activée/i)
      expect(moduleDenial(page, 'p1', new Set(), { is_admin: false })).toBeNull()
    }
    expect(moduleDenial('project-plan', 'p1', new Set(['planning']), { is_admin: false })?.back?.href).toBe('#/projets/p1')
    // Le titre porte le nom de l'écran (« Qualité »), pas celui de la fonction (« Gouvernance »)
    expect(moduleDenial('quality', undefined, new Set(['governance']), { is_admin: false })?.title).toBe('Qualité : fonction non activée')
    expect(moduleDenial('peak', undefined, new Set(['peak']), { is_admin: true })?.message).toMatch(/Réglages/)
    expect(moduleDenial('peak', undefined, new Set(['peak']), { is_admin: true })?.back?.href).toBe('#/parametrage')
    expect(moduleDenial('peak', undefined, new Set(['peak']), { is_admin: false })?.message).toMatch(/« Arbitrage »/)
    expect(moduleDenial('portfolio', undefined, new Set(['peak', 'map', 'plan']), { is_admin: false })).toBeNull()
  })
})

describe('gouvernance masquée en taille Équipe (0.1.13)', () => {
  it('ni Comités ni Qualité des données dans le menu ; les tailles plus grandes les gardent', () => {
    const ids = (hidden: Iterable<string>) => { const n = navFor({ ...sophie, can_read_committees: true }, new Set(hidden)); return [...n.main, ...n.explore].map((i) => i.id) }
    expect(ids(PRESETS.equipe)).not.toContain('committees')
    expect(ids(PRESETS.equipe)).not.toContain('quality')
    expect(ids(PRESETS.structure)).toEqual(expect.arrayContaining(['committees', 'quality']))
    expect(isShown('#/comites', new Set(PRESETS.equipe))).toBe(false)
    expect(isShown('#/qualite', new Set(PRESETS.equipe))).toBe(false)
  })
  it('l’onglet ne montre que les risques quand gouvernance et instances sont masquées', () => {
    expect(risksOnly(new Set(PRESETS.equipe))).toBe(true)
    expect(risksOnly(new Set(['governance']))).toBe(false)
    expect(risksOnly(new Set(PRESETS.structure))).toBe(false)
  })
  it('une organisation existante en taille Équipe garde sa taille sans le nouveau module', () => {
    expect(sizeOf(new Set(PRESETS.equipe.filter((m) => m !== 'governance')))).toBe('equipe')
  })
})

describe('modèle préchoisi à la création', () => {
  const some = [{ id: 'cycle-v' }, { id: 'simple' }]
  it('Projet simple pour une petite équipe, Par phases sinon', () => {
    expect(defaultTemplateId(some, new Set(PRESETS.equipe))).toBe('simple')
    expect(defaultTemplateId(some, new Set(PRESETS.portefeuille))).toBe('cycle-v')
    expect(defaultTemplateId([{ id: 'cycle-v' }], new Set(PRESETS.equipe))).toBe('cycle-v')
  })
})

describe('modèles de projet selon les fonctions (audit du 16/11)', () => {
  const all = [{ id: 'cycle-v', method: 'waterfall' }, { id: 'scrum', method: 'scrum' }, { id: 'kanban', method: 'kanban' }]
  it('taille Équipe : les sprints et le modèle Scrum sont là (D6, 0.1.20)', () => {
    expect(templatesFor(all, new Set(PRESETS.equipe)).map((t) => t.id)).toEqual(['cycle-v', 'scrum', 'kanban'])
  })
  it('sprints masqués : pas de modèle Scrum', () => {
    const hidden = new Set([...PRESETS.equipe, 'sprints'])
    expect(templatesFor(all, hidden).map((t) => t.id)).toEqual(['cycle-v', 'kanban'])
  })
  it('une organisation réglée en Équipe avant la 0.1.20 garde sa taille, sprints masqués', () => {
    const before = new Set([...PRESETS.equipe, 'sprints'])
    expect(sizeOf(before)).toBe('equipe')
    expect(sizeOf(new Set(PRESETS.equipe))).toBe('equipe')
  })
})
