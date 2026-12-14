import { describe, expect, it } from 'vitest'

import { barsHiddenAfter } from './scrollBars'

describe('barres qui s’effacent au défilement', () => {
  it('se retirent en descendant et reviennent en remontant', () => {
    expect(barsHiddenAfter(200, 260, 2000, false)).toBe(true)
    expect(barsHiddenAfter(260, 240, 2000, true)).toBe(false)
  })
  it('ignorent les petits mouvements', () => {
    expect(barsHiddenAfter(200, 203, 2000, true)).toBe(true)
    expect(barsHiddenAfter(200, 203, 2000, false)).toBe(false)
  })
  it('restent visibles près du haut et en bas de page', () => {
    expect(barsHiddenAfter(20, 60, 2000, false)).toBe(false)
    expect(barsHiddenAfter(1900, 1996, 2000, true)).toBe(false)
  })
})
