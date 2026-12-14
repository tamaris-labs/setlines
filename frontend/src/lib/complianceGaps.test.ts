import { describe, expect, it } from 'vitest'

import { portfolioGapSentence } from './complianceGaps'

// Vérification des profils de la 0.8.6 : le Panorama disait « 23 en manque sur 26 projets suivis »
// quand les 26 étaient en manque, 3 en préparation n'étant pas sur la carte.
describe('conformité du portefeuille, phrase du Panorama', () => {
  it('compte tous les projets en manque, pas seulement ceux de la carte', () => {
    expect(portfolioGapSentence(26, 23, 26)).toMatch(/^26 en manque sur 26 projets suivis/)
  })
  it('dit ceux qui ne sont pas listés', () => {
    expect(portfolioGapSentence(26, 23, 26)).toContain('3 hors de la carte (en préparation ou terminés) ne sont pas listés.')
    expect(portfolioGapSentence(5, 4, 5)).toContain('1 hors de la carte (en préparation ou terminé) n’est pas listé.')
  })
  it('rien de plus quand tout est listé', () => {
    expect(portfolioGapSentence(4, 4, 9)).toBe('4 en manque sur 9 projets suivis, parmi ceux que vous lisez.')
  })
})
