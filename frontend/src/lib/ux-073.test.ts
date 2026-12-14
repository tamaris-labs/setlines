import { describe, expect, it } from 'vitest'
import { dansCetArbre } from '../test/socle'

/**
 * Garde-fous de la 0.7.3 (composants visuels et téléphone ; plan-0.7.3.md) : ce que la version a
 * mis en commun ne se réécrit pas à la main. La Pro n'est pas lue d'ici (aucun fichier hors de
 * `src/pro/` ne la charge, tests compris).
 */
const sources = import.meta.glob(['../**/*.ts', '../**/*.tsx', '!../pro/**', '!../**/*.test.ts', '!../**/*.test.tsx'], {
  query: '?raw',
  import: 'default',
  eager: true,
}) as Record<string, string>
// Vite écrit `./x.ts` pour un fichier de lib/ et `../d/x.ts` pour les autres
const files = Object.entries(sources).map(([path, text]) => [path.replace(/^\.\//, 'lib/').replace(/^\.\.\//, ''), text] as const)
const using = (needle: string | RegExp) =>
  files.filter(([, text]) => (typeof needle === 'string' ? text.includes(needle) : needle.test(text))).map(([path]) => path)

describe('téléphone (lot 5)', () => {
  it('un défilement animé passe par scrollBehavior(), qui respecte le mouvement réduit', () => {
    expect(using(/behavior:\s*['"]smooth['"]/).filter((p) => p !== 'lib/motion.ts')).toEqual([])
  })

  it('seul lib/keyboard.ts lit visualViewport (le clavier du téléphone)', () => {
    expect(using('visualViewport')).toEqual(['lib/keyboard.ts'])
  })

  it("une feuille ne remet pas de cran moyen ni de hauteur animée", () => {
    expect(using('sl-sheet-medium')).toEqual([])
    expect(using('transition-[height]')).toEqual([])
  })

  it('fenêtre centrée en plein écran sous 768 px, focus automatique au même seuil ; panneau latéral sous 640 px (question 5)', () => {
    const shell = files.find(([p]) => p === 'components/ui/FormShell.tsx')?.[1] ?? ''
    const center = /center:\s*([\s\S]*?)\n\}/.exec(shell)?.[1] ?? ''
    expect(center).toMatch(/max-md:inset-x-0/)
    expect(center).not.toMatch(/(^|[\s'])(max-)?sm:/)
    expect(shell).toMatch(/useMediaQuery\(FULL_SCREEN_FORM_QUERY\)/)
    expect(shell).not.toMatch(/useMobile\(/)
    expect(files.find(([p]) => p === 'lib/breakpoint.ts')?.[1]).toMatch(/FULL_SCREEN_FORM_QUERY = tr\('\(width < 48rem\)'\)/)
    expect(/side:\s*([\s\S]*?)center:/.exec(shell)?.[1]).toMatch(/sm:w-\[var\(--sl-dialog-w-side\)\]/)
  })
})

describe('composants visuels (lot 1)', () => {
  it('une pastille de météo porte toujours son mot (jamais vide)', () => {
    expect(using(/<Badge\s+tone="(calm|swell|rough)"[^>]*\/>/)).toEqual([])
  })

  it('au téléphone, un tableau est une liste dense ; la carte à libellés seulement pour une suite de chiffres sans nom', () => {
    // Retour du propriétaire au téléphone (0.7.3) : Demandes doit se lire comme la liste des projets
    expect(using('phone="cards"').filter((p) => p !== 'components/ui/DataTable.tsx').sort()).toEqual([
      'console/Audience.tsx',
      'domains/arbitrage/PeakBudget.tsx',
      'domains/governance/DecisionsPage.tsx',
      'domains/projects/ScaleTeamPanel.tsx',
    ].filter(dansCetArbre))
  })

  it('un rayon vient des jetons, jamais de pixels', () => {
    expect(using(/rounded-\[\d+px\]/)).toEqual([])
  })
})
