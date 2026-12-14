import { describe, expect, it } from 'vitest'

import type { AntivirusServer } from '../api'
import { confirmation, nextAction } from './antivirus'

const base: AntivirusServer = {
  managed: true,
  state: 'arret',
  pending: null,
  date: null,
  message: null,
  signatures_loaded: null,
  signatures_volume: null,
  up_to_date: null,
  mem_bytes: null,
  mem_needed: 1300 * 1024 * 1024,
  mem_available: 2400 * 1024 * 1024,
  low_memory: false,
  organisations_enabled: 0,
  history: [],
}

describe('antivirus du serveur (rc.20)', () => {
  it('propose de démarrer quand il est arrêté ou en erreur, d’arrêter sinon', () => {
    expect(nextAction(base)).toBe('marche')
    expect(nextAction({ ...base, state: 'erreur' })).toBe('marche')
    expect(nextAction({ ...base, state: 'marche' })).toBe('arret')
    expect(nextAction({ ...base, state: 'demarrage' })).toBe('arret')
  })
  it('demande une confirmation pour arrêter un service utilisé, ou démarrer sans mémoire', () => {
    expect(confirmation(base, 'marche')).toBeNull()
    expect(confirmation({ ...base, state: 'marche' }, 'arret')).toBeNull()
    expect(confirmation({ ...base, organisations_enabled: 2 }, 'arret')?.text).toMatch(/2 organisations l’utilisent/)
    expect(confirmation({ ...base, low_memory: true, mem_available: 900 * 1024 * 1024 }, 'marche')?.title).toBe('Mémoire trop basse')
  })
})
