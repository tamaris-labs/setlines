import { describe, expect, it } from 'vitest'

import { countBy, filterRows, OPEN_STATES, STATES, stateTone, type SyntheseRow } from './synthese'

// 0.2.2 : « Backlog » (retenu sans version) et « Idée » (pas décidé) sont des états du suivi
const rows: SyntheseRow[] = [
  { type: 'Fonction', element: 'Rapport hebdomadaire', state: 'Backlog', version: '—', ref: 'audits' },
  { type: 'Fonction', element: 'Marge calculée', state: 'Idée', version: '—', ref: 'audits' },
  { type: 'Correction', element: 'Script gardé', state: 'Prévu', version: '0.2.2', ref: 'audits' },
  { type: 'Version', element: '0.2.1', state: 'Livré', version: '0.2.1', ref: 'versions' },
]

describe('états Backlog et Idée du suivi', () => {
  it('ont leur filtre et leur compte', () => {
    expect(STATES).toContain('Backlog')
    expect(STATES).toContain('Idée')
    const counts = Object.fromEntries(countBy(rows, 'state', STATES))
    expect(counts.Backlog).toBe(1)
    expect(counts['Idée']).toBe(1)
  })

  it('ont leur couleur', () => {
    expect(stateTone('Backlog')).toBe('accent')
    expect(stateTone('Idée')).toBe('swell')
  })

  it('restent visibles à l’ouverture', () => {
    expect(filterRows(rows, { types: [], states: OPEN_STATES, term: '' }).map((r) => r.state)).toEqual(['Backlog', 'Idée', 'Prévu'])
  })
})
