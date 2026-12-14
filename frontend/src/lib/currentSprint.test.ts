import { describe, expect, it } from 'vitest'

import type { AgileData, StoryItem } from '../api'
import { sprintSummary } from './currentSprint'

const story = (id: string, status: StoryItem['status'], extra: Partial<StoryItem> = {}) => ({ id, sprint_id: 'S4', status, ...extra }) as StoryItem
const data = (stories: StoryItem[], current: string | null = 'S4') =>
  ({
    current_sprint_id: current,
    sprints: [{ id: 'S4', kind: 'sprint', name: 'Sprint 4', goal: 'Payer en ligne', status: 'active', start_date: '2026-11-09', end_date: '2026-11-20', points: 13, points_done: 5 }],
    stories,
  }) as unknown as AgileData

describe('sprintSummary (D14)', () => {
  it('compte les jours restants, les stories finies et bloquées du sprint en cours', () => {
    const s = sprintSummary(data([story('a', 'done'), story('b', 'doing', { blocked_reason: 'Attente DNS' }), story('c', 'todo'), story('d', 'todo', { sprint_id: null })]), '2026-11-17')
    expect(s).toMatchObject({ daysLeft: 4, storiesDone: 1, stories: 3, blocked: 1 })
  })
  it('rien sans sprint en cours ; zéro jour une fois la fin passée', () => {
    expect(sprintSummary(data([], null), '2026-11-17')).toBeNull()
    expect(sprintSummary(data([]), '2026-11-25')?.daysLeft).toBe(0)
  })
})
