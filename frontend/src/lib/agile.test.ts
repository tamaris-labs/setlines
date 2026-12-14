import { describe, expect, it } from 'vitest'

import type { SprintItem, StoryItem } from '../api'
import { backlogOf, boardOf, canReschedule, linePath, rescheduleProblem, moveId, nextPeriod, placeBefore, overlapping, pointsOf, reviewSlides, stackedAreas, ticks, workingDays } from './agile'

const s = (id: string, over: Partial<StoryItem> = {}): StoryItem => ({
  id,
  sprint_id: null,
  title: id,
  description: null,
  points: 3,
  rank: 0,
  status: 'todo',
  owner_id: null,
  owner: null,
  dor_checked: [],
  dod_checked: [],
  ready: false,
  created_at: '2027-03-01T00:00:00Z',
  done_at: null,
  ...over,
})

const sprint: SprintItem = {
  id: 'S4',
  kind: 'sprint',
  name: 'Sprint 4',
  goal: 'Réservations',
  notes: null,
  start_date: '2027-03-01',
  end_date: '2027-03-14',
  status: 'active',
  committed_points: 10,
  done_points: null,
  points: 10,
  points_done: 5,
  product_owner_id: null,
  carried_count: null,
  carried_to_id: null,
  retro_summary: null,
}

describe('backlog et sprint', () => {
  const stories = [
    s('b', { rank: 2 }),
    s('a', { rank: 1 }),
    s('fini', { status: 'done' }),
    s('x', { sprint_id: 'S4', status: 'doing', points: 5 }),
    s('y', { sprint_id: 'S4', status: 'done', points: 5, done_at: '2027-03-05T16:00:00Z' }),
  ]

  it('range le backlog par priorité et le sprint par statut', () => {
    expect(backlogOf(stories).map((x) => x.id)).toEqual(['a', 'b'])
    const board = boardOf(stories, 'S4')
    expect([board.todo.length, board.doing.length, board.done.length]).toEqual([0, 1, 1])
    expect(pointsOf(stories)).toBe(19)
    expect(moveId(['a', 'b', 'c'], 'c', -1)).toEqual(['a', 'c', 'b'])
    expect(moveId(['a', 'b'], 'a', -1)).toEqual(['a', 'b'])
  })

  it('prépare le support de review', () => {
    const slides = reviewSlides(sprint, stories, 'Portail citoyen', 20)
    expect(slides.map((x) => x.title)).toEqual(['Review · Sprint 4', 'En chiffres', 'Ce qui est fini', 'Ce qui n’est pas fini'])
    expect(slides[1].lead?.[0]).toMatchObject({ value: '5 / 10', tone: 'rough' })
    expect(slides[2].lines.map((l) => l.text)).toEqual(['y'])
    expect(slides[3].lines[0].aside).toBe('5 pts · en cours')
  })
})

describe('graphiques', () => {
  const frame = { width: 110, height: 60, pad: { top: 5, right: 5, bottom: 5, left: 5 } }

  it('trace une ligne qui s’arrête aux jours à venir', () => {
    expect(linePath([10, 5, null], frame, 10)).toBe('M5.0 5.0 L55.0 30.0')
  })

  it('empile le flux cumulé', () => {
    const areas = stackedAreas([{ todo: 1, doing: 1, done: 0 }, { todo: 0, doing: 1, done: 1 }], frame)
    expect(areas.done.startsWith('M5.0 55.0')).toBe(true)
    expect(areas.todo).toContain('Z')
  })

  it('choisit des graduations lisibles', () => {
    expect(ticks(19)).toEqual([0, 5, 10, 15])
    expect(ticks(0)).toEqual([0])
    expect(ticks(4)).toEqual([0, 1, 2, 3, 4])
  })
})

describe('enchaîner les périodes', () => {
  const sprints = [
    { start_date: '2026-10-21', end_date: '2026-11-03' },
    { start_date: '2026-11-04', end_date: '2026-11-08' },
  ]
  it('propose la suite le lendemain de la dernière période, fin incluse', () => {
    expect(nextPeriod(sprints, 14, '2026-10-29')).toEqual({ start: '2026-11-09', end: '2026-11-22' })
    expect(nextPeriod([...sprints].reverse(), 5, '2026-10-29')).toEqual({ start: '2026-11-09', end: '2026-11-13' })
    expect(nextPeriod([], 14, '2026-10-29')).toEqual({ start: '2026-10-29', end: '2026-11-11' })
  })
  it('compte les jours ouvrés et repère un chevauchement', () => {
    expect(workingDays('2026-11-09', '2026-11-22')).toBe(10)
    expect(overlapping(sprints, '2026-11-08', '2026-11-12')).toBe(sprints[1])
    expect(overlapping(sprints, '2026-11-09', '2026-11-12')).toBeNull()
  })
})

describe('placeBefore', () => {
  it('range un élément avant un autre, ou à la fin', () => {
    expect(placeBefore(['a', 'b', 'c', 'd'], 'd', 'b')).toEqual(['a', 'd', 'b', 'c'])
    expect(placeBefore(['a', 'b', 'c'], 'a', null)).toEqual(['b', 'c', 'a'])
    expect(placeBefore(['a', 'b', 'c'], 'a', 'c')).toEqual(['b', 'a', 'c'])
  })
})

describe('replanifier un sprint à venir (lot DD)', () => {
  const periods = [
    { id: 's2', name: 'Sprint 2', status: 'active', start_date: '2026-10-24', end_date: '2026-11-06' },
    { id: 's3', name: 'Sprint 3', status: 'planned', start_date: '2026-11-07', end_date: '2026-11-20' },
    { id: 's4', name: 'Sprint 4', status: 'planned', start_date: '2026-11-21', end_date: '2026-12-04' },
  ]
  it('seul un sprint pas encore démarré se replanifie', () => {
    expect(periods.map(canReschedule)).toEqual([false, true, true])
  })
  it('accepte de nouvelles dates qui ne chevauchent que la période elle-même', () => {
    expect(rescheduleProblem(periods, 's3', '2026-11-09', '2026-11-20')).toBeNull()
    expect(rescheduleProblem(periods, 's4', '2026-12-07', '2026-12-18')).toBeNull()
  })
  it('refuse une fin avant le début et un chevauchement, en le nommant', () => {
    expect(rescheduleProblem(periods, 's3', '2026-11-20', '2026-11-07')).toBe('La fin précède le début.')
    expect(rescheduleProblem(periods, 's3', '2026-11-05', '2026-11-18')).toBe('Ces dates chevauchent Sprint 2.')
    expect(rescheduleProblem(periods, 's3', '2026-11-07', '2026-11-25')).toBe('Ces dates chevauchent Sprint 4.')
    expect(rescheduleProblem(periods, 's3', '', '2026-11-25')).toBe('Indiquez le début et la fin.')
  })
})
