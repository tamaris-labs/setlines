import { describe, expect, it } from 'vitest'

import type { Persona } from '../api'
import { loginMode, splitPersonas } from './demoEntry'

const persona = (name: string, organisation: string, recommended?: string): Persona => ({
  user: { id: name, name, email: `${name}@x`, title: null } as unknown as Persona['user'],
  account_type: 'member',
  company: null,
  summary: 'Lecteur',
  organisation,
  recommended: recommended ?? null,
})

describe('entrée de la démonstration (A08)', () => {
  it('chargement, démonstration, erreur à réessayer, ou connexion ordinaire', () => {
    expect(loginMode({ isPending: true })).toBe('loading')
    expect(loginMode({ isPending: false, error: { status: 403 } })).toBe('demo-invite')
    expect(loginMode({ isPending: false, data: [persona('Sophie', 'Commune')] })).toBe('demo')
    // Hors démonstration, le serveur répond 404 : la page reste la connexion par courriel
    expect(loginMode({ isPending: false, error: { status: 404 } })).toBe('standard')
    expect(loginMode({ isPending: false, error: { status: 502 } })).toBe('demo-error')
    expect(loginMode({ isPending: false, error: new TypeError('Failed to fetch') })).toBe('demo-error')
    expect(loginMode({ isPending: false, data: [] })).toBe('standard')
  })

  it('profils recommandés d’abord, dans l’ordre du serveur ; tous les profils par organisation', () => {
    const list = [
      persona('Sophie', 'Commune', 'Direction'),
      persona('Nadia', 'Commune'),
      persona('Marc', 'Commune', 'Pilote'),
      persona('Claire', 'Service numérique', 'Petite équipe'),
    ]
    const { recommended, organisations } = splitPersonas(list)
    expect(recommended.map((p) => p.user.name)).toEqual(['Sophie', 'Marc', 'Claire'])
    expect(organisations.map((o) => [o.name, o.people.length])).toEqual([
      ['Commune', 3],
      ['Service numérique', 1],
    ])
  })

  it('le groupe Formation réunit les stagiaires (N39)', () => {
    const yanis = { ...persona('Yanis', 'Commune'), group: 'formation', practice: 'Wi-Fi' }
    const { training } = splitPersonas([persona('Sophie', 'Commune', 'Direction'), yanis])
    expect(training.map((p) => p.user.name)).toEqual(['Yanis'])
  })
})
