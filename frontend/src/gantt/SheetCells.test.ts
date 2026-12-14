import { describe, expect, it } from 'vitest'

import { escapeClears } from './SheetCells'

describe('Échap vide la sélection (vérification 0.4.0)', () => {
  const inside = (role: string | null) => ({ closest: (s: string) => (role && s.includes(role) ? {} : null) })
  it('où que soit le focus dans le Planning', () => {
    expect(escapeClears('Escape', inside(null))).toBe(true)
    expect(escapeClears('Escape', null)).toBe(true)
  })
  it('sauf dans une fenêtre ou un menu, et seulement pour Échap', () => {
    expect(escapeClears('Escape', inside('dialog'))).toBe(false)
    expect(escapeClears('Escape', inside('menu'))).toBe(false)
    expect(escapeClears('Enter', inside(null))).toBe(false)
  })
})
