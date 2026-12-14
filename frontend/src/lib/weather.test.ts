import { describe, expect, it } from 'vitest'
import { weatherSend } from './weather'

describe('weatherSend', () => {
  it('change la météo quand elle diffère', () => {
    expect(weatherSend('calm', 'swell')).toBe('change')
  })
  it('envoie des nouvelles avec la même météo et un commentaire (retour du 15 novembre)', () => {
    expect(weatherSend('calm', 'calm', 'Cotes relevées, commande passée lundi.')).toBe('news')
  })
  it('confirme, datée, la même météo sans commentaire (passe de design 0.3.0)', () => {
    expect(weatherSend('calm', 'calm')).toBe('confirm')
    expect(weatherSend('calm', 'calm', '   ')).toBe('confirm')
  })
})
