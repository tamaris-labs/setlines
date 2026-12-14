/**
 * Un test par taille (P11, 0.6.5) : en Équipe, Structure et Portefeuille, pour chaque usage et
 * chaque profil, aucune entrée de menu, aucune page de la palette et aucun lien écrit en dur ne
 * mène à un module coupé. Et la palette garde toute page autorisée, même sortie du menu (P7).
 * Les articles d'aide et les premiers pas ont leur pendant côté serveur (tests/test_sizes.py).
 */
import { describe, expect, it } from 'vitest'

import { compose, isShown, MODULE_OF_PAGE, moduleOfLink, PRESETS, usageSwitches, type Preset } from './modules'
import { navFor, palettePages } from './nav'

const base = { account_type: 'member' as const, is_member: true, is_admin: false, can_arbitrate: false, platform_admin: false, top_role: null }
const profiles = {
  direction: { ...base, is_admin: true, can_arbitrate: true, can_read_peak: true, can_read_committees: true, top_role: 'admin' as const },
  manager: { ...base, top_role: 'manager' as const, in_team: true, can_read_peak: true },
  contributor: { ...base, top_role: 'contributor' as const, in_team: true },
  reader: { ...base, can_read_committees: true },
  vendor: { ...base, account_type: 'vendor' as const, is_member: false, top_role: 'contributor' as const },
}
const sizes = Object.keys(PRESETS) as Preset[]
const usages = ['projets', 'pilotage', 'complet'] as const

for (const size of sizes) {
  describe(`taille ${size} : rien ne mène à un module coupé (P11)`, () => {
    for (const usage of usages) {
      const { pilotage, gestion } = usageSwitches(usage)
      const hidden = compose(pilotage, gestion, PRESETS[size])
      for (const [who, me] of Object.entries(profiles)) {
        it(`${usage} × ${who} : menu et palette`, () => {
          for (const flags of [{}, { reads_procurement: true, has_skills: true }]) {
            const nav = navFor({ ...me, ...flags }, hidden)
            for (const item of [...nav.main, ...nav.explore, ...nav.more, ...nav.admin, ...palettePages({ ...me, ...flags }, hidden, true)]) {
              expect(isShown({ page: item.id }, hidden), `${item.id}`).toBe(true)
              const module = MODULE_OF_PAGE[item.id]
              if (module) expect(hidden.has(module), `${item.id}`).toBe(false)
            }
          }
        })

        it(`${usage} × ${who} : la palette garde toute page autorisée, au menu ou non (P7)`, () => {
          // Les drapeaux de P7 ne décident que du menu : la palette est la même avec ou sans eux
          const without = palettePages(me, hidden).map((i) => i.id).sort()
          const withAll = palettePages({ ...me, reads_procurement: true, has_skills: true }, hidden).map((i) => i.id).sort()
          expect(without).toEqual(withAll)
          const nav = navFor(me, hidden)
          for (const item of nav.more) expect(without).toContain(item.id)
        })
      }
    }
  })
}

/**
 * Liens écrits en dur vers l'écran d'un module : chaque fichier qui en porte un les garde par le
 * module (`hidden`, `isShown`, `shownLink`, un bloc de `homeBlocks`) ou appartient à ce module.
 */
const sources = import.meta.glob('../**/*.tsx', { query: '?raw', import: 'default', eager: true }) as Record<string, string>
/** Écrans d'un module : leurs liens internes vivent et meurent avec lui */
const OWN: Record<string, string[]> = {
  peak: ['WorkshopPage', 'DecisionsPage', 'PeakPage'],
  governance: ['CommitteesPage', 'QualityPage'],
  plan: ['PlanPage'],
  procurement: ['ProcurementPage'],
  teams: ['TeamsPage', 'TeamPage'],
  skills: ['SkillsPage'],
  map: ['MapPage'],
}
const GUARD = /[hH]idden(?:Modules)?\.has\(|\b[a-z]+Hidden\b|isShown\(|shownLink\(|blocks\.[a-zA-Z]+|\barbitrate\b|toPeak\(|\bto\(/

describe('liens écrits en dur vers un module (P11)', () => {
  it('chaque fichier qui lie l’écran d’un module le garde par ce module', () => {
    const unguarded: string[] = []
    for (const [path, text] of Object.entries(sources)) {
      if (path.includes('.test.')) continue
      for (const [, link] of text.matchAll(/["'`](#\/[a-z-]+)(?:\?[^"'`]*)?["'`]/g)) {
        const module = moduleOfLink(link)
        if (!module) continue
        const own = (OWN[module] ?? []).some((name) => path.endsWith(`/${name}.tsx`))
        if (!own && !GUARD.test(text)) unguarded.push(`${path} → ${link}`)
      }
    }
    expect(unguarded).toEqual([])
  })
})
