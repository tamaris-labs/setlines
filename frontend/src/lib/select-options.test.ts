import { describe, expect, it } from 'vitest'

/** Défaut de la rc.20 (#163) : une même option répétée dans une liste déroulante. */
const sources = import.meta.glob('../**/*.tsx', { query: '?raw', import: 'default', eager: true }) as Record<string, string>

describe('listes déroulantes', () => {
  it('ne répètent pas une option de même valeur', () => {
    const found: string[] = []
    for (const [path, text] of Object.entries(sources)) {
      for (const block of text.split(/<\/Select>|<\/select>/)) {
        const values = [...block.matchAll(/<option value="([^"]+)"/g)].map((m) => m[1])
        const dup = values.filter((v, i) => values.indexOf(v) !== i)
        if (dup.length) found.push(`${path} : ${dup.join(', ')}`)
      }
    }
    expect(found).toEqual([])
  })
})
