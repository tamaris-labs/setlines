import { describe, expect, it } from 'vitest'

import { defaultPreset } from './modules'

// Taille proposée à la création d'une organisation (0.6.1, P1) : mêmes seuils que le serveur
// (`backend/app/organisation/modules.py`), public et privé.
describe('taille proposée selon le nombre de personnes', () => {
  it.each([
    [1, 'equipe'],
    [8, 'equipe'],
    [20, 'equipe'],
    [21, 'structure'],
    [60, 'structure'],
    [150, 'structure'],
    [151, 'portefeuille'],
    [400, 'portefeuille'],
  ])('%i personnes : %s, quel que soit le secteur', (n, size) => {
    expect(defaultPreset('public', n)).toBe(size)
    expect(defaultPreset('private', n)).toBe(size)
  })

  it('non renseigné ou vide : la règle par secteur', () => {
    expect(defaultPreset('public')).toBe('portefeuille')
    expect(defaultPreset('private', null)).toBe('equipe')
    expect(defaultPreset('public', undefined)).toBe('portefeuille')
  })
})
