import { describe, expect, it } from 'vitest'

import { leadText, projectLead } from './projectLead'

const base = { weather: 'calm' as const, progress: 74, expected: 78, end: '2026-12-28', toHandle: 0, late: 0 }

describe('phrase d’état d’un projet', () => {
  it('dit la météo, l’avancement face au prévu et la fin', () => {
    expect(leadText(projectLead(base))).toBe('Calme. 74 % fait pour 78 % prévus, fin prévue le 28 déc. 2026.')
  })

  it('dit de combien la fin glisse, en ambre puis en rouge au-delà de deux semaines', () => {
    const parts = projectLead({ ...base, forecastEnd: '2027-01-01', slipDays: 4 })
    expect(leadText(parts)).toBe('Calme. 74 % fait pour 78 % prévus : la fin glisse de 4 jours, au 1er janv. 2027.')
    expect(parts.find((p) => p.text === '4 jours')?.tone).toBe('swell')
    expect(projectLead({ ...base, forecastEnd: '2027-02-01', slipDays: 35 }).find((p) => p.text === '35 jours')?.tone).toBe('rough')
  })

  it('compte ce qui attend une réponse, le retard d’abord', () => {
    expect(leadText(projectLead({ ...base, toHandle: 3, late: 2 }))).toContain('2 points en retard attendent une réponse.')
    expect(leadText(projectLead({ ...base, toHandle: 3, late: 1 }))).toContain('1 point en retard attend une réponse.')
    expect(leadText(projectLead({ ...base, toHandle: 2 }))).toContain('2 points à traiter.')
    expect(leadText(projectLead(base))).not.toContain('point')
  })

  it('se passe du prévu, de la fin et de la météo quand ils manquent', () => {
    expect(leadText(projectLead({ ...base, expected: null, end: null }))).toBe('Calme. 74 % fait.')
    expect(leadText(projectLead({ ...base, weather: null, expected: null }))).toBe('En préparation. 74 % fait, fin prévue le 28 déc. 2026.')
  })

  it('porte le pictogramme de la mer sur le mot de la météo', () => {
    expect(projectLead({ ...base, weather: 'rough' })[0]).toEqual({ text: 'Grosse mer.', tone: 'rough', weather: 'rough' })
  })
})
