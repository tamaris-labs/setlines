import { describe, expect, it } from 'vitest'

import { daysLabel, halfLabel, kindToSend, stepDay, lastWorkdays, mondayOf, nextHalf, nextWorkday, toSend, visibleToManager, weekIsEmpty } from './timesheet'

describe('temps passés', () => {
  it('semaine sans tâche : pas de bloc, sauf en revenant d’une semaine passée', () => {
    expect(weekIsEmpty(0, '2026-11-02', '2026-11-04')).toBe(true)
    expect(weekIsEmpty(2, '2026-11-02', '2026-11-04')).toBe(false)
    expect(weekIsEmpty(0, '2026-10-26', '2026-11-04')).toBe(false)
  })

  it('jours ouvrés récents, sans week-end', () => {
    // Lundi 2 novembre 2026
    expect(lastWorkdays(3, new Date(2026, 10, 2))).toEqual(['2026-11-02', '2026-10-30', '2026-10-29'])
  })

  it('libellés à la demi-journée', () => {
    expect(halfLabel(1)).toBe('½ journée')
    expect(daysLabel(0.5)).toBe('½ j')
    expect(daysLabel(2.5)).toBe('2,5 j')
    expect([0, 1, 2].map((h) => nextHalf(h))).toEqual([1, 2, 0])
    // ½ ici, ½ ailleurs : le clic suivant efface au lieu d'être refusé
    expect(nextHalf(1, 1)).toBe(0)
    expect(nextHalf(0, 0)).toBe(0)
  })

  it('lundi de la semaine', () => {
    expect(mondayOf('2026-10-29')).toBe('2026-10-26')
    expect(mondayOf('2026-10-29', -1)).toBe('2026-10-19')
    expect(mondayOf('2026-11-01')).toBe('2026-10-26')
  })
})

describe('feuille de temps validée (0.4.3)', () => {
  it('liste les projets à envoyer : brouillon ou renvoyée', () => {
    expect(toSend([{ project: 'A', status: 'draft' }, { project: 'B', status: 'submitted' }, { project: 'C', status: 'returned' }, { project: 'D', status: 'approved' }])).toEqual(['A', 'C'])
    expect(toSend(undefined)).toEqual([])
  })
  it('passe au jour ouvré voisin, week-end sauté', () => {
    expect(nextWorkday('2026-11-27', 1)).toBe('2026-11-30')
    expect(nextWorkday('2026-11-30', -1)).toBe('2026-11-27')
    expect(nextWorkday('2026-11-25', 1)).toBe('2026-11-26')
  })
})

describe('semaine non envoyée, visible du responsable (0.6.1)', () => {
  it('seulement une semaine passée, à envoyer ou renvoyée', () => {
    expect(visibleToManager('draft', '2026-11-16', '2026-11-30')).toBe(true)
    expect(visibleToManager('returned', '2026-11-23', '2026-11-30')).toBe(true)
    expect(visibleToManager('submitted', '2026-11-16', '2026-11-30')).toBe(false)
    expect(visibleToManager('approved', '2026-11-16', '2026-11-30')).toBe(false)
    // La semaine en cours n'est pas encore en retard
    expect(visibleToManager('draft', '2026-11-30', '2026-12-02')).toBe(false)
  })
})

describe('jour voisin au téléphone (1.1.8)', () => {
  it('saute le week-end depuis la semaine, le parcourt depuis le samedi', () => {
    expect(stepDay('2027-01-08', 1)).toBe('2027-01-11') // vendredi → lundi
    expect(stepDay('2027-01-09', 1)).toBe('2027-01-10') // samedi → dimanche
    expect(stepDay('2027-01-10', 1)).toBe('2027-01-11') // dimanche → lundi
    expect(stepDay('2027-01-10', -1)).toBe('2027-01-09') // dimanche → samedi
    expect(stepDay('2027-01-09', -1)).toBe('2027-01-08') // samedi → vendredi
  })
})

describe('type d’un temps un jour non travaillé (1.1.8)', () => {
  const off = ['2027-01-09', '2027-01-10']
  it('rien un jour travaillé', () => {
    expect(kindToSend(off, '2027-01-08', undefined, false, 'on_call')).toBeUndefined()
  })
  it('le type choisi pour une case vide, celui du temps déjà saisi sinon', () => {
    expect(kindToSend(off, '2027-01-09', undefined, false, 'overtime')).toBe('overtime')
    expect(kindToSend(off, '2027-01-09', 'on_call', true, 'overtime')).toBe('on_call')
    // Temps d'avant la 1.1.8 : le serveur garde « normal »
    expect(kindToSend(off, '2027-01-09', undefined, true, 'overtime')).toBeUndefined()
    expect(kindToSend(off, '2027-01-09', 'normal', true, 'overtime')).toBeUndefined()
  })
})
