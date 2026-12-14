import { describe, expect, it } from 'vitest'

/**
 * RGAA 5.4 (grille de la 0.9.1, daté en 0.9.2) : chaque tableau de données porte un titre
 * associé (`caption`, masqué à l'écran s'il double un titre visible). Le composant commun
 * DataTable le pose déjà ; ce contrôle couvre les tableaux faits à la main.
 */
const sources = import.meta.glob('../**/*.tsx', { query: '?raw', import: 'default', eager: true }) as Record<string, string>

describe('RGAA 5.4 : titre des tableaux', () => {
  it('chaque <table> est suivie de son <caption>', () => {
    const missing: string[] = []
    for (const [path, text] of Object.entries(sources)) {
      if (path.endsWith('.test.tsx')) continue
      const lines = text.split('\n')
      lines.forEach((line, i) => {
        if (!/<table[\s>]/.test(line)) return
        // La balise ouvrante peut tenir sur plusieurs lignes : le titre suit dans les lignes d'après
        if (!lines.slice(i, i + 4).some((l) => l.includes('<caption'))) missing.push(`${path}:${i + 1}`)
      })
    }
    expect(missing).toEqual([])
  })
})
