/** Fiche du projet (P4, 0.6.5) : plan, rang, sites et temps selon leur module, ou une valeur saisie. */
import { describe, expect, it } from 'vitest'

import { sheetFields } from './ProjectSheet'

const bare = { plan_tier: null, rank: 3, time_required: false, time_validation: false }

describe('fiche du projet : réglages selon les modules (P4)', () => {
  it('tous les modules actifs : tout paraît', () => {
    expect(sheetFields(bare, new Set(), false)).toEqual({ plan: true, rank: true, sites: true, time: true })
  })

  it('modules coupés et aucune valeur : rien de ces réglages', () => {
    expect(sheetFields(bare, new Set(['plan', 'map', 'time']), false)).toEqual({ plan: false, rank: false, sites: false, time: false })
  })

  it('une valeur déjà saisie reste visible, module coupé ou non', () => {
    const set = { ...bare, plan_tier: 'flagship' as const, time_required: true }
    const shown = sheetFields(set, new Set(['plan', 'time']), false)
    expect(shown.plan).toBe(true)
    expect(shown.time).toBe(true)
  })

  it('un programme ne règle pas la saisie des temps', () => {
    expect(sheetFields(bare, new Set(), true).time).toBe(false)
  })
})
