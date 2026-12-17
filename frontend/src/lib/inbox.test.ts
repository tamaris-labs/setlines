import { describe, expect, it } from 'vitest'

import type { NotificationItem } from '../api'
import { dayLabel, groupCount, inboxByProject, isOpen, NO_PROJECT } from './inbox'

const n = (id: string, created_at: string, project: string | null, read = false): NotificationItem => ({
  id,
  kind: 'mention',
  title: id,
  body: null,
  link: null,
  urgent: false,
  created_at,
  read,
  project_id: project ? `id-${project}` : null,
  project_code: project ? `P-${project}` : null,
  project_name: project,
})

describe('« À traiter » au téléphone, groupé par projet', () => {
  it('un groupe par projet, non lues d’abord puis la plus récente, « Sans projet » en dernier', () => {
    const groups = inboxByProject([
      n('a', '2026-10-31T09:00:00', null),
      n('b', '2026-10-31T08:00:00', 'Portail', true),
      n('c', '2026-10-31T07:00:00', 'M365'),
      n('d', '2026-10-30T06:00:00', 'Portail'),
      n('e', '2026-10-29T06:00:00', 'M365'),
      n('f', '2026-10-28T06:00:00', 'Voirie', true),
    ])
    expect(groups.map((g) => [g.label, g.items.map((i) => i.id), g.unread, g.open])).toEqual([
      ['M365', ['c', 'e'], 2, true],
      ['Portail', ['d', 'b'], 1, true],
      ['Voirie', ['f'], 0, false],
      [NO_PROJECT, ['a'], 1, true],
    ])
    // Le code du projet passe à l'en-tête du groupe (règle des codes courts, 1.2.1)
    expect(groups.map((g) => g.code)).toEqual(['P-M365', 'P-Portail', 'P-Voirie', undefined])
  })

  it('un projet sans nom lisible (confidentiel, devenu invisible) va avec « Sans projet », sans être nommé', () => {
    const hidden: NotificationItem = { ...n('x', '2026-10-31T09:00:00', null), project_id: 'id-secret', project_name: null }
    const groups = inboxByProject([hidden, n('y', '2026-10-30T09:00:00', null, true)])
    expect(groups).toHaveLength(1)
    expect(groups[0]).toMatchObject({ key: 'none', label: NO_PROJECT, unread: 1 })
    expect(groups[0].items.map((i) => i.id)).toEqual(['x', 'y'])
    expect(groups.map((g) => g.key)).not.toContain('id-secret')
  })

  it('une boîte vide ne donne aucun groupe', () => {
    expect(inboxByProject([])).toEqual([])
  })

  it('le repli choisi l’emporte sur l’ouverture d’emblée', () => {
    expect(isOpen({ key: 'p', open: true }, new Map())).toBe(true)
    expect(isOpen({ key: 'p', open: true }, new Map([['p', false]]))).toBe(false)
    expect(isOpen({ key: 'p', open: false }, new Map([['p', true]]))).toBe(true)
  })

  it('le nombre de l’en-tête dit les non lues quand toutes ne le sont pas', () => {
    expect(groupCount({ items: [{}, {}] as NotificationItem[], unread: 0 })).toBe('2')
    expect(groupCount({ items: [{}, {}] as NotificationItem[], unread: 2 })).toBe('2')
    expect(groupCount({ items: [{}, {}, {}] as NotificationItem[], unread: 1 })).toBe('1 non lue sur 3')
    expect(groupCount({ items: [{}, {}, {}] as NotificationItem[], unread: 2 })).toBe('2 non lues sur 3')
  })

  it('donne l’année d’un jour d’une autre année', () => {
    expect(dayLabel('2025-12-30', '2026-01-05')).toBe('30 décembre 2025')
    expect(dayLabel('2026-10-30', '2026-10-31')).toBe('Hier')
  })
})
