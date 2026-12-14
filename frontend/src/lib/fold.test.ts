import { describe, expect, it } from 'vitest'

import { foldList, moreLabel } from './fold'

describe('foldList', () => {
  const items = ['a', 'b', 'c', 'd', 'e', 'f']

  it('montre les premiers et compte les autres', () => {
    expect(foldList(items, false)).toEqual({ shown: ['a', 'b', 'c'], rest: 3 })
    expect(foldList(items, false, 4)).toEqual({ shown: ['a', 'b', 'c', 'd'], rest: 2 })
  })

  it('montre tout une fois dépliée', () => {
    expect(foldList(items, true)).toEqual({ shown: items, rest: 0 })
  })

  it('ne replie pas pour cacher un seul élément', () => {
    expect(foldList(['a', 'b', 'c', 'd'], false)).toEqual({ shown: ['a', 'b', 'c', 'd'], rest: 0 })
    expect(foldList(['a', 'b', 'c', 'd', 'e'], false)).toEqual({ shown: ['a', 'b', 'c'], rest: 2 })
  })

  it('accorde le libellé', () => {
    expect(moreLabel(1)).toBe('Voir l’autre')
    expect(moreLabel(7)).toBe('Voir les 7 autres')
  })
})
