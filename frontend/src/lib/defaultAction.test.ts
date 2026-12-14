import { describe, expect, it } from 'vitest'

import { decideLabels, defaultAction, otherWaiting } from './defaultAction'

describe('règle des actions par défaut (0.8.3)', () => {
  it('rien n’attend la personne : pas d’action pleine, la création de l’écran en tient lieu', () => {
    expect(defaultAction({})).toBeNull()
    expect(defaultAction({ decide: 0, sendWeek: false, weather: false, myTasks: false })).toBeNull()
  })

  it('un compte inconnu ou nul ne donne jamais « Décider »', () => {
    expect(defaultAction({ decide: null })).toBeNull()
    expect(defaultAction({ decide: undefined, sendWeek: true })).toBe('sendWeek')
    expect(defaultAction({ decide: 0, weather: true })).toBe('weather')
  })

  it('décider passe avant la semaine, la semaine avant la météo, la météo avant les tâches', () => {
    expect(defaultAction({ decide: 2, sendWeek: true, weather: true, myTasks: true })).toBe('decide')
    expect(defaultAction({ sendWeek: true, weather: true, myTasks: true })).toBe('sendWeek')
    expect(defaultAction({ weather: true, myTasks: true })).toBe('weather')
    expect(defaultAction({ myTasks: true })).toBe('myTasks')
  })

  it('ce qui attend aussi ne disparaît pas : « Envoyer ma semaine » reste derrière « Décider »', () => {
    expect(otherWaiting({ decide: 1, sendWeek: true })).toEqual(['sendWeek'])
    expect(otherWaiting({ decide: 1 })).toEqual([])
    expect(otherWaiting({ decide: null, sendWeek: true, weather: true })).toEqual(['weather'])
  })

  it('« Décider · n » : le nom accessible commence par le texte visible et dit le compte', () => {
    expect(decideLabels(3)).toEqual({ label: 'Décider · 3', ariaLabel: 'Décider, 3 arbitrages vous attendent' })
    expect(decideLabels(1)).toEqual({ label: 'Décider · 1', ariaLabel: 'Décider, 1 arbitrage vous attend' })
  })
})
