import { describe, expect, it } from 'vitest'

import { averagePct, overloadLead, weekPct, weekTone, workDaysLabel } from './weekLoad'

const person = (over: number) => ({ user_id: `u${over}`, name: 'X', work_pct: 100, weeks: [], peak_pct: 120, over_weeks: over })

describe('charge par personne (0.4.2)', () => {
  it('ton d’une semaine face au seuil de l’organisation', () => {
    expect(weekPct({ load: 6, capacity: 5 })).toBe(120)
    expect(weekTone({ load: 6, capacity: 5 }, 100)).toBe('rough')
    expect(weekTone({ load: 6, capacity: 5 }, 150)).toBe('calm')
    expect(weekTone({ load: 4.5, capacity: 5 }, 100)).toBe('swell')
    expect(weekTone({ load: 0, capacity: 5 }, 100)).toBe('empty')
    // Chargée une semaine d’absence : signalée
    expect(weekTone({ load: 2, capacity: 0 }, 100)).toBe('rough')
  })

  it('moyenne sur l’horizon', () => {
    expect(averagePct([{ load: 4, capacity: 5 }, { load: 6, capacity: 5 }])).toBe(100)
    expect(averagePct([{ load: 0, capacity: 0 }])).toBeNull()
  })

  it('phrase d’alerte', () => {
    expect(overloadLead([person(0)], 100, 12).tone).toBeUndefined()
    expect(overloadLead([person(2), person(1)], 100, 12)).toEqual({ text: '2 personnes au-delà de 100 % sur les 12 prochaines semaines.', tone: 'rough' })
    expect(overloadLead([person(3)], 110, 4).text).toBe('Une personne au-delà de 110 % sur les 4 prochaines semaines.')
    // La personne ne voit qu'elle-même : la phrase parle d'elle (vérification 0.4.2, N°5)
    expect(overloadLead([person(0)], 100, 12, true)).toEqual({ text: 'Votre charge reste sous 100 % de votre capacité sur les 12 prochaines semaines.' })
    expect(overloadLead([person(2)], 100, 12, true).text).toBe('Votre charge dépasse 100 % de votre capacité 2 semaines sur les 12 prochaines.')
  })

  it('jours travaillés lisibles', () => {
    expect(workDaysLabel(null)).toBe('lundi à vendredi')
    expect(workDaysLabel('1234')).toBe('lun. à jeu.')
    expect(workDaysLabel('135')).toBe('lun., mer., ven.')
  })
})
