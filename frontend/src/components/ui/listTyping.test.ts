import { describe, expect, it } from 'vitest'

import { looksLikeLog, NUMBER_TYPED } from './listTyping'

describe('éditeur : listes et journaux (D22)', () => {
  it('reconnaît un numéro tapé en début d’élément', () => {
    expect(NUMBER_TYPED.test('2. ')).toBe(true)
    expect(NUMBER_TYPED.test('12) ')).toBe(true)
    expect(NUMBER_TYPED.test('2.5 ')).toBe(false)
  })

  it('reconnaît un journal collé, pas une phrase', () => {
    expect(looksLikeLog('2026-11-17 10:02:11 ERROR échec\n2026-11-17 10:02:12 INFO reprise')).toBe(true)
    expect(looksLikeLog('Traceback (most recent call last):\n  File "a.py", line 1')).toBe(true)
    expect(looksLikeLog('Une seule ligne avec error')).toBe(false)
    expect(looksLikeLog('Première idée.\nSeconde idée.')).toBe(false)
  })
})
