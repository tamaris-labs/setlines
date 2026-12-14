import { describe, expect, it } from 'vitest'

import { PRODUIT } from './produit'
import html from '../../index.html?raw'
import manifeste from '../../public/manifest.webmanifest?raw'

/** Nom affiché regroupé (1.1.0) : le nom écrit partout aujourd'hui, à reprendre s'il change. */
const NOM_ECRIT = 'Setlines'
const sources = import.meta.glob('../**/*.{ts,tsx}', { query: '?raw', import: 'default', eager: true }) as Record<string, string>

describe('nom affiché du produit', () => {
  it('le titre et le manifeste portent le nom de la constante', () => {
    expect(html).toContain(`<title>${PRODUIT}</title>`)
    expect(html).toContain(`name="application-name" content="${PRODUIT}"`)
    expect(JSON.parse(manifeste).name).toBe(PRODUIT)
  })
  it('liste les textes qui gardent l’ancien nom quand il change', () => {
    const restants = PRODUIT === NOM_ECRIT
      ? []
      : Object.entries(sources).filter(([path, text]) => !path.endsWith('produit.ts') && text.includes(NOM_ECRIT)).map(([path]) => path)
    expect(restants).toEqual([])
  })
})
