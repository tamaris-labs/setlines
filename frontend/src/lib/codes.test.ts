import { describe, expect, it } from 'vitest'

import { formatCode, parseCode } from './codes'

describe('codes lisibles', () => {
  it('forme le code', () => {
    expect(formatCode('project', 12)).toBe('P-12')
    expect(formatCode('decision', 3)).toBe('DC-3')
    expect(formatCode('request', 4)).toBe('D-4')
    expect(formatCode('task', null)).toBeNull()
    expect(formatCode('task', 0)).toBeNull()
  })

  it('reconnaît un code tapé, comme le serveur', () => {
    expect(parseCode('p-12')).toEqual({ kind: 'project', number: 12 })
    expect(parseCode(' DC 7 ')).toEqual({ kind: 'decision', number: 7 })
    expect(parseCode('D-4')).toEqual({ kind: 'request', number: 4 })
    expect(parseCode('dc-4')).toEqual({ kind: 'decision', number: 4 })
    expect(parseCode('T12')).toEqual({ kind: 'task', number: 12 })
    for (const text of ['', 'P-', 'X-12', 'P-0', 'P-12a', 'Portail', '12']) expect(parseCode(text)).toBeNull()
  })
})
