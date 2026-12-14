import { describe, expect, it } from 'vitest'

import { readFileSync } from 'node:fs'

import { avatarTone, initialsOf } from './Initials'

const tokens = readFileSync(new URL('../../styles/tokens.css', import.meta.url), 'utf8')

describe('initiales d’une personne (#311)', () => {
  it('prend le prénom et le nom', () => {
    expect(initialsOf('Julie Bernard')).toBe('JB')
    expect(initialsOf('Marc Lefèvre')).toBe('ML')
    expect(initialsOf('Anne-Sophie de la Tour')).toBe('AT')
    expect(initialsOf('élodie martin')).toBe('ÉM')
  })

  it('ne garde qu’une lettre pour un seul mot, rien pour un nom vide', () => {
    expect(initialsOf('Prestataire')).toBe('P')
    expect(initialsOf('')).toBe('')
    expect(initialsOf(null)).toBe('')
    expect(initialsOf('Jean Dupont (import)')).toBe('JD')
  })
})

describe('teinte de l’avatar (A1)', () => {
  it('est stable pour un même nom et reste dans les six jetons', () => {
    expect(avatarTone('Julie Bernard')).toBe(avatarTone(' julie bernard '))
    const tones = new Set(['Julie Bernard', 'Marc Lefèvre', 'Sophie Garnier', 'Karim Haddad', 'Nadia Benali', 'Paul Roux', 'Léa Petit', 'Hugo Martin'].map(avatarTone))
    for (const t of tones) {
      expect(t).toBeGreaterThanOrEqual(1)
      expect(t).toBeLessThanOrEqual(6)
    }
    expect(tones.size).toBeGreaterThan(2)
  })

  it('a ses six teintes en clair et en sombre dans les jetons', () => {
    for (let i = 1; i <= 6; i++) {
      expect(tokens.match(new RegExp(`--sl-avatar-${i}-bg:`, 'g'))?.length).toBe(2)
      expect(tokens.match(new RegExp(`--sl-avatar-${i}-ink:`, 'g'))?.length).toBe(2)
    }
  })
})
