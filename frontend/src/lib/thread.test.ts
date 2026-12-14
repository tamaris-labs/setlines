import { describe, expect, it } from 'vitest'

import { fileSize, insertMention, keptMentions, matching, mentionQuery, segments } from './thread'

const people = [
  { id: '1', name: 'Thomas Roux' },
  { id: '2', name: 'Julie Bernard' },
  { id: '3', name: 'Élodie Martin' },
]

describe('mentions', () => {
  it('repère la mention en cours de saisie', () => {
    expect(mentionQuery('Bonjour @Th', 11)).toEqual({ start: 8, query: 'Th' })
    expect(mentionQuery('mail@exemple', 12)).toBeNull()
    expect(mentionQuery('@', 1)).toEqual({ start: 0, query: '' })
  })

  it('propose les personnes, sans tenir compte des accents', () => {
    expect(matching(people, 'elo').map((p) => p.id)).toEqual(['3'])
    expect(matching(people, 'rou').map((p) => p.id)).toEqual(['1'])
    expect(matching(people, '')).toHaveLength(3)
  })

  it('insère la mention et ne garde que celles restées dans le texte', () => {
    const r = insertMention('Merci @Th !', 6, 9, people[0])
    expect(r).toEqual({ text: 'Merci @Thomas Roux  !', caret: 19 })
    expect(keptMentions('Merci @Thomas Roux', [people[0], people[1], people[0]])).toEqual([people[0]])
  })
})

describe('messages', () => {
  it('met en valeur mentions et liens, sans HTML', () => {
    const s = segments('@Thomas Roux voir https://exemple.fr/a?b=1 <b>gras</b>', [people[0]])
    expect(s).toEqual([
      { text: '@Thomas Roux', kind: 'mention' },
      { text: ' voir ' },
      { text: 'https://exemple.fr/a?b=1', kind: 'link' },
      { text: ' <b>gras</b>' },
    ])
  })

  it('affiche les tailles', () => {
    expect([fileSize(500), fileSize(2048), fileSize(3.5 * 1024 * 1024)]).toEqual(['500 o', '2 Ko', '3,5 Mo'])
  })
})
