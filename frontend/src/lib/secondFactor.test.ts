import { describe, expect, it } from 'vitest'

import { burstLabel, groupKey } from './secondFactor'

describe('second facteur', () => {
  it('groupe la clé par quatre', () => {
    expect(groupKey('JBSWY3DPEHPK3PXP')).toBe('JBSW Y3DP EHPK 3PXP')
    expect(groupKey('ABCDEF')).toBe('ABCD EF')
    expect(groupKey('')).toBe('')
  })

  it('décrit une rafale', () => {
    expect(burstLabel({ scope: 'account', name: 'Alice', count: 5, start: '' })).toBe('5 échecs pour Alice')
    expect(burstLabel({ scope: 'organisation', name: null, count: 21, start: '' })).toBe('21 échecs dans l’organisation')
  })
})
