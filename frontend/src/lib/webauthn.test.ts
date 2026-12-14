import { describe, expect, it } from 'vitest'

import { cancelled, fromB64url, reason, requestOptions, supported, toB64url } from './webauthn'

describe('passkeys : conversions partagées', () => {
  it('garde les passkeys nommées par le serveur après un lien, et rien sans identifiant', () => {
    const named = requestOptions({ challenge: 'AAEC', rpId: 'localhost', allowCredentials: [{ type: 'public-key', id: 'BAU' }] })
    expect(named.allowCredentials?.map((c) => new Uint8Array(c.id as ArrayBuffer))).toEqual([new Uint8Array([4, 5])])
    expect(requestOptions({ challenge: 'AAEC', rpId: 'localhost' }).allowCredentials).toEqual([])
  })
  it('convertit dans les deux sens', () => {
    const bytes = new Uint8Array([250, 251, 252])
    expect(new Uint8Array(fromB64url(toB64url(bytes.buffer)))).toEqual(bytes)
    expect(toB64url(null)).toBe('')
  })
  it('distingue l’annulation d’un refus, avec un message pour chaque cas', () => {
    const closed = new DOMException('closed', 'NotAllowedError')
    expect(cancelled(closed)).toBe(true)
    expect(cancelled(new DOMException('x', 'InvalidStateError'))).toBe(false)
    expect(reason(new DOMException('x', 'InvalidStateError'))).toMatch(/déjà enregistrée/)
    expect(reason(new DOMException('x', 'NotSupportedError'))).toMatch(/ne sait pas/)
    expect(reason(new DOMException('x', 'UnknownError'))).toBe('Passkey refusée')
    expect(reason(new Error(''))).toBe('Passkey refusée')
  })
  it('dit si le navigateur sait faire', () => {
    expect(typeof supported()).toBe('boolean')
  })
})
