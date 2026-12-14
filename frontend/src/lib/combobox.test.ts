// @vitest-environment jsdom
import { beforeEach, describe, expect, it } from 'vitest'

import { arrange, filterOptions, normalize, pushRecent, readRecent, type ComboOption } from './combobox'

const options: ComboOption[] = [
  { id: 'a', label: 'Étude Énergie', hint: 'Cycle en V', group: 'Mes projets' },
  { id: 'b', label: 'Refonte du site', hint: 'Scrum', group: 'Programme Web' },
  { id: 'c', label: 'Migration messagerie', hint: 'Kanban', group: 'Programme Web' },
  { id: 'd', label: 'Archivage' },
]

beforeEach(() => localStorage.clear())

describe('normalize', () => {
  it('retire accents, casse et espaces en trop', () => {
    expect(normalize('  ÉTUDE   Énergie ')).toBe('etude energie')
  })
})

describe('filterOptions', () => {
  it('cherche sans accents ni casse, dans le libellé', () => {
    expect(filterOptions(options, 'etude').map((o) => o.id)).toEqual(['a'])
  })
  it('cherche dans l’indice et dans le groupe', () => {
    expect(filterOptions(options, 'scrum').map((o) => o.id)).toEqual(['b'])
    expect(filterOptions(options, 'programme web').map((o) => o.id)).toEqual(['b', 'c'])
  })
  it('exige chaque mot saisi', () => {
    expect(filterOptions(options, 'site kanban')).toEqual([])
  })
  it('rend tout pour une saisie vide', () => {
    expect(filterOptions(options, ' ')).toHaveLength(4)
  })
})

describe('arrange', () => {
  it('met les récents d’abord, puis les groupes dans l’ordre reçu, puis le reste', () => {
    const s = arrange(options, ['c'], 'Récents')
    expect(s.map((x) => x.title)).toEqual(['Récents', 'Mes projets', 'Programme Web', ''])
    expect(s[0].options.map((o) => o.id)).toEqual(['c'])
    expect(s[2].options.map((o) => o.id)).toEqual(['b'])
  })
  it('ignore un récent disparu et garde trois récents au plus', () => {
    const s = arrange(options, ['zz', 'a', 'b', 'c', 'd'], 'Récents')
    expect(s[0].options.map((o) => o.id)).toEqual(['a', 'b', 'c'])
  })
  it('n’affiche pas les récents pendant une recherche', () => {
    expect(arrange(options, ['a'], 'Récents', true).map((x) => x.title)).not.toContain('Récents')
  })
  it('garde le choix vide en tête', () => {
    const s = arrange([...options, { id: '', label: 'Personne' }], [], 'Récents')
    expect(s[0].options[0].id).toBe('')
  })
})

describe('récents', () => {
  it('garde les trois derniers, le plus récent d’abord, sans doublon', () => {
    for (const id of ['a', 'b', 'c', 'a', 'd']) pushRecent('project', id)
    expect(readRecent('project')).toEqual(['d', 'a', 'c'])
    expect(localStorage.getItem('setlines.recent.project')).toBe('["d","a","c"]')
  })
  it('ne garde rien sans clé ni pour un choix vide', () => {
    pushRecent(undefined, 'a')
    pushRecent('person', '')
    expect(readRecent('person')).toEqual([])
  })
  it('résiste à un stockage corrompu', () => {
    localStorage.setItem('setlines.recent.person', '{oups')
    expect(readRecent('person')).toEqual([])
  })
})
