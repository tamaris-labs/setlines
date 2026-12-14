// @vitest-environment jsdom
import { beforeEach, describe, expect, it } from 'vitest'

import type { ModuleSuggestion } from '../api'
import { defaultPreset } from './modules'
import { dismissSuggestion, dismissedSuggestions, nextSuggestion, suggestionText } from './suggestions'

const map: ModuleSuggestion = { module: 'map', because: 'projects', count: 3, threshold: 2 }
const scoring: ModuleSuggestion = { module: 'scoring', because: 'requests', count: 6, threshold: 5 }

describe('fonctions proposées', () => {
  beforeEach(() => localStorage.clear())

  it('propose la première fonction non refusée, une seule à la fois', () => {
    expect(nextSuggestion([map, scoring], new Set())?.module).toBe('map')
    expect(nextSuggestion([map, scoring], new Set(['map']))?.module).toBe('scoring')
    expect(nextSuggestion([map], new Set(['map']))).toBeNull()
    expect(nextSuggestion([], new Set())).toBeNull()
  })

  it('garde le refus par personne, dans le navigateur', () => {
    dismissSuggestion('ana', 'map')
    expect(dismissedSuggestions('ana').has('map')).toBe(true)
    expect(dismissedSuggestions('bob').has('map')).toBe(false)
  })

  it('dit ce qui a été remarqué', () => {
    expect(suggestionText(map).text).toContain('3 projets')
    expect(suggestionText(scoring).name).toBe('Notation des demandes')
  })

  it('présélectionne Portefeuille pour une collectivité, Équipe pour une entreprise', () => {
    expect(defaultPreset('public')).toBe('portefeuille')
    expect(defaultPreset('private')).toBe('equipe')
  })
})
