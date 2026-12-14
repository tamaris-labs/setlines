// @vitest-environment jsdom
import { QueryClient } from '@tanstack/react-query'
import { describe, expect, it } from 'vitest'

import { readRecents, rememberRecent, setRecentsOwner } from './places'
import { switchSession } from './session'

describe('changement de personne', () => {
  it('oublie tout ce qui est personnel, « Mes actions » et « Mon travail » compris', () => {
    const qc = new QueryClient()
    qc.setQueryData(['me'], { user: { name: 'Thomas Roux' } })
    qc.setQueryData(['me', 'actions'], [{ text: 'Vérifier les licences' }])
    qc.setQueryData(['me', 'work'], [{ title: 'Retour d’expérience' }])
    qc.setQueryData(['projects'], [])
    switchSession(qc, null)
    expect(qc.getQueryData(['me', 'actions'])).toBeUndefined()
    expect(qc.getQueryData(['me', 'work'])).toBeUndefined()
    expect(qc.getQueryData(['projects'])).toBeUndefined()
    expect(qc.getQueryData(['me'])).toBeNull()
  })

  it('vide les récents à la déconnexion (1.0.9)', () => {
    localStorage.clear()
    setRecentsOwner('org:nathalie')
    rememberRecent({ key: 'p1:synthese', href: '#/projets/p1', label: 'Synthèse', detail: 'Refonte du SI logistique' })
    switchSession(new QueryClient(), null)
    expect(JSON.stringify({ ...localStorage })).not.toContain('Refonte du SI logistique')
    expect(readRecents()).toEqual([])
  })
})
