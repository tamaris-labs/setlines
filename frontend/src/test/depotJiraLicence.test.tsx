// @vitest-environment jsdom
// Réglages › Fonctions sans licence Pro (vérification de la 1.0.8, 13/12) : le titre « Dépôt de
// code et Jira » restait seul, sans contenu. Sans licence, ni panneau ni appel ; depuis la 1.1.1
// (propriétaire, 13/12), un mot dit que la fonction est Pro, au lieu d'une disparition silencieuse.
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { fakeMe, renderScreen, stubApi, stubBrowser, type Rendered } from './renderScreen'
import { DevLinksSection } from '../domains/organisation/DevLinksSection'
import { proPresente } from './socle'

let shown: Rendered | null = null

beforeEach(() => {
  vi.spyOn(console, 'error').mockImplementation(() => undefined)
  stubBrowser()
})

afterEach(() => {
  shown?.unmount()
  shown = null
  vi.restoreAllMocks()
})

const modules = (unlicensed: string[]) => ({
  preset: 'portefeuille',
  hidden: [],
  modules: { code_link: 'Lien avec le dépôt de code' },
  presets: { equipe: [], structure: [], portefeuille: [] },
  pilotage: true,
  gestion: true,
  usage: 'complet',
  size: 'portefeuille',
  groups: { pilotage: [], gestion: ['code_link'], commun: [] },
  declared_size: 'portefeuille',
  pro: ['code_link'],
  unlicensed,
  sizes: { code_link: ['portefeuille'] },
})
const other = { '/admin/code-link': { enabled: false, repos: [] }, '/admin/jira': { enabled: false, sites: [] } }
const devCalls = (calls: string[]) => calls.filter((c) => /^\/admin\/(code-link|jira)/.test(c.split('?')[0]))

describe('Dépôt de code et Jira dans Réglages › Fonctions', () => {
  it('sans licence qui ouvre le lien, un mot « version Pro », ni panneau ni appel', async () => {
    const calls = stubApi({ '/auth/me': { ...fakeMe, hidden_modules: ['code_link'] }, '/admin/modules': modules(['code_link']), ...other })
    shown = await renderScreen(<DevLinksSection />, '#/parametrage?onglet=fonctions')
    expect(shown.errors.map((e) => e.message)).toEqual([])
    expect(shown.container.textContent).toContain('version Pro, ouverte par une licence')
    expect(devCalls(calls)).toEqual([])
  })

  // Le panneau vient de la version Pro : sans elle (socle publié), la licence n'a rien à ouvrir
  it.runIf(proPresente)('avec la licence, la section paraît', async () => {
    stubApi({ '/auth/me': { ...fakeMe, hidden_modules: [] }, '/admin/modules': modules([]), ...other })
    shown = await renderScreen(<DevLinksSection />, '#/parametrage?onglet=fonctions')
    expect(shown.errors.map((e) => e.message)).toEqual([])
    expect(shown.container.textContent).toContain('Dépôt de code et Jira')
    expect(shown.container.textContent).not.toContain('version Pro, ouverte par une licence')
  })
})
