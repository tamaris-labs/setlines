import { createElement } from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it } from 'vitest'

import { AccessDenied } from '../components/AccessDenied'
import { canCreateProject, pageDenial, showHistoryControls } from './pageGuard'
import { routesFor } from './router'

const member = { is_member: true, is_admin: false }
const admin = { is_member: true, is_admin: true }
const guest = { is_member: false, is_admin: false }

/** Parties visibles de la rc.25 (B-29, S-32) : refus explicites, lecture seule, version livrée. */
describe('Nouveau projet', () => {
  it('est réservé aux membres : ni invité ni prestataire', () => {
    expect(canCreateProject(member)).toBe(true)
    expect(canCreateProject(guest)).toBe(false)
    expect(pageDenial('new', guest)).toContain('réservée aux membres')
    expect(pageDenial('import', guest)).toContain('réservée aux membres')
    expect(pageDenial('new', member)).toBeNull()
    expect(pageDenial('import', admin)).toBeNull()
  })
})

describe('Écrans réservés sans appel refusé (R6, 0.2.1)', () => {
  it('Équipes et Comités refusés à un invité', () => {
    expect(pageDenial('teams', guest)).toContain('réservée aux membres')
    expect(pageDenial('committees', guest)).toContain('réservée aux membres')
  })
  it('Arbitrage et Comités refusés avant l’appel à un membre sans droit', () => {
    const contributor = { ...member, can_arbitrate: false, can_read_peak: false, can_read_committees: false }
    expect(pageDenial('peak', contributor)).toContain('arbitrage')
    expect(pageDenial('committees', contributor)).toContain('comités')
    expect(pageDenial('peak', { ...contributor, can_read_peak: true })).toBeNull()
    // L'atelier et l'historique disent la même chose que l'Arbitrage : un seul message (0.3.1)
    expect(pageDenial('workshop', contributor)).toBe(pageDenial('peak', contributor))
    expect(pageDenial('decisions', contributor)).toBe(pageDenial('peak', contributor))
    expect(pageDenial('committees', { ...contributor, can_read_committees: true })).toBeNull()
  })
})

describe('Annuler et Rétablir', () => {
  const none = { can_edit: false, can_update_progress: false }
  it('sont masqués en lecture seule', () => {
    expect(showHistoryControls(none, false)).toBe(false)
    expect(showHistoryControls(none, true)).toBe(false)
    expect(showHistoryControls(undefined, true)).toBe(false)
  })
  it('sont là pour qui modifie le planning', () => {
    expect(showHistoryControls({ can_edit: true, can_update_progress: true }, false)).toBe(true)
  })
  it('un contributeur ne les voit qu’après un changement', () => {
    const contributor = { can_edit: false, can_update_progress: true }
    expect(showHistoryControls(contributor, false)).toBe(false)
    expect(showHistoryControls(contributor, true)).toBe(true)
  })
})

describe('refus explicite', () => {
  it('Qualité des données : membres seulement', () => {
    expect(pageDenial('quality', guest)).toBe('Cette page est réservée aux membres de l’organisation.')
    expect(pageDenial('quality', member)).toBeNull()
  })
  it('Réglages : administration seulement', () => {
    expect(pageDenial('setup', member)).toBe('Cette page est réservée à l’administration de l’organisation.')
    expect(pageDenial('setup', guest)).not.toBeNull()
    expect(pageDenial('setup', admin)).toBeNull()
  })
  it('pages des membres : un invité lit pourquoi (#311)', () => {
    for (const page of ['map', 'plan', 'lineup', 'procurement'] as const) {
      expect(pageDenial(page, guest)).toBe('Cette page est réservée aux membres de l’organisation.')
      expect(pageDenial(page, member)).toBeNull()
    }
  })
  it('les autres pages ne sont pas concernées', () => {
    expect(pageDenial('planning', guest)).toBeNull()
    expect(pageDenial('portfolio', guest)).toBeNull()
  })
  it('s’affiche avec son message, pas une page vide', () => {
    const html = renderToStaticMarkup(createElement(AccessDenied, { message: 'Cette page est réservée à l’administration de l’organisation.' }))
    expect(html).toContain('role="alert"')
    expect(html).toContain('Cette page est réservée à l’administration de l’organisation.')
  })
})

describe('Design system', () => {
  it('n’existe qu’en développement', () => {
    expect(routesFor(true).some((r) => r.id === 'design')).toBe(true)
    expect(routesFor(false).some((r) => r.id === 'design')).toBe(false)
    // Les autres entrées sont identiques
    expect(routesFor(false)).toHaveLength(routesFor(true).length - 1)
  })
})
