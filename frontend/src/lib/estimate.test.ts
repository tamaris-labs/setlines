import { describe, expect, it } from 'vitest'
import { draftOf, kiloEuros, patchOf, validate, type EstimateValues } from './estimate'

const saved: EstimateValues = {
  estimate_budget: 12_500,
  estimate_team_id: 'team-1',
  estimate_days_per_month: 2.5,
  estimate_months: 2,
}

describe('éditeur d’estimation (audit rc.17, U03 et U04)', () => {
  it('garde la précision du budget dans le champ', () => {
    expect(kiloEuros(12_500)).toBe('12,5')
    expect(kiloEuros(12_345)).toBe('12,345')
    expect(kiloEuros(13_000)).toBe('13')
    expect(kiloEuros(null)).toBe('')
    expect(draftOf(saved)).toEqual({ budget: '12,5', team: 'team-1', days: '2,5', months: '2' })
  })

  it('refuse une saisie invalide au lieu de l’effacer', () => {
    for (const bad of ['abc', '2..5', '--2', '1,2,3', 'Infinity', 'NaN']) {
      const d = { ...draftOf(saved), days: bad }
      expect(validate(d).days).toBeTruthy()
      expect(patchOf(saved, d)).toBeNull()
    }
  })

  it('applique les bornes du serveur', () => {
    expect(validate({ ...draftOf(saved), budget: '-1' }).budget).toBeTruthy()
    expect(validate({ ...draftOf(saved), days: '0' }).days).toBeTruthy()
    expect(validate({ ...draftOf(saved), months: '2,5' }).months).toBeTruthy()
    expect(validate({ ...draftOf(saved), months: '37' }).months).toBeTruthy()
    expect(validate({ ...draftOf(saved), budget: '0' })).toEqual({})
  })

  it('n’envoie que les champs modifiés', () => {
    expect(patchOf(saved, { ...draftOf(saved), days: '3' })).toEqual({ estimate_days_per_month: 3 })
    // Charge seule modifiée : le budget n’est pas réécrit à 13 000 €
    expect(patchOf(saved, { ...draftOf(saved), months: '3' })).toEqual({ estimate_months: 3 })
  })

  it('accepte le point et la virgule, et un champ vidé exprès', () => {
    expect(patchOf(saved, { ...draftOf(saved), budget: '12.5' })).toBeNull()
    expect(patchOf(saved, { ...draftOf(saved), budget: '1 250' })).toEqual({ estimate_budget: 1_250_000 })
    expect(patchOf(saved, { ...draftOf(saved), days: '' })).toEqual({ estimate_days_per_month: null })
  })

  it('aller-retour : 12,5 k€ → 12 500 € → 12,5', () => {
    const empty: EstimateValues = { estimate_budget: null, estimate_team_id: null, estimate_days_per_month: null, estimate_months: null }
    const patch = patchOf(empty, { budget: '12,5', team: '', days: '', months: '' })
    expect(patch).toEqual({ estimate_budget: 12_500 })
    expect(kiloEuros(patch!.estimate_budget!)).toBe('12,5')
  })
})
