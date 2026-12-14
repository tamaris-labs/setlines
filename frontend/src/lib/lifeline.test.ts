import { describe, expect, it } from 'vitest'

import { lifeline, type LifeEvent } from './lifeline'

const ev = (key: string, date: string, kind: LifeEvent['kind'] = 'milestone', label = key): LifeEvent => ({ key, kind, label, date, tone: 'ink' })

describe('frise de vie d’un projet', () => {
  const base = { start: '2026-07-01', end: '2026-12-28', today: '2026-11-15', progress: 74 }

  it('ne dit rien sans dates cohérentes', () => {
    expect(lifeline({ ...base, start: null, events: [] })).toBeNull()
    expect(lifeline({ ...base, end: '2026-06-01', events: [] })).toBeNull()
  })

  it('place le début à 0, la fin prévue à 1 et aujourd’hui entre les deux', () => {
    const l = lifeline({ ...base, events: [ev('Lancement', '2026-07-01'), ev('Mise en service', '2026-12-28')] })!
    expect(l.end).toBe(1)
    expect(l.marks.map((m) => m.at)).toEqual([0, 1])
    expect(l.today).toBeGreaterThan(0.7)
    expect(l.today).toBeLessThan(0.8)
    expect(l.done).toBeCloseTo(0.74)
    expect(l.forecast).toBeNull()
  })

  it('allonge l’échelle jusqu’à la fin projetée, et rapporte le fait à la durée prévue', () => {
    const l = lifeline({ ...base, forecastEnd: '2027-01-27', events: [] })!
    expect(l.scaleEnd).toBe('2027-01-27')
    expect(l.forecast).toBe(1)
    expect(l.end).toBeLessThan(1)
    expect(l.done).toBeCloseTo(0.74 * l.end)
  })

  it('ne montre pas de fin projetée qui tient la fin prévue', () => {
    expect(lifeline({ ...base, forecastEnd: '2026-12-20', events: [] })!.forecast).toBeNull()
  })

  it('ne place pas aujourd’hui hors de la frise', () => {
    expect(lifeline({ ...base, today: '2026-05-01', events: [] })!.today).toBeNull()
    expect(lifeline({ ...base, today: '2027-06-01', events: [] })!.today).toBeNull()
  })

  it('range les libellés voisins sur deux rangs, puis en infobulle', () => {
    const l = lifeline({
      ...base,
      width: 600,
      events: [ev('Recette fonctionnelle', '2026-11-20'), ev('Recette technique', '2026-11-22'), ev('Recette utilisateurs', '2026-11-24')],
    })!
    expect(l.marks.map((m) => m.row)).toEqual([0, 1, null])
  })

  it('range jalons et décisions dans deux voies indépendantes', () => {
    const l = lifeline({ ...base, width: 600, events: [ev('Recette', '2026-11-23'), ev('Arbitrage', '2026-11-20', 'decision')] })!
    expect(l.marks.map((m) => [m.kind, m.row])).toEqual([
      ['decision', 0],
      ['milestone', 0],
    ])
  })

  it('cale les libellés des extrémités sur les bords', () => {
    const l = lifeline({ ...base, events: [ev('Lancement du projet', '2026-07-01'), ev('Mise en service', '2026-12-28')] })!
    expect(l.marks.map((m) => m.align)).toEqual(['start', 'end'])
  })

  it('écarte un repère sans date lisible', () => {
    expect(lifeline({ ...base, events: [ev('Sans date', '')] })!.marks).toEqual([])
  })
})
