import { describe, expect, it } from 'vitest'

import type { WeekOut, WeekProject } from '../api'
import { leadText } from './projectLead'
import { changeText, perimeterLink, perimeterSubtitle, perimeterTitle, roughAge, roughest, seeWhole, sinceLastWeek, weekLead, whyThese } from './week'

const project = (over: Partial<WeekProject>): WeekProject => ({ id: over.name ?? 'p', name: 'p', weather: 'calm', before: null, change: 'same', ...over })

const week = (over: Partial<WeekOut> = {}): WeekOut => ({
  scope: 'mine',
  kind: 'delegation',
  names: ['Éducation, jeunesse, restauration'],
  organisation: 'Commune',
  since: '2026-11-23',
  projects: [
    project({ name: 'Écoles', weather: 'rough', before: 'calm', change: 'worse', rough_since: '2026-11-24' }),
    project({ name: 'Cuisine', weather: 'swell' }),
    project({ name: 'Cantine', weather: 'calm', before: 'swell', change: 'better' }),
    project({ name: 'Plan mercredi' }),
  ],
  weather: { calm: 2, swell: 1, rough: 1 },
  worse: 1,
  better: 1,
  reasons: [{ label: 'Direction « Éducation, jeunesse, restauration »', count: 3 }, { label: 'Commanditaire du projet', count: 1 }],
  preparing: 1,
  closed: 0,
  masked: 0,
  hidden: 0,
  perimeter: 4,
  organisation_total: 11,
  decisions: [],
  decisions_pending: 2,
  decisions_late: 0,
  decisions_taken: 2,
  ...over,
})

describe('vue du périmètre d’un décideur (A1)', () => {
  it('nomme la délégation d’un élu, le périmètre d’un dirigeant', () => {
    expect(perimeterTitle(week())).toBe('Délégation Éducation, jeunesse, restauration')
    expect(perimeterSubtitle(week())).toBeNull()
    expect(perimeterLink(week())).toBe('Voir ma délégation')
    const bu = week({ kind: 'perimeter', names: ['Énergie et procédés'] })
    expect(perimeterTitle(bu)).toBe('Mon périmètre')
    expect(perimeterSubtitle(bu)).toBe('Énergie et procédés')
    expect(perimeterLink(bu)).toBe('Voir mon périmètre')
    expect(seeWhole('public')).toBe('Voir toute la collectivité')
    expect(seeWhole('private')).toBe('Voir toute l’organisation')
  })

  it('dit l’état sur le bon dénominateur, puis les décisions', () => {
    expect(leadText(weekLead(week(), 'public'))).toBe('1 en grosse mer et 1 en houle sur les 4 de votre délégation ; 2 décisions attendent.')
    expect(leadText(weekLead(week({ decisions_pending: 3, decisions_late: 1 }), 'public'))).toBe(
      '1 en grosse mer et 1 en houle sur les 4 de votre délégation ; 3 décisions attendent, dont 1 en retard.',
    )
    // Jamais « 3 décisions attendent, dont 3 en retard » (démo locale du 24/11)
    expect(leadText(weekLead(week({ decisions_pending: 3, decisions_late: 3 }), 'public'))).toMatch(/3 décisions attendent, toutes en retard\.$/)
    expect(leadText(weekLead(week({ decisions_pending: 1, decisions_late: 1 }), 'public'))).toMatch(/1 décision attend, en retard\.$/)
    const calm = week({ projects: [project({ name: 'Seul' })], weather: { calm: 1, swell: 0, rough: 0 }, decisions_pending: 0 })
    // Jamais « sur les 1 » (passe de design, § 3.3)
    expect(leadText(weekLead(calm, 'public'))).toBe('Tout est calme sur le seul projet de votre délégation.')
    expect(leadText(weekLead(week({ kind: 'organisation', decisions_pending: 0 }), 'private'))).toBe('1 en grosse mer et 1 en houle sur les 4 de l’organisation.')
    expect(leadText(weekLead(week({ projects: [] }), 'public'))).toBe('Aucun projet en cours dans votre délégation.')
  })

  it('dit ce qui a changé depuis la semaine dernière', () => {
    expect(sinceLastWeek(week())).toBe('Depuis la semaine dernière : 1 passé en grosse mer, 1 revenu au calme, 2 décisions prises.')
    expect(sinceLastWeek(week({ projects: [project({})], decisions_taken: 0 }))).toBe('Depuis la semaine dernière : rien n’a changé.')
    expect(changeText({ change: 'worse', before: 'calm' })).toBe('Était calme')
    expect(changeText({ change: 'better', before: 'rough' })).toBe('Était en grosse mer')
    expect(changeText({ change: 'same', before: null })).toBe('Inchangé')
  })

  it('explique le dénominateur et ce qui n’est pas compté', () => {
    const why = whyThese(week(), 'public')
    expect(why.title).toBe('Pourquoi ces 4 ?')
    expect(why.lines[0]).toBe('Direction « Éducation, jeunesse, restauration » : 3')
    expect(why.lines.at(-1)).toBe('Non comptés : 1 en préparation.')
    const all = whyThese(week({ kind: 'organisation', reasons: [], preparing: 0, masked: 2, hidden: 1 }), 'public')
    expect(all.lines).toEqual(['Les projets en cours que vous lisez dans la collectivité.', 'Non comptés : 2 confidentiels, 1 que vous ne lisez pas.'])
  })
})

describe('premier écran de la direction générale (B2)', () => {
  it('donne l’ancienneté de la grosse mer', () => {
    expect(roughAge('2026-11-24', '2026-11-24')).toBe('depuis aujourd’hui')
    expect(roughAge('2026-11-23', '2026-11-24')).toBe('depuis 1 jour')
    expect(roughAge('2026-11-03', '2026-11-24')).toBe('depuis 3 semaines')
    expect(roughAge('2026-06-01', '2026-11-24')).toBe('depuis le 1er juin 2026')
    expect(roughAge(null, '2026-11-24')).toBeNull()
  })

  it('range la grosse mer la plus ancienne d’abord', () => {
    const w = week({
      projects: [
        project({ name: 'B', weather: 'rough', rough_since: '2026-11-20' }),
        project({ name: 'A', weather: 'rough', rough_since: '2026-10-01' }),
        project({ name: 'C', weather: 'rough' }),
        project({ name: 'D', weather: 'swell' }),
      ],
    })
    expect(roughest(w).map((p) => p.name)).toEqual(['A', 'B', 'C'])
  })
})
