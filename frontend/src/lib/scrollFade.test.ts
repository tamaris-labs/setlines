import { describe, expect, it } from 'vitest'

import { fadeSide } from './scrollFade'

describe('fondu d’une rangée qui défile', () => {
  it('ne dit rien quand tout tient', () => {
    expect(fadeSide(0, 300, 300)).toBe('')
    expect(fadeSide(0, 301, 300)).toBe('')
  })
  it('montre ce qui reste à lire', () => {
    expect(fadeSide(0, 600, 300)).toBe('end')
    expect(fadeSide(150, 600, 300)).toBe('both')
    expect(fadeSide(300, 600, 300)).toBe('start')
    // De droite à gauche
    expect(fadeSide(-300, 600, 300)).toBe('start')
  })
})
