import { describe, expect, it } from 'vitest'

import type { ArbitrationItem, MeetingRow, WorkItem } from '../api'
import { dayFeed, feedCounts, sixWeeks, watchReason } from './dayFeed'
import { loadLang, setDictForTests, setLangForTests } from './i18n'

const today = '2026-11-15'
const links = { projectHref: (id: string) => `#/projets/${id}`, meetingHref: (id: string) => `#/seances/${id}` }
const arb = (id: string, due_date: string, late = false) => ({ id, project_id: 'p1', project: 'Migration', requester: 'Julie', recipient: 'Sophie', question: `<p>Question ${id} ?</p>`, due_date, late }) as unknown as ArbitrationItem
const task = (id: string, due: string | null, extra: Partial<WorkItem> = {}) =>
  ({ kind: 'task', id, title: `Tâche ${id}`, project_id: 'p1', project: 'Portail', due, start: null, progress: 0, status: null, late: false, via: 'vous', can_update: true, link: `#/t/${id}`, ...extra }) as WorkItem
const meeting = (id: string, scheduled_at: string) => ({ id, project_id: 'p1', project: 'Migration', kind: 'coproj', kind_label: 'Coproj', title: 'Coproj · Migration', scheduled_at, status: 'planned', decisions: 0, actions: 0 }) as MeetingRow

describe('raisons de « À surveiller »', () => {
  it('se disent dans la langue de la personne (texte du serveur en français)', async () => {
    setLangForTests('en')
    await loadLang()
    try {
      expect(watchReason('grosse mer')).toBe('rough sea')
      expect(watchReason('date protégée menacée')).toBe('protected date threatened')
      expect(watchReason('fin reculée de 3 sem. depuis le lancement')).toBe('end pushed back 3 wk since launch')
      expect(watchReason('pas de mise à jour depuis 30 jours')).toBe('no update for 30 days')
      const feed = dayFeed({ today, ...links, watch: [{ id: 'r', name: 'Office suite', weather: 'rough', reasons: ['grosse mer', 'date protégée menacée'] }] })
      expect(feed[0].sub).toBe('rough sea · protected date threatened')
    } finally {
      setLangForTests('fr')
      setDictForTests({})
    }
    expect(watchReason('grosse mer')).toBe('grosse mer')
    expect(watchReason('texte inconnu')).toBe('texte inconnu')
  })
})

describe('file du jour', () => {
  it('met le retard en tête, puis les alertes, puis les échéances par date', () => {
    const feed = dayFeed({
      today,
      ...links,
      arbitrations: [arb('a', '2026-11-20'), arb('b', '2026-11-12', true)],
      watch: [
        { id: 'r', name: 'Renouvellement des postes', weather: 'rough', reasons: ['grosse mer'] },
        { id: 'c', name: 'Cuisine centrale', weather: 'swell', reasons: ['houle'] },
      ],
      work: [task('1', '2026-11-22'), task('2', '2026-11-10', { late: true })],
      meetings: [meeting('m', '2026-11-20T10:00:00')],
      deadlines: [{ date: '2026-11-23', kind: 'milestone', name: 'Recette', project_id: 'p1', project: 'Migration', protected: false }],
    })
    expect(feed.map((f) => f.key)).toEqual(['ttask2', 'qb', 'wr', 'qa', 'sm', 'ttask1', 'ep10'])
    expect(feed[1]).toMatchObject({ kind: 'arbitration', title: 'Question b ?', late: true, action: 'decide' })
    expect(feed[4]).toMatchObject({ kind: 'meeting', time: '10:00', action: 'prepare', href: '#/seances/m' })
  })

  it('garde le code de chaque objet cité (règle des codes courts, 1.2.1)', () => {
    const feed = dayFeed({
      today,
      ...links,
      arbitrations: [{ ...arb('a', '2026-11-20'), code: 'AR-1' }],
      watch: [{ id: 'r', code: 'P-2', name: 'Renouvellement', weather: 'rough', reasons: [] }],
      work: [task('1', '2026-11-22', { code: 'T-3' })],
      deadlines: [{ date: '2026-11-23', kind: 'milestone', code: 'T-4', name: 'Recette', project_id: 'p1', project: 'Migration', protected: false }],
    })
    expect(feed.map((f) => f.code)).toEqual(['P-2', 'AR-1', 'T-3', 'T-4'])
  })

  it('ne garde que les alertes de grosse mer : le reste se lit dans le portefeuille', () => {
    const feed = dayFeed({ today, ...links, watch: [{ id: 'c', name: 'Cuisine centrale', weather: 'swell', reasons: ['houle'] }] })
    expect(feed).toEqual([])
  })

  it('laisse hors de la file ce qui est au-delà de quinze jours, ou qu’on ne peut pas faire avancer', () => {
    const feed = dayFeed({
      today,
      ...links,
      work: [task('loin', '2026-12-20'), task('lecture', '2026-11-18', { can_update: false, via: 'équipe Applications' }), task('sans date', null)],
      meetings: [meeting('passée', '2026-11-10T09:00:00'), meeting('loin', '2026-12-30T09:00:00')],
      deadlines: [{ date: '2027-02-01', kind: 'milestone', name: 'Fin', project_id: 'p1', project: 'Migration', protected: false }],
    })
    expect(feed).toEqual([])
  })

  it('propose de relancer la tâche en retard d’un projet que l’on dirige', () => {
    const feed = dayFeed({ today, ...links, work: [task('x', '2026-11-10', { late: true, via: 'votre projet', can_update: false, owner: 'Léa Fabre' })] })
    expect(feed[0]).toMatchObject({ action: 'chase', sub: 'Portail · confiée à Léa Fabre' })
  })

  it('ne répète pas une tâche déjà dans la file', () => {
    const feed = dayFeed({
      today,
      ...links,
      work: [task('1', '2026-11-22')],
      deadlines: [{ date: '2026-11-22', kind: 'task', name: 'Tâche 1', project_id: 'p1', project: 'Portail', protected: false, link: '#/t/1' }],
    })
    expect(feed).toHaveLength(1)
  })

  it('compte par type, dans l’ordre des filtres', () => {
    const feed = dayFeed({ today, ...links, arbitrations: [arb('a', '2026-11-20')], work: [task('1', '2026-11-22'), task('2', '2026-11-23')] })
    expect(feedCounts(feed)).toEqual([
      { kind: 'arbitration', count: 1 },
      { kind: 'task', count: 2 },
    ])
  })
})

describe('six prochaines semaines', () => {
  it('donne six semaines glissantes à partir d’aujourd’hui', () => {
    expect(sixWeeks(today, []).weeks).toEqual(['2026-11-15', '2026-11-22', '2026-11-29', '2026-12-06', '2026-12-13', '2026-12-20'])
  })

  it('place ce qui tombe dans la période, et garde à gauche un arbitrage en retard', () => {
    const w = sixWeeks(today, [
      { key: 'retard', kind: 'arbitration', date: '2026-11-12', title: 'En retard', late: true },
      { key: 'jalon', kind: 'milestone', date: '2026-12-06', title: 'Recette' },
      { key: 'loin', kind: 'milestone', date: '2027-03-01', title: 'Fin' },
      { key: 'passé', kind: 'meeting', date: '2026-11-01', title: 'Copil' },
    ])
    expect(w.marks.map((m) => m.key)).toEqual(['retard', 'jalon'])
    expect(w.marks[0]).toMatchObject({ at: 0, tone: 'rough' })
    expect(w.marks[1].at).toBeCloseTo(0.5)
  })

  it('dit la nature par le ton : séance, arbitrage ou date protégée, jalon', () => {
    const w = sixWeeks(today, [
      { key: 's', kind: 'meeting', date: '2026-11-20', title: 'Coproj' },
      { key: 'a', kind: 'arbitration', date: '2026-11-21', title: 'Arbitrage' },
      { key: 'p', kind: 'milestone', date: '2026-11-22', title: 'Jalon protégé', protected: true },
      { key: 'j', kind: 'milestone', date: '2026-11-23', title: 'Jalon' },
    ])
    expect(w.marks.map((m) => m.tone)).toEqual(['accent', 'swell', 'swell', 'ink'])
  })
})

describe('alertes de la file', () => {
  const rough = (id: string) => ({ id, name: `Projet ${id}`, weather: 'rough' as const, reasons: ['grosse mer'] })

  it('regroupe en une ligne plus de deux projets en grosse mer, et mène au portefeuille', () => {
    const feed = dayFeed({ today, ...links, watch: ['a', 'b', 'c', 'd', 'e'].map(rough) })
    expect(feed).toHaveLength(1)
    expect(feed[0]).toMatchObject({ key: 'alerts', title: '5 projets en grosse mer', sub: 'Projet a, Projet b, Projet c et 2 autres', action: 'portfolio' })
  })

  it('les garde une à une jusqu’à deux', () => {
    expect(dayFeed({ today, ...links, watch: ['a', 'b'].map(rough) }).map((f) => f.key)).toEqual(['wa', 'wb'])
  })
})

describe('« Rien à signaler » dans la file (choix du 24/11)', () => {
  const mine = (id: string, quiet_days: number | null, can_declare = true) =>
    ({ id, code: `P-${id}`, name: `Projet ${id}`, weather: 'calm', progress: 0, role: 'manager', next_milestone: null, late_tasks: 0, quiet_days, can_declare, open_risks: null }) as const
  it('propose le geste sur un projet sans nouvelles depuis 7 jours, à qui peut déclarer sa météo', () => {
    const feed = dayFeed({ today, ...links, myProjects: [mine('a', 7), mine('b', 6), mine('c', 30, false), mine('d', null)] })
    expect(feed.map((i) => [i.key, i.action, i.sub])).toEqual([
      ['na', 'news', 'sans nouvelles depuis 7 jours'],
      ['nd', 'news', 'aucune météo déclarée'],
    ])
    expect(feed[0].project).toEqual({ id: 'a', weather: 'calm' })
    // Le projet cité garde son code (règle des codes courts, 1.2.1)
    expect(feed[0].code).toBe('P-a')
  })
})
