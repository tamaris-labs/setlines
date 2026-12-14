import { describe, expect, it } from 'vitest'

import { feedEntries } from './requestFeed'

const ev = (id: string, at: string) => ({ id, created_at: at, author: 'A', status: 'submitted' as const, comment: null })
const msg = (id: string, at: string) => ({ id, created_at: at, author: 'B', user_id: null, body: '<p>x</p>', mentions: [], edited_at: null, deleted: false, mine: false, can_delete: false })
const file = (id: string, at: string) => ({ id, created_at: at, author: 'C', filename: 'f.pdf', content_type: 'application/pdf', size: 10, can_delete: false, url: '/api/attachments/x' })

describe('fil d\'une demande', () => {
  it('mêle événements, messages et fichiers, le plus récent en bas', () => {
    const out = feedEntries({
      events: [ev('e1', '2026-11-03T09:12:00Z'), ev('e2', '2026-11-18T16:20:00Z')],
      comments: [msg('m1', '2026-11-05T14:42:00Z')],
      attachments: [file('f1', '2026-11-07T10:05:00Z')],
    })
    expect(out.map((e) => e.id)).toEqual(['e1', 'm1', 'f1', 'e2'])
  })

  it('à date égale, range par identifiant', () => {
    const at = '2026-11-03T09:12:00Z'
    const out = feedEntries({ events: [ev('b', at)], comments: [msg('a', at)], attachments: [] })
    expect(out.map((e) => e.type)).toEqual(['message', 'event'])
  })

  it('sans événement (fil d\'un autre objet), ne garde que les messages', () => {
    expect(feedEntries({ events: [], comments: [msg('m', '2026-11-03T09:12:00Z')], attachments: [] })).toHaveLength(1)
  })
})
