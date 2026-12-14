import { describe, expect, it } from 'vitest'

import { conflictProjects } from './conflictProjects'

describe('conflictProjects', () => {
  it('compte les projets non visibles au lieu de répéter le libellé', () => {
    const out = conflictProjects(['Projet non visible', 'Pistes cyclables', 'Projet non visible'], [null, 'p1', null])
    expect(out.map((x) => x.name)).toEqual(['2 projets non visibles', 'Pistes cyclables'])
    expect(out[1].id).toBe('p1')
  })
  it('garde le libellé d’un seul projet non visible', () => {
    expect(conflictProjects(['Projet non visible', 'A'], [null, 'a']).map((x) => x.name)).toEqual(['Projet non visible', 'A'])
  })
  it('dit « confidentiels » quand le serveur les nomme ainsi (1.0.6)', () => {
    const out = conflictProjects(['Projet confidentiel', 'A', 'Projet confidentiel'], [null, 'a', null])
    expect(out.map((x) => x.name)).toEqual(['2 projets confidentiels', 'A'])
  })
})
