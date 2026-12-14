import { describe, expect, it } from 'vitest'

import type { PlatformOperations } from '../api'
import { aligned, busy, lineTone, progress } from './operations'

const base: PlatformOperations = {
  managed: true,
  pending: null,
  running: null,
  stuck: false,
  results: {},
  history: [],
  control: { date: null, instances: [], antivirus_wanted: null, antivirus_state: null, machine_date: null, verification_date: null, verification: [], problems: [] },
}

describe('exploitation depuis la console (rc.21.1)', () => {
  it('une demande à la fois, et dit où elle en est', () => {
    expect(busy(base)).toBeNull()
    expect(progress(base)).toBeNull()
    expect(busy({ ...base, pending: 'sauvegarde' })).toBe('sauvegarde')
    expect(progress({ ...base, pending: 'sauvegarde' })).toContain('quelques secondes')
    expect(progress({ ...base, pending: 'controle', stuck: true })).toContain('setline-exploitation')
    expect(progress({ ...base, running: 'remise-demo' })).toContain('en cours')
  })

  it('repère deux instances qui ne servent pas la même version', () => {
    const i = { name: 'demo', version: '0.1.0-rc.21', build: 'abc', schema: '42', database: 'ok' }
    expect(aligned([i, { ...i, name: 'essai' }])).toBe(true)
    expect(aligned([i, { ...i, name: 'essai', schema: '41' }])).toBe(false)
    expect(aligned([i])).toBe(true)
  })

  it('colore les lignes de la vérification', () => {
    expect(lineTone('ok   disque : 40 %')).toBe('calm')
    expect(lineTone('KO   essai : aucune sauvegarde')).toBe('rough')
    expect(lineTone('--   essai : antivirus arrêté')).toBe('neutral')
  })
})
