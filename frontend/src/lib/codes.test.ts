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
    // Tous les objets cités (1.2.1, relecture) : SE-3 ou CO-1 vus à l'écran se retrouvent aussi
    expect(parseCode('SE-3')).toEqual({ kind: 'meeting', number: 3 })
    expect(parseCode('co 1')).toEqual({ kind: 'committee', number: 1 })
    expect(parseCode('PF-2')).toEqual({ kind: 'portfolio', number: 2 })
    expect(parseCode('PI-2')).toEqual({ kind: 'increment', number: 2 })
    expect(parseCode('BC-9')).toEqual({ kind: 'purchase_order', number: 9 })
    expect(parseCode('B-9')).toEqual({ kind: 'benefit', number: 9 })
    expect(parseCode('DA-5')).toEqual({ kind: 'arbitration', number: 5 })
    for (const text of ['', 'P-', 'X-12', 'P-0', 'P-12a', 'Portail', '12']) expect(parseCode(text)).toBeNull()
  })
})
