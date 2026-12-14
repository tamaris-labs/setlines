import { describe, expect, it } from 'vitest'

import { byDay, dayOf, dayTitle, familyOf, filterEvents, icsUrl, mondayOf, range, rangeTitle, shift, type AgendaEvent } from './agenda'

const ev = (over: Partial<AgendaEvent>): AgendaEvent => ({
  uid: 'x',
  kind: 'milestone',
  title: 'X',
  start: '2026-11-04',
  end: null,
  all_day: true,
  project_id: null,
  project: null,
  location: null,
  link: null,
  protected: false,
  mine: false,
  done: false,
  ...over,
})

describe('période de l’agenda', () => {
  it('semaine du lundi au dimanche', () => {
    expect(mondayOf('2026-11-04')).toBe('2026-11-02')
    expect(mondayOf('2026-11-08')).toBe('2026-11-02')
    const w = range('week', '2026-11-04')
    expect(w).toMatchObject({ start: '2026-11-02', end: '2026-11-08' })
    expect(w.days).toHaveLength(7)
  })

  it('mois en semaines entières', () => {
    const m = range('month', '2026-11-15')
    expect(m.start).toBe('2026-10-26')
    expect(m.end).toBe('2026-12-06')
    expect(m.days.length % 7).toBe(0)
  })

  it('avance et recule', () => {
    expect(shift('week', '2026-11-04', 1)).toBe('2026-11-09')
    expect(shift('month', '2026-12-15', 1)).toBe('2027-01-01')
    expect(shift('month', '2026-01-31', -1)).toBe('2025-12-01')
  })

  it('titres lisibles', () => {
    expect(rangeTitle('month', '2026-11-15')).toBe('novembre 2026')
    expect(rangeTitle('week', '2026-11-04')).toBe('2 – 8 nov. 2026')
    expect(rangeTitle('week', '2026-10-29')).toBe('26 oct. – 1 nov. 2026')
    expect(dayTitle('2026-11-02')).toBe('lundi 2 novembre')
  })
})

describe('rangement des événements', () => {
  it('une journée entière garde sa date, une séance son jour local', () => {
    expect(dayOf(ev({}))).toBe('2026-11-04')
    const local = new Date(2026, 10, 5, 14, 0)
    expect(dayOf(ev({ all_day: false, start: local.toISOString() }))).toBe('2026-11-05')
  })

  it('par jour, journées entières d’abord', () => {
    const meeting = ev({ uid: 'm', kind: 'meeting', all_day: false, start: new Date(2026, 10, 4, 9, 0).toISOString() })
    const groups = byDay([meeting, ev({ uid: 'j' })])
    expect(groups.get('2026-11-04')?.map((e) => e.uid)).toEqual(['j', 'm'])
  })

  it('filtre par famille', () => {
    expect(familyOf('sprint_end')).toBe('sprint')
    expect(familyOf('action')).toBe('deadline')
    const all = [ev({ uid: 'a' }), ev({ uid: 'b', kind: 'task' })]
    expect(filterEvents(all, new Set(['deadline'])).map((e) => e.uid)).toEqual(['b'])
    expect(filterEvents(all, new Set())).toHaveLength(2)
  })

  it('Ajouter à mon agenda : séance et jalon seulement', () => {
    expect(icsUrl({ kind: 'meeting', item_id: 'abc' })).toBe('/api/meetings/abc/ics')
    expect(icsUrl({ kind: 'milestone', item_id: 'abc' })).toBe('/api/milestones/abc/ics')
    expect(icsUrl({ kind: 'task', item_id: 'abc' })).toBeNull()
  })
})
