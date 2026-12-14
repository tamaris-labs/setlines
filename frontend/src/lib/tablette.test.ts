import { readdirSync, readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { describe, expect, it } from 'vitest'

// Tablette en portrait (0.8.3, lot B) : de 768 à 1 023 px, les blocs d'un écran passent sur deux
// colonnes par la seule classe commune `.sl-blocs` (styles/ecrans.css). Ces contrôles lisent les
// sources, comme primaryActions.test.ts.
const src = resolve(__dirname, '..')
const read = (file: string) => readFileSync(resolve(src, file), 'utf8')

describe('tablette en portrait', () => {
  it('aucun écran ne pose de `md:` isolé : la tablette passe par `.sl-blocs`', () => {
    const offenders = readdirSync(resolve(src, 'domains')).flatMap((d) =>
      readdirSync(resolve(src, 'domains', d))
        .filter((f) => f.endsWith('.tsx') && !f.endsWith('.test.tsx'))
        .filter((f) => /(^|["'`\s])md:/m.test(read(`domains/${d}/${f}`)))
        .map((f) => `domains/${d}/${f}`),
    )
    expect(offenders).toEqual([])
  })

  it('les écrans à blocs posent `.sl-blocs` sur leur conteneur', () => {
    for (const file of [
      'domains/portfolio/DashboardPage.tsx',
      'domains/projects/ProjectPage.tsx',
      // Sous 1 024 px, la fiche passe par la synthèse du téléphone (balayage de la 0.8.3)
      'domains/projects/MobileSynthesis.tsx',
      'domains/arbitrage/PeakPage.tsx',
      'domains/requests/LineupPage.tsx',
    ]) {
      expect(read(file), file).toContain('sl-blocs')
    }
  })

  it('la règle est bornée à la tablette : au-delà, les classes `lg:` des écrans restent', () => {
    const css = read('styles/ecrans.css')
    const block = css.slice(css.indexOf('@media (width >= 48rem) and (width < 64rem)'))
    expect(block).toContain('.sl-blocs {')
    expect(css).not.toMatch(/@media \(width >= 48rem\) \{\s*\.sl-blocs/)
  })
})
