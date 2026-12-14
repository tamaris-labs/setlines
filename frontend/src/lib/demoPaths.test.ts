// @vitest-environment jsdom
import { beforeEach, describe, expect, it } from 'vitest'

import type { Persona } from '../api'
import { availablePaths, DEMO_PATHS, demoPath, FULL_STEP, pathPersona, setDemoPath, shownSteps } from './demoPaths'
import { DEMO_MODES, hiddenFor, PRESETS, smallTeam } from './modules'
import { navFor } from './nav'

const persona = (name: string, organisation: string, account_type: Persona['account_type'] = 'member'): Persona =>
  ({ user: { id: name, name, email: `${name}@x`, title: null }, account_type, company: null, summary: '', organisation }) as unknown as Persona

const list = [
  persona('Sophie Garnier', 'Commune'),
  persona('Claire Morel', 'Service numérique'),
  persona('Camille Morel', 'Atelier'),
  persona('Olivier Marchand', 'Orvane'),
  persona('Sébastien Vidal', 'Service numérique', 'vendor'),
]

beforeEach(() => localStorage.clear())

describe('démonstration en deux temps (1.1.1)', () => {
  it('public ou privé, petite équipe ou toute l’organisation : le bon jeu et le bon profil', () => {
    expect(availablePaths(list)).toEqual(['public-team', 'private-team', 'public-organisation', 'private-organisation'])
    expect(pathPersona(list, 'public-team')?.organisation).toBe('Service numérique')
    expect(pathPersona(list, 'private-team')?.organisation).toBe('Atelier')
    expect(pathPersona(list, 'public-organisation')?.user.name).toBe('Sophie Garnier')
    expect(pathPersona(list, 'private-organisation')?.user.name).toBe('Olivier Marchand')
  })

  it('une personne absente (démonstration d’une autre langue) : son parcours ne se propose pas', () => {
    expect(availablePaths([persona('Olivier Marchand', 'Orvane (EN)')])).toEqual(['private-organisation'])
  })

  it('la petite équipe s’ouvre en mode « Petite équipe » et finit par le passage au mode complet', () => {
    expect(DEMO_PATHS['public-team'].mode).toBe('petite')
    expect(DEMO_PATHS['public-team'].steps.at(-1)).toBe(FULL_STEP)
    expect(DEMO_PATHS['public-organisation'].mode).toBeNull()
    // Plus réduit que la taille Équipe : ni sprints ni fonctions Pro
    const hidden = new Set<string>(DEMO_MODES.petite.hidden)
    expect(PRESETS.equipe.every((m) => hidden.has(m))).toBe(true)
    expect(['sprints', 'pptx', 'ai_actions'].every((m) => hidden.has(m))).toBe(true)
    expect(['planning', 'work', 'time'].some((m) => hidden.has(m))).toBe(false)
  })

  it('le menu réduit : Mon travail, Projets, Planning, Demandes ; l’administration garde son groupe', () => {
    const me = { account_type: 'member' as const, is_member: true, is_admin: true, can_arbitrate: true, platform_admin: false, top_role: 'admin' as const }
    const nav = navFor(me, new Set(DEMO_MODES.petite.hidden), true)
    expect(nav.main.map((i) => i.id)).toEqual(['dashboard', 'portfolio', 'planning', 'lineup'])
    expect(nav.main[0].label).toBe('Mon travail')
    expect(nav.explore).toEqual([])
    expect(nav.admin.map((i) => i.id)).toEqual(['crew', 'setup', 'feedback'])
    // Le mode ne vaut qu'en démonstration, et seulement s'il est choisi
    expect(smallTeam({ demo_organisation: true }, 'petite')).toBe(true)
    expect(smallTeam({ demo_organisation: false }, 'petite')).toBe(false)
    expect(smallTeam({ demo_organisation: true }, 'portefeuille')).toBe(false)
  })

  it('montée vers le mode complet : mêmes données, les modules reviennent', () => {
    const me = { demo_organisation: true, hidden_modules: PRESETS.equipe }
    expect(hiddenFor(me, 'petite').has('sprints')).toBe(true)
    expect(hiddenFor(me, 'portefeuille').size).toBe(0)
  })

  it('les étapes dont l’écran est masqué ne se montrent pas', () => {
    const steps = shownSteps(DEMO_PATHS['public-organisation'], new Set(['peak']))
    expect(steps.map((s) => s.link)).not.toContain('#/peak')
    expect(steps.map((s) => s.link)).toContain('#/plan')
  })

  it('le parcours choisi se garde le temps de la visite', () => {
    expect(demoPath()).toBeNull()
    setDemoPath('private-team')
    expect(demoPath()?.person).toBe('Camille Morel')
    setDemoPath(null)
    expect(demoPath()).toBeNull()
  })
})
