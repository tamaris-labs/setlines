import { describe, expect, it } from 'vitest'

import type { PriorityItem } from '../api'
import { effortCut, itemFacts, itemHref, itemRef, matrix, median, quadrantOf, RISK_CUT } from './priorities'

const item = (name: string, value: number | null, effort: number | null, risk: number | null, kind: PriorityItem['kind'] = 'project'): PriorityItem => ({
  kind,
  id: name,
  name,
  number: kind === 'request' ? 12 : null,
  value,
  effort,
  risk,
  budget: null,
  weather: null,
  status: 'active',
})

describe('matrice de priorisation', () => {
  it('médiane', () => {
    expect(median([])).toBeNull()
    expect(median([3, 1, 2])).toBe(2)
    expect(median([4, 1, 2, 3])).toBe(2.5)
  })

  it('seuil d’effort : médiane des éléments notés seulement', () => {
    expect(effortCut([item('a', 80, 10, 0), item('b', 20, 30, 0), item('c', null, 1000, 0), item('d', 60, null, 0)])).toBe(20)
    expect(effortCut([item('c', null, 1000, 0)])).toBeNull()
  })

  it('quadrants', () => {
    expect(quadrantOf(80, 10, 20, 'effort')).toBe('quick')
    expect(quadrantOf(80, 30, 20, 'effort')).toBe('major')
    expect(quadrantOf(20, 10, 20, 'effort')).toBe('question')
    expect(quadrantOf(20, 30, 20, 'effort')).toBe('avoid')
    // À la médiane : effort contenu ; à la criticité 9 : risque fort
    expect(quadrantOf(50, 20, 20, 'effort')).toBe('quick')
    expect(quadrantOf(50, RISK_CUT, RISK_CUT, 'risk')).toBe('major')
    expect(quadrantOf(49, 8, RISK_CUT, 'risk')).toBe('question')
  })

  it('rien n’est placé au hasard : valeur non notée et second axe manquant à part', () => {
    const items = [item('Fort', 90, 10, 12), item('Lourd', 70, 60, 0), item('Petit', 30, 5, 0), item('Sans note', null, 10, 3), item('Demande', 75, null, null, 'request')]
    const byEffort = matrix(items, 'effort')
    expect(byEffort.cut).toBe(10)
    expect(byEffort.quadrants.quick.map((i) => i.name)).toEqual(['Fort'])
    expect(byEffort.quadrants.major.map((i) => i.name)).toEqual(['Lourd'])
    expect(byEffort.quadrants.question.map((i) => i.name)).toEqual(['Petit'])
    expect(byEffort.unrated.map((i) => i.name)).toEqual(['Sans note'])
    expect(byEffort.missing.map((i) => i.name)).toEqual(['Demande'])

    const byRisk = matrix(items, 'risk')
    expect(byRisk.quadrants.major.map((i) => i.name)).toEqual(['Fort'])
    expect(byRisk.quadrants.quick.map((i) => i.name)).toEqual(['Lourd'])
    expect(byRisk.missing.map((i) => i.name)).toEqual(['Demande'])
  })

  it('tri par valeur décroissante dans un quadrant', () => {
    const m = matrix([item('B', 60, 1, 0), item('A', 90, 1, 0), item('C', 60, 1, 0)], 'effort')
    expect(m.quadrants.quick.map((i) => i.name)).toEqual(['A', 'B', 'C'])
  })

  it('repère, faits et lien', () => {
    const d = item('Demande', 75, 30, null, 'request')
    expect(itemRef(d)).toBe('D-12')
    expect(itemRef(item('P', 1, 1, 1))).toBeNull()
    expect(itemFacts(item('P', 82, 25.5, 6))).toBe('Valeur 82 · 25,5 jours · criticité 6')
    expect(itemFacts(item('P', 82, null, 0))).toBe('Valeur 82 · aucun risque ouvert')
    expect(itemHref(d)).toBe('#/demandes/Demande')
    expect(itemHref(item('P', 1, 1, 1))).toBe('#/projets/P')
  })
})
