/**
 * Audit du 30 octobre, A05 / L2 : un module masqué disparaît du menu, de l'accueil, des premiers
 * pas, de l'aide et des liens à la fois. Matrice préréglages × membre / externe sur les
 * fonctions pures de lib/modules (aucun droit ne change : seul l'affichage est filtré).
 */
import { describe, expect, it } from 'vitest'

import { compose, homeBlocks, isShown, moduleOfLink, onlyShown, PRESETS, usageOf, usageSwitches, type Preset } from './modules'
import { navFor } from './nav'

const members = {
  direction: { account_type: 'member' as const, is_member: true, is_admin: true, can_arbitrate: true, platform_admin: false, top_role: 'admin' as const },
  contributor: { account_type: 'member' as const, is_member: true, is_admin: false, can_arbitrate: false, platform_admin: false, top_role: 'contributor' as const },
}
const externals = {
  vendor: { account_type: 'vendor' as const, is_member: false, is_admin: false, can_arbitrate: false, platform_admin: false, top_role: 'contributor' as const },
  guest: { account_type: 'guest' as const, is_member: false, is_admin: false, can_arbitrate: false, platform_admin: false, top_role: 'manager' as const },
}

// Premiers pas tels que le serveur les envoie (app/collaboration/help.py) : module explicite ou lien
const steps = [
  { id: 'project', link: '#/nouveau' },
  { id: 'task', link: '#/planning', module: 'planning' },
  { id: 'setup', link: '#/parametrage' },
  { id: 'quality', link: '#/qualite' },
  { id: 'meeting', link: null, module: 'instances' },
  { id: 'peak', link: '#/peak', module: 'peak' },
]
const articles = [
  { id: 'planning', link: '#/planning', module: 'planning' },
  { id: 'fiche', link: null },
  { id: 'carte', link: '#/carte', module: 'map' },
  { id: 'plan', link: '#/plan', module: 'plan' },
  { id: 'agile', link: null, module: 'sprints' },
  { id: 'peak', link: '#/peak', module: 'peak' },
]

const ids = (xs: { id: string }[]) => xs.map((x) => x.id)
const presets = Object.keys(PRESETS) as Preset[]

describe('visibilité des modules : une seule règle partout (A05)', () => {
  it('un lien dépend du module de son écran, paramètres compris', () => {
    expect(moduleOfLink('#/peak?demande=12')).toBe('peak')
    expect(moduleOfLink('#/atelier?depuis=tableau')).toBe('peak')
    expect(moduleOfLink('#/carte')).toBe('map')
    expect(moduleOfLink('#/plan')).toBe('plan')
    // Le planning détaillé n'est pas le plan pluriannuel : il relève de la gestion de projets (lot EA)
    expect(moduleOfLink('#/planning')).toBe('planning')
    expect(moduleOfLink('#/projets/abc/kanban?tache=1')).toBe('work')
    expect(moduleOfLink('#/projets/abc/agile')).toBe('sprints')
    expect(moduleOfLink('#/projets/abc')).toBeNull()
    expect(moduleOfLink(null)).toBeNull()
    expect(isShown({ module: 'instances', link: null }, new Set(['instances']))).toBe(false)
  })

  for (const preset of presets) {
    const hidden = new Set<string>(PRESETS[preset])
    for (const [who, me] of Object.entries({ ...members, ...externals })) {
      it(`${preset} × ${who} : menu, accueil, premiers pas et aide disent la même chose`, () => {
        const nav = navFor(me, hidden)
        const menu = [...nav.main, ...nav.explore, ...nav.admin].map((i) => i.id as string)
        const home = homeBlocks(me, hidden)
        const shownSteps = ids(onlyShown(steps, hidden))
        const shownArticles = ids(onlyShown(articles, hidden))
        // Rien d'un module masqué, nulle part : chaque étape et article montré a son module visible
        for (const x of [...onlyShown(steps, hidden), ...onlyShown(articles, hidden)]) {
          const module = ('module' in x && x.module) || moduleOfLink(x.link)
          if (module) expect(hidden.has(module)).toBe(false)
        }
        if (hidden.has('peak')) {
          expect(menu).not.toContain('peak')
          expect(home.teamLoad).toBe(false)
          expect(home.workshop).toBe(false)
          expect(shownSteps).not.toContain('peak')
          expect(shownArticles).not.toContain('peak')
        }
        if (hidden.has('map')) {
          expect(menu).not.toContain('map')
          expect(home.mapLink).toBe(false)
          expect(shownArticles).not.toContain('carte')
        }
        if (hidden.has('instances')) expect(shownSteps).not.toContain('meeting')
        // Ce qui ne dépend d'aucun module reste toujours là : la mission de départ d'abord
        expect(shownSteps.slice(0, 2)).toEqual(['project', 'task'])
        expect(shownArticles).toContain('planning')
        expect(shownArticles).toContain('fiche')
        // Un externe n'a jamais la carte ni l'atelier, quel que soit le mode
        if (!me.is_member) {
          expect(home.mapLink).toBe(false)
          expect(home.workshop).toBe(false)
          expect(menu).not.toContain('map')
        }
      })
    }
  }

  it('Portefeuille : la direction garde la carte, la charge des équipes et l’atelier', () => {
    const home = homeBlocks(members.direction, new Set(PRESETS.portefeuille))
    expect(home).toEqual({ mapLink: true, teamLoad: true, teamOverload: true, arbitrate: true, workshop: true, myWork: true, myWeek: true })
    expect(ids(onlyShown(steps, new Set()))).toContain('peak')
  })

  it('Équipe (Claire, Service numérique) : ni carte, ni charge des équipes, ni « Simuler un arbitrage »', () => {
    const hidden = new Set<string>(PRESETS.equipe)
    expect(homeBlocks(members.direction, hidden)).toEqual({ mapLink: false, teamLoad: false, teamOverload: false, arbitrate: false, workshop: false, myWork: true, myWeek: true })
    expect(ids(onlyShown(steps, hidden))).toEqual(['project', 'task', 'setup'])
  })

  it('masquer un module ne change pas les données : la liste d’origine est intacte', () => {
    const before = JSON.stringify(steps)
    onlyShown(steps, new Set(PRESETS.equipe))
    expect(JSON.stringify(steps)).toBe(before)
  })
})

describe('usage × taille × profil (lot EA) : menu, accueil, premiers pas et aide concordent', () => {
  for (const usage of ['projets', 'pilotage', 'complet'] as const) {
    const { pilotage, gestion } = usageSwitches(usage)
    for (const size of presets) {
      const hidden = compose(pilotage, gestion, PRESETS[size])
      for (const [who, me] of Object.entries({ ...members, ...externals })) {
        it(`${usage} · ${size} × ${who}`, () => {
          expect(usageOf(hidden)).toBe(usage)
          const nav = navFor(me, hidden)
          const menu = [...nav.main, ...nav.explore, ...nav.admin].map((i) => i.id as string)
          for (const x of [...onlyShown(steps, hidden), ...onlyShown(articles, hidden)]) {
            const module = ('module' in x && x.module) || moduleOfLink(x.link)
            if (module) expect(hidden.has(module)).toBe(false)
          }
          // La fiche projet ne dépend d'aucun usage
          expect(ids(onlyShown(articles, hidden))).toContain('fiche')
          expect(menu).toContain('portfolio')
          if (!gestion) {
            expect(menu).not.toContain('planning')
            expect(ids(onlyShown(steps, hidden))).not.toContain('task')
            expect(homeBlocks(me, hidden)).toMatchObject({ myWork: false, myWeek: false })
          }
          if (!pilotage) for (const gone of ['map', 'peak', 'plan']) expect(menu).not.toContain(gone)
          // Un usage actif garde son cœur : la vue d'ensemble pour un membre, le planning
          if (pilotage && me.is_member) expect(menu).toContain('map')
          if (gestion) expect(menu).toContain('planning')
        })
      }
    }
  }
})
