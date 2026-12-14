import { describe, expect, it } from 'vitest'
import { propagate, type Task } from './schedule'
import { buildCalendar, lastDay, nextWorking, workingLength } from './workCalendar'

// Jour 0 : lundi 26 avril 2027. Le 6 mai (Ascension, jour 10) est férié.
const ORIGIN = Date.UTC(2027, 3, 26)
const cal = buildCalendar(ORIGIN, ['2027-05-06'])

const task = (id: string, start: number, duration: number, deps: string[] = []): Task => ({ id, name: id, start, duration, deps })

describe('calendrier ouvré du Gantt', () => {
  it('saute les week-ends et les fériés', () => {
    expect(cal.isWorking(0)).toBe(true) // lundi
    expect(cal.isWorking(5)).toBe(false) // samedi
    expect(cal.isWorking(10)).toBe(false) // jeudi 6 mai, férié
    expect(nextWorking(cal, 5)).toBe(7) // le samedi devient le lundi
    expect(nextWorking(cal, 10)).toBe(11)
  })

  it('compte les durées en jours ouvrés', () => {
    expect(lastDay(cal, 0, 5)).toBe(4) // lundi à vendredi
    expect(lastDay(cal, 7, 5)).toBe(14) // 3 mai, la semaine de l'Ascension : jusqu'au lundi 10 mai
    expect(lastDay(cal, 5, 1)).toBe(7) // départ un samedi : le lundi
    expect(workingLength(cal, 7, 14)).toBe(5)
    expect(workingLength(cal, 5, 6)).toBe(1) // un jour au moins
  })

  it('pousse un successeur sur un jour ouvré en gardant sa durée ouvrée', () => {
    // A : lundi à mercredi (jours 0 à 2) ; B : deux jours posés trop tôt (jours 1 et 2)
    const a = task('a', 0, 3)
    const b = task('b', 1, 2, ['a'])
    const out = propagate([a, b], cal)
    const moved = out.find((t) => t.id === 'b')!
    expect(moved.start).toBe(3) // jeudi
    expect(moved.duration).toBe(2) // jeudi et vendredi
  })

  it('un successeur qui suit un vendredi démarre le lundi', () => {
    const a = task('a', 0, 5)
    const b = task('b', 0, 2, ['a'])
    const moved = propagate([a, b], cal).find((t) => t.id === 'b')!
    expect(moved.start).toBe(7)
    expect(moved.duration).toBe(2)
  })

  it('sans calendrier, les durées restent en jours calendaires', () => {
    const a = task('a', 0, 5)
    const b = task('b', 0, 2, ['a'])
    const moved = propagate([a, b], null).find((t) => t.id === 'b')!
    expect(moved.start).toBe(5)
    expect(moved.duration).toBe(2)
  })
})
