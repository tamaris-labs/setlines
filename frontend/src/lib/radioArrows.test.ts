import { describe, expect, it } from 'vitest'

import { nextRadio } from './radioArrows'

describe('flèches d’un groupe radio', () => {
  it('avance et recule en boucle', () => {
    expect(nextRadio('ArrowRight', 0, 3)).toBe(1)
    expect(nextRadio('ArrowDown', 2, 3)).toBe(0)
    expect(nextRadio('ArrowLeft', 0, 3)).toBe(2)
    expect(nextRadio('ArrowUp', 1, 3)).toBe(0)
  })

  it('Début et Fin vont aux extrémités ; une autre touche ne fait rien', () => {
    expect(nextRadio('Home', 2, 3)).toBe(0)
    expect(nextRadio('End', 0, 3)).toBe(2)
    expect(nextRadio('Enter', 0, 3)).toBeNull()
    expect(nextRadio('ArrowRight', 0, 0)).toBeNull()
  })
})
