import { describe, expect, it } from 'vitest'

import { ICONS, iconOf, searchIcons } from './icons'

describe('icônes', () => {
  it('trouve par mot-clé français, sans tenir compte des accents', () => {
    expect(searchIcons('ecole').map(([n]) => n)).toContain('school')
    expect(searchIcons('eau').map(([n]) => n)).toContain('droplet')
    expect(searchIcons('réseau').map(([n]) => n)).toContain('network')
    expect(searchIcons('')).toHaveLength(ICONS.length)
  })

  it('ignore un nom inconnu', () => {
    expect(iconOf('school')).not.toBeNull()
    expect(iconOf('inconnue')).toBeNull()
    expect(iconOf(null)).toBeNull()
  })

  it('n’a pas de doublon', () => {
    expect(new Set(ICONS.map(([n]) => n)).size).toBe(ICONS.length)
  })
})
