import { describe, expect, it } from 'vitest'

import type { Plan, PlanTask } from '../api'
import { FULL_ACCESS } from './access'
import { DEFAULT_COLUMNS, addedTask, columnOf, columnsError, flow, full, keyFor, lanes, neighbour, nextPull, progressFor } from './board'

const CUSTOM = [
  DEFAULT_COLUMNS[0],
  DEFAULT_COLUMNS[1],
  { key: 'recette', label: 'En recette', stage: 'doing' as const },
  DEFAULT_COLUMNS[2],
]

const task = (id: string, over: Partial<PlanTask> = {}): PlanTask => ({
  id,
  parent_id: 'ph',
  kind: 'task',
  name: id,
  start_date: '2027-01-04',
  end_date: '2027-01-15',
  progress: 0,
  done: false,
  milestone_kind: null,
  due_date: null,
  vendor: false,
  company_id: null,
  sort_order: 0,
  protected: false,
  ...over,
})

const plan = (tasks: PlanTask[], columns = DEFAULT_COLUMNS): Plan => ({
  project_id: 'p',
  project_name: 'P',
  has_plan: true,
  start_date: null,
  end_date: null,
  progress: 0,
  access: FULL_ACCESS,
  tasks: [task('ph', { kind: 'phase', parent_id: null, name: 'Déploiement' }), ...tasks],
  dependencies: [],
  board_columns: columns,
  sprints: [],
  teams: [{ id: 'infra', name: 'Infrastructure' }],
  companies: [{ id: 'hexa', name: 'Hexa Réseaux' }],
})

describe('carte créée', () => {
  it('se retrouve dans le planning renvoyé', () => {
    expect(addedTask(plan([task('a')]), plan([task('a'), task('b')]))?.id).toBe('b')
    expect(addedTask(plan([task('a')]), plan([task('a')]))).toBeUndefined()
  })
})

describe('kanban', () => {
  it('range selon l’avancement, ou la colonne choisie si elle s’accorde', () => {
    expect(columnOf({ progress: 0 }, DEFAULT_COLUMNS)).toBe('todo')
    expect(columnOf({ progress: 50 }, DEFAULT_COLUMNS)).toBe('doing')
    expect(columnOf({ progress: 50, board_column: 'recette' }, CUSTOM)).toBe('recette')
    expect(columnOf({ progress: 100, board_column: 'recette' }, CUSTOM)).toBe('done')
  })

  it('ajuste l’avancement au strict nécessaire', () => {
    expect(progressFor('done', 30)).toBe(100)
    expect(progressFor('todo', 30)).toBe(0)
    expect(progressFor('doing', 30)).toBe(30)
    expect(progressFor('doing', 0)).toBe(10)
  })

  it('compose les colonnes avec équipe, prestataire et retard', () => {
    const l = lanes(
      plan(
        [
          task('b', { end_date: '2027-02-01', progress: 40, team_id: 'infra' }),
          task('a', { end_date: '2027-01-10', progress: 40, company_id: 'hexa', vendor: true }),
          task('c', { progress: 100 }),
          task('d', { parent_id: 'autre' }),
        ],
        CUSTOM,
      ),
      '2027-01-20',
      'ph',
    )
    expect(l.map((x) => x.cards.map((c) => c.task.id))).toEqual([[], ['a', 'b'], [], ['c']])
    const [a, b] = l[1].cards
    expect([a.company, a.late, a.phase]).toEqual(['Hexa Réseaux', true, 'Déploiement'])
    expect([b.team, b.late]).toEqual(['Infrastructure', false])
  })

  it('aide à gérer les colonnes', () => {
    expect(neighbour(CUSTOM, 'doing', 1)?.key).toBe('recette')
    expect(neighbour(CUSTOM, 'todo', -1)).toBeNull()
    expect(keyFor('En recette', ['recette'])).toBe('en-recette')
    expect(keyFor('En recette', ['en-recette'])).toBe('en-recette-2')
    expect(keyFor('Été !', [])).toBe('ete')
    expect(columnsError(CUSTOM)).toBeNull()
    expect(columnsError([CUSTOM[0], CUSTOM[3]])).toContain('au moins')
  })
})

describe('tirer et mesurer le flux (lot BE)', () => {
  const col = (key: string, stage: 'todo' | 'doing' | 'done', limit?: number) => ({ key, label: key, stage, limit })
  const card = (id: string, start: string, end: string) => ({ task: { id, start_date: start, end_date: end } as PlanTask, phase: null, team: null, company: null, person: null, late: false })
  const board = [
    { column: col('todo', 'todo'), cards: [card('a', '2026-10-01', '2026-11-01'), card('b', '2026-10-01', '2026-11-01')] },
    { column: col('doing', 'doing', 2), cards: [card('c', '2026-10-20', '2026-11-05')] },
    { column: col('done', 'done'), cards: [card('d', '2026-09-01', '2026-10-15'), card('e', '2026-08-01', '2026-09-01')] },
  ]
  it('tire la première carte à faire tant que la limite le permet', () => {
    expect(nextPull(board)?.card.task.id).toBe('a')
    const fullBoard = [board[0], { ...board[1], cards: [...board[1].cards, card('x', '2026-10-28', '2026-11-05')] }, board[2]]
    expect(full(fullBoard[1])).toBe(true)
    expect(nextPull(fullBoard)).toBeNull()
  })

  it('ne tire pour un contributeur qu’une carte libre ou la sienne, et la lui donne (0.2.1, F2)', () => {
    const other = { ...board[0].cards[0], task: { ...board[0].cards[0].task, assignee_id: 'hugo' } }
    const lanesOf = [{ ...board[0], cards: [other, board[0].cards[1]] }, board[1], board[2]]
    expect(nextPull(lanesOf, 'ines')).toMatchObject({ card: { task: { id: 'b' } }, take: true })
    expect(nextPull(lanesOf, 'hugo')).toMatchObject({ card: { task: { id: 'a' } }, take: false })
    expect(nextPull([{ ...board[0], cards: [other] }, board[1], board[2]], 'ines')).toBeNull()
  })
  it('mesure en-cours, débit sur 30 jours et âge moyen', () => {
    expect(flow(board, '2026-10-30')).toEqual({ wip: 1, limit: 2, done30: 1, age: 10 })
  })
})
