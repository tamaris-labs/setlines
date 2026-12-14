import { describe, expect, it } from 'vitest'

import { dependencyCountsLabel, featureMeta, featureStateLabel, objectiveValue, objectiveValueLabel, predictabilityLabel, priorityLabel, riskCountsLabel, storiesLabel, teamsLabel } from './increment'

describe('contenu d’un incrément', () => {
  it('dit la prévisibilité, ou « non calculée »', () => {
    expect(predictabilityLabel(null)).toBe('non calculée')
    expect(predictabilityLabel(0.875)).toBe('88 %')
    expect(predictabilityLabel(1.375)).toBe('138 %')
  })
  it('écrit les valeurs prévue et obtenue', () => {
    expect(objectiveValue({ planned_value: 8, actual_value: null })).toBe('8 / —')
    expect(objectiveValue({ planned_value: 7, actual_value: 7 })).toBe('7 / 7')
    expect(objectiveValueLabel({ planned_value: 8, actual_value: null })).toBe('8 prévus, pas encore obtenu')
  })
  it('compte les stories et nomme les équipes', () => {
    expect(storiesLabel({ stories_done: 9, stories_total: 14 })).toBe('9 sur 14')
    expect(teamsLabel({ teams: [] })).toBe('—')
    expect(featureMeta({ teams: ['Démarches', 'Portail'], iteration: 3, enabler: false, reason: null })).toBe('Démarches, Portail · itération 3')
    expect(featureStateLabel('late')).toBe('En retard')
    expect(featureMeta({ teams: ['Portail'], iteration: 2, enabler: true, reason: 'sécurité' })).toBe('Catalyseur · sécurité · Portail')
  })
})

describe('pilotage du programme', () => {
  it('écrit la priorité à la française, ou un tiret sans note', () => {
    expect(priorityLabel(4.4)).toBe('4,4')
    expect(priorityLabel(2)).toBe('2,0')
    expect(priorityLabel(null)).toBe('—')
  })
  it('résume les risques à la clôture, sans les classes vides', () => {
    const risks = [
      { key: 'open' as const, label: 'À traiter', count: 1, occurred: 1 },
      { key: 'resolved' as const, label: 'Résolus', count: 2, occurred: 0 },
      { key: 'owned' as const, label: 'Pris en charge', count: 0, occurred: 0 },
      { key: 'accepted' as const, label: 'Acceptés', count: 1, occurred: 0 },
      { key: 'mitigated' as const, label: 'Atténués', count: 0, occurred: 0 },
    ]
    expect(riskCountsLabel(risks)).toBe('1 à traiter (1 survenu) · 2 résolus · 1 accepté')
    expect(riskCountsLabel(risks.map((r) => ({ ...r, count: 0, occurred: 0 })))).toBe('aucun risque ouvert')
  })
  it('résume les dépendances à la clôture, par état', () => {
    const dep = (state: 'delivered' | 'conflict', state_label: string) => ({ waiting: 'A', provider: 'B', needed_iteration: 2, planned_iteration: 2, state, state_label })
    expect(dependencyCountsLabel([dep('delivered', 'Livrée'), dep('delivered', 'Livrée'), dep('conflict', 'En conflit')])).toBe('2 livrées à l’heure, 1 en conflit')
    expect(dependencyCountsLabel([])).toBe('aucune dépendance déclarée')
  })
})
