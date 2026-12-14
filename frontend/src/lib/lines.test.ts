import { describe, expect, it } from 'vitest'

import { isMultiline, parseLines } from './lines'

describe('parseLines', () => {
  it('fait une tâche par ligne et ignore les lignes vides', () => {
    expect(parseLines('Écran\n\nJeton\n')).toEqual([
      { title: 'Écran', depth: 0 },
      { title: 'Jeton', depth: 0 },
    ])
  })
  it('lit l’indentation comme sous-tâche et retire les puces', () => {
    expect(parseLines('- Écran de connexion\n  - message d’erreur\n\t[ ] lien oublié\n2. Jeton')).toEqual([
      { title: 'Écran de connexion', depth: 0 },
      { title: 'message d’erreur', depth: 1 },
      { title: 'lien oublié', depth: 1 },
      { title: 'Jeton', depth: 0 },
    ])
  })
  it('ne commence jamais par une sous-tâche', () => {
    expect(parseLines('    décalée\nsuite')[0].depth).toBe(0)
  })
  it('reconnaît un collage de plusieurs lignes', () => {
    expect(isMultiline('une seule')).toBe(false)
    expect(isMultiline('a\r\nb')).toBe(true)
  })
})
