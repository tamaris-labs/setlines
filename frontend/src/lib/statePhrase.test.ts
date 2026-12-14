import { describe, expect, it } from 'vitest'

import { statePhrase } from './statePhrase'

describe('statePhrase', () => {
  it('dit le nom, la mer, l’avancement et la fin prévue', () => {
    const s = statePhrase({ name: 'Groupe scolaire Sud', weather: 'rough', progress: 15, end: '2027-06-28' })
    expect(s).toContain('Groupe scolaire Sud : grosse mer, 15 % réalisé')
    expect(s).toContain('fin prévue le')
    expect(s).not.toContain('projetée')
  })
  it('ajoute la fin projetée quand elle glisse', () => {
    const s = statePhrase({ name: 'X', weather: 'calm', progress: 0, end: '2027-06-28', forecastEnd: '2028-09-07', slipDays: 437 })
    expect(s).toContain('(+437 j)')
  })
})
