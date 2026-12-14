import { describe, expect, it } from 'vitest'
import { leavesMenu } from './menuSheet'

const node = (inLink: boolean) => ({ closest: (s: string) => (s === 'a[href]' && inLink ? {} : null) })

describe('feuille « Plus » du téléphone', () => {
  it('se referme sur un lien, même vers l’écran déjà ouvert', () => {
    expect(leavesMenu(node(true))).toBe(true)
  })
  it('reste ouverte sur un bouton ou un titre de groupe', () => {
    expect(leavesMenu(node(false))).toBe(false)
    expect(leavesMenu(null)).toBe(false)
    expect(leavesMenu({})).toBe(false)
  })
})
