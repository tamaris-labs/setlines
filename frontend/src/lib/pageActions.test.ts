import { describe, expect, it } from 'vitest'

import { splitActions } from './pageActions'

const secondary = [{ label: 'Enregistrer…' }, { label: 'Importer' }, { label: 'Exporter (CSV)' }]

describe('splitActions', () => {
  it("à l'ordinateur : les premières en boutons, le reste derrière l'icône", () => {
    const { shown, hidden, label } = splitActions(secondary, 1, false)
    expect(shown.map((a) => a.label)).toEqual(['Enregistrer…'])
    expect(hidden.map((a) => a.label)).toEqual(['Importer', 'Exporter (CSV)'])
    expect(label).toBe('Autres actions : importer, exporter (csv)')
  })

  it("au téléphone : tout derrière l'icône, le nom de l'icône dit ce qu'elle ouvre", () => {
    const { shown, hidden, label } = splitActions(secondary, 2, true)
    expect(shown).toEqual([])
    expect(hidden).toHaveLength(3)
    expect(label).toBe('Autres actions : enregistrer, importer, exporter (csv)')
  })

  it("assez de place : pas d'icône", () => {
    expect(splitActions(secondary, 3, false).hidden).toEqual([])
    expect(splitActions([], 0, true).hidden).toEqual([])
  })
})

describe('menuSections (0.7.2)', () => {
  it('range la saisie rapide après les imports, et une action destructive toujours en dernier', async () => {
    const { menuSections } = await import('./pageActions')
    const sections = menuSections([
      { label: 'Supprimer', danger: true },
      { label: 'Nouvelle tâche', group: 'quick' },
      { label: 'Importer', group: 'import' },
      { label: 'Clore' },
      { label: 'Exporter', group: 'export' },
    ])
    expect(sections.map((s) => s.map((a) => a.label))).toEqual([['Clore'], ['Exporter'], ['Importer'], ['Nouvelle tâche'], ['Supprimer']])
  })
})
