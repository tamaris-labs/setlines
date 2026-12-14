// Réglages repliés (P6, 0.7.3) : chaque réglage replié a son pli dans les Réglages, s'ouvre par
// l'adresse et se trouve par la palette de commandes.
import { describe, expect, it } from 'vitest'

import { askedTab, FOLDED_SETTINGS, SETTING_TABS, settingHref, settingTarget, tabHref } from './setupSettings'

const sources = import.meta.glob(['../domains/organisation/SetupPage.tsx', '../components/CommandPalette.tsx'], { query: '?raw', import: 'default', eager: true }) as Record<string, string>
const setup = sources['../domains/organisation/SetupPage.tsx']
const palette = sources['../components/CommandPalette.tsx']

describe('réglages repliés', () => {
  it.each(FOLDED_SETTINGS.map((s) => [s.id, s]))('%s a son pli fermé dans les Réglages', (id) => {
    expect(setup).toContain(`foldedId('${id}')`)
  })

  it('les plis sont fermés par défaut', () => {
    expect(setup.match(/foldedId\('/g)?.length).toBe(FOLDED_SETTINGS.length)
    expect(setup).toMatch(/defaultOpen=\{false\}/)
  })

  it('l’adresse désigne le pli de son onglet, et rien d’autre', () => {
    const experts = FOLDED_SETTINGS.find((s) => s.id === 'experts')!
    expect(settingHref(experts)).toBe('#/parametrage?onglet=ia&reglage=experts')
    expect(settingTarget('ia', 'experts')).toBe('reglage-experts')
    expect(settingTarget('donnees', 'experts')).toBeNull()
    expect(settingTarget('ia', 'inconnu')).toBeNull()
    expect(settingTarget('ia', null)).toBeNull()
  })

  it('la palette de commandes propose chaque réglage replié et l’onglet de l’API', () => {
    expect(palette).toContain('FOLDED_SETTINGS')
    expect(palette).toContain('settingHref')
    expect(palette).toContain('SETTING_TABS')
  })

  it('« API et assistants » est un onglet des Outils ; l’ancienne adresse y mène (1.0.8)', () => {
    expect(SETTING_TABS.map((s) => s.id)).toEqual(['api'])
    expect(tabHref('api')).toBe('#/parametrage?onglet=api')
    expect(setup).toContain("{ id: 'api', label: tr('API et assistants')")
    expect(setup).toContain('<Tab value="api">')
    expect(askedTab('ia', 'api')).toBe('api')
    expect(askedTab('ia', 'experts')).toBe('ia')
    expect(askedTab('api', null)).toBe('api')
    expect(askedTab(null, null)).toBeNull()
  })
})
