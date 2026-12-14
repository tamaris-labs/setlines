import { describe, expect, it } from 'vitest'

import { batchSummary, headState, toggleKey, toggleShown } from './selection'

/** Actions groupées (0.8.0, étude `actions-groupees.md` § 3.3) */
describe('sélection de lignes', () => {
  const order = ['a', 'b', 'c', 'd', 'e']

  it('coche puis décoche une ligne', () => {
    const one = toggleKey(new Set(), 'b', order, null, false)
    expect([...one]).toEqual(['b'])
    expect([...toggleKey(one, 'b', order, 'b', false)]).toEqual([])
  })

  it('Maj et clic : tout l’intervalle prend l’état de la ligne touchée, dans un sens ou l’autre', () => {
    expect([...toggleKey(new Set(['b']), 'd', order, 'b', true)].sort()).toEqual(['b', 'c', 'd'])
    expect([...toggleKey(new Set(['d']), 'a', order, 'd', true)].sort()).toEqual(['a', 'b', 'c', 'd'])
    expect([...toggleKey(new Set(order), 'c', order, 'a', true)].sort()).toEqual(['d', 'e'])
  })

  it('la case d’en-tête ne touche que les lignes affichées', () => {
    const shown = ['a', 'b']
    expect(headState(new Set(['z']), shown)).toBe('none')
    expect(headState(new Set(['a']), shown)).toBe('some')
    const all = toggleShown(new Set(['z']), shown)
    expect([...all].sort()).toEqual(['a', 'b', 'z'])
    expect(headState(all, shown)).toBe('all')
    expect([...toggleShown(all, shown)]).toEqual(['z'])
  })

  it('le résultat dit ce qui est fait et la première raison d’un refus', () => {
    const done = (n: number) => `${n} faites`
    expect(batchSummary({ done: ['a', 'b'], refused: [], before: {} }, done)).toBe('2 faites')
    expect(batchSummary({ done: ['a'], refused: [{ id: 'b', reason: 'Vos droits' }, { id: 'c', reason: 'x' }], before: {} }, done)).toBe('1 faites, 2 refusés : Vos droits')
  })
})
