import { describe, expect, it } from 'vitest'

import { addGesture, basketMarkdown, countBy, filterRows, gestureOf, OPEN_STATES, page, refTarget, removeGesture, stateTone, toggle, TYPES, type SyntheseRow } from './synthese'

const rows: SyntheseRow[] = [
  { type: 'Version', element: 'Première version candidate', state: 'Livré', version: 'rc.1', ref: 'versions/v0.1.0-rc.1.md' },
  { type: 'Correction', element: 'Jalons qui se chevauchent', state: 'En cours', version: 'rc.18', ref: '#149' },
  { type: 'Idée', element: 'Chat interne', state: 'Écarté', version: '—', ref: 'reste-a-faire.md' },
  { type: 'Idée', element: 'Fil unique des demandes', state: 'À décider', version: '—', ref: 'feuille-de-route.md' },
]

describe('synthèse du suivi', () => {
  it('sans filtre, garde tout', () => {
    expect(filterRows(rows, { types: [], states: [], term: '' })).toHaveLength(4)
  })

  it('filtre par type, par état et par mot sans accents', () => {
    expect(filterRows(rows, { types: ['Idée'], states: [], term: '' }).map((r) => r.element)).toEqual(['Chat interne', 'Fil unique des demandes'])
    expect(filterRows(rows, { types: ['Idée'], states: ['Écarté'], term: '' }).map((r) => r.element)).toEqual(['Chat interne'])
    expect(filterRows(rows, { types: [], states: [], term: 'premiere' }).map((r) => r.element)).toEqual(['Première version candidate'])
    expect(filterRows(rows, { types: [], states: [], term: '#149' })).toHaveLength(1)
    expect(filterRows(rows, { types: [], states: [], term: 'rc.18' })).toHaveLength(1)
  })

  it('compte par type dans l’ordre donné, zéros compris', () => {
    expect(countBy(rows, 'type', TYPES)).toEqual([
      ['Fonction', 0],
      ['Correction', 1],
      ['Idée', 2],
      ['Version', 1],
      ['Backlog', 0],
      ['Demande', 0],
    ])
  })

  it('colore les états', () => {
    expect(stateTone('Livré')).toBe('calm')
    expect(stateTone('En cours')).toBe('accent')
    expect(stateTone('À décider')).toBe('swell')
    expect(stateTone('Prévu')).toBe('neutral')
    expect(stateTone('Inconnu')).toBe('neutral')
  })

  it('ajoute ou retire une puce', () => {
    expect(toggle(['Idée'], 'Version')).toEqual(['Idée', 'Version'])
    expect(toggle(['Idée', 'Version'], 'Idée')).toEqual(['Version'])
  })

  it('mène une référence à son issue ou à son document copié', () => {
    expect(refTarget('#149')).toEqual({ kind: 'issue', label: '#149', url: 'https://github.com/tamaris-labs/setlines/issues/149' })
    const docs = ['reste-a-faire', 'versions/v0.1.0-rc.1']
    expect(refTarget('versions/v0.1.0-rc.1.md', docs)).toEqual({ kind: 'doc', label: 'notes', id: 'versions/v0.1.0-rc.1' })
    expect(refTarget('reste-a-faire.md', docs)).toEqual({ kind: 'doc', label: 'reste-a-faire', id: 'reste-a-faire' })
    expect(refTarget('etudes/charge.md', docs)).toEqual({ kind: 'text', label: 'etudes/charge.md' })
    expect(refTarget('—')).toEqual({ kind: 'text', label: '' })
  })

  it('ouvre sur ce qui reste à faire, par pages de 15 (rc.21.1)', () => {
    expect(filterRows(rows, { types: [], states: OPEN_STATES, term: '' }).map((r) => r.state)).toEqual(['En cours', 'À décider'])
    const many = Array.from({ length: 40 }, (_, i) => i)
    expect(page(many, false)).toHaveLength(15)
    expect(page(many, true)).toHaveLength(40)
    expect(stateTone('À publier')).toBe('swell')
  })

  it('les gestes remplissent un panier, sans rien modifier, et produisent un texte pour la session', () => {
    let basket = addGesture([], { kind: 'drop', row: rows[2] })
    basket = addGesture(basket, { kind: 'priority', row: rows[3] })
    basket = addGesture(basket, { kind: 'state', row: rows[3], state: 'Prévu' })
    expect(basket).toHaveLength(2)
    expect(gestureOf(basket, rows[3])).toEqual({ kind: 'state', row: rows[3], state: 'Prévu' })
    const md = basketMarkdown(basket, 'abc1234')
    expect(md).toContain('docs/synthese.md')
    expect(md).toContain('commit abc1234')
    expect(md).toContain('| Idée | Chat interne | — | reste-a-faire.md | passer à « Écarté » (était « Écarté ») |')
    expect(md).toContain('passer de « À décider » à « Prévu »')
    expect(rows[3].state).toBe('À décider')
    expect(removeGesture(basket, rows[2])).toHaveLength(1)
    expect(basketMarkdown([])).toBe('')
  })

  it('échappe les barres verticales d’un élément', () => {
    const r = { type: 'Idée', element: 'A | B', state: 'Prévu', version: '—', ref: '—' }
    expect(basketMarkdown([{ kind: 'drop', row: r }])).toContain('A \\| B')
  })
})
