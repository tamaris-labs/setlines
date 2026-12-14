import { describe, expect, it } from 'vitest'

import { excerpt, formatSelection, imageIds, imageMarkup, linkParts, parseInline, parseRich, plainText } from './richText'

describe('texte long : liens et aperçu (0.1.14)', () => {
  it('rend une adresse web cliquable, sans la ponctuation qui la suit', () => {
    expect(linkParts('Plan : https://exemple.fr/plan.pdf, à relire.')).toEqual([
      { text: 'Plan : ' },
      { text: 'https://exemple.fr/plan.pdf', href: 'https://exemple.fr/plan.pdf' },
      { text: ', à relire.' },
    ])
  })
  it('garde plusieurs adresses et le texte entre elles', () => {
    const parts = linkParts('http://a.fr et (https://b.fr/x?y=1)')
    expect(parts.filter((p) => p.href).map((p) => p.href)).toEqual(['http://a.fr', 'https://b.fr/x?y=1'])
    expect(parts.map((p) => p.text).join('')).toBe('http://a.fr et (https://b.fr/x?y=1)')
  })
  it('ne fait un lien que de http et https', () => {
    expect(linkParts('javascript:alert(1) ftp://x.fr mailto:a@b.fr')).toEqual([{ text: 'javascript:alert(1) ftp://x.fr mailto:a@b.fr' }])
    expect(linkParts('')).toEqual([])
  })
  it('donne un aperçu sur une ligne', () => {
    expect(excerpt('Relever\n les  cotes')).toBe('Relever les cotes')
    expect(excerpt('a'.repeat(200), 20)).toHaveLength(20)
    expect(excerpt(null)).toBe('')
  })
})

const ID = '0b6c2c3e-1f0a-4c55-9a39-3d2a5c1e7f10'

describe('texte enrichi : mise en page légère (0.1.14)', () => {
  it('reconnaît gras, italique, lien nommé, adresse et image', () => {
    expect(parseInline(`**Lot 2** *urgent* [plan](https://a.fr/p) https://b.fr. ![Façade](piece:${ID})`)).toEqual([
      { kind: 'bold', children: [{ kind: 'text', text: 'Lot 2' }] },
      { kind: 'text', text: ' ' },
      { kind: 'italic', children: [{ kind: 'text', text: 'urgent' }] },
      { kind: 'text', text: ' ' },
      { kind: 'link', text: 'plan', href: 'https://a.fr/p' },
      { kind: 'text', text: ' ' },
      { kind: 'link', text: 'https://b.fr', href: 'https://b.fr' },
      { kind: 'text', text: '. ' },
      { kind: 'image', id: ID, alt: 'Façade' },
    ])
  })
  it('refuse les liens et images hors http(s) et pièces jointes', () => {
    expect(parseInline('[x](javascript:alert(1)) ![y](https://ailleurs.fr/i.png)').every((n) => n.kind === 'text' || n.kind === 'link')).toBe(true)
    expect(parseInline('[x](javascript:alert(1))').some((n) => n.kind === 'link')).toBe(false)
    expect(imageIds('![y](https://ailleurs.fr/i.png)')).toEqual([])
  })
  it('laisse un astérisque seul et une multiplication tranquilles', () => {
    expect(parseInline('3 * 4 = 12')).toEqual([{ kind: 'text', text: '3 * 4 = 12' }])
  })
  it('découpe titres, listes et paragraphes', () => {
    const blocks = parseRich('## Contexte\nLigne 1\nLigne 2\n\n- un\n- deux\n1. premier\n2. second')
    expect(blocks.map((b) => b.kind)).toEqual(['heading', 'paragraph', 'list', 'list'])
    expect(blocks[1]).toMatchObject({ kind: 'paragraph', lines: [[{ text: 'Ligne 1' }], [{ text: 'Ligne 2' }]] })
    expect(blocks[2]).toMatchObject({ ordered: false, items: [[{ text: 'un' }], [{ text: 'deux' }]] })
    expect(blocks[3]).toMatchObject({ ordered: true })
    expect(parseRich('')).toEqual([])
  })
  it('donne le texte sans mise en page pour un aperçu', () => {
    expect(plainText(`## Titre\n**gras** [lien](https://a.fr) ![photo](piece:${ID})`)).toBe('Titre\ngras lien ')
    expect(excerpt(`- un\n- **deux**`)).toBe('un deux')
    expect(imageIds(`a ![b](piece:${ID.toUpperCase()})`)).toEqual([ID])
    expect(imageMarkup(ID, 'Photo [1].JPG')).toBe(`![Photo  1](piece:${ID})`)
  })
  it('met en forme la sélection', () => {
    expect(formatSelection('Livrer le lot', 7, 13, 'bold')).toEqual({ value: 'Livrer **le lot**', start: 9, end: 15 })
    expect(formatSelection('a\nb', 0, 3, 'list').value).toBe('- a\n- b')
    expect(formatSelection('- a\n- b', 0, 7, 'list').value).toBe('a\nb')
    expect(formatSelection('Contexte', 2, 2, 'heading').value).toBe('## Contexte')
    const link = formatSelection('voir doc', 5, 8, 'link')
    expect(link.value).toBe('voir [doc](https://)')
    expect(link.value.slice(link.start, link.end)).toBe('https://')
  })
})
