import { describe, expect, it } from 'vitest'

import type { WorkItem } from '../api'
import { projectWork } from './projectWork'

const item = (id: string, project_id: string, due: string | null, late = false) =>
  ({ id, project_id, due, late, kind: 'task', title: id, project: '', start: null, progress: null, status: null, via: 'vous', can_update: true, link: '#/' }) as WorkItem

describe('mon travail sur un projet', () => {
  it('ne garde que ce projet', () => {
    const { shown, total } = projectWork([item('a', 'p1', null), item('b', 'p2', null)], 'p1')
    expect(shown.map((i) => i.id)).toEqual(['a'])
    expect(total).toBe(1)
  })

  it('met le retard devant, puis la date la plus proche, sans date en dernier', () => {
    const { shown } = projectWork(
      [item('sans', 'p', null), item('tard', 'p', '2026-12-01'), item('tot', 'p', '2026-11-10'), item('retard', 'p', '2026-11-20', true)],
      'p',
    )
    expect(shown.map((i) => i.id)).toEqual(['retard', 'tot', 'tard'])
  })

  it('compte tout, même au-delà de ce qui est affiché', () => {
    const many = ['a', 'b', 'c', 'd', 'e'].map((id) => item(id, 'p', null))
    const { shown, total } = projectWork(many, 'p')
    expect(shown).toHaveLength(3)
    expect(total).toBe(5)
  })
})
