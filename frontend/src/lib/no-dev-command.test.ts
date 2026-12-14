import { describe, expect, it } from 'vitest'

/** Retour du 8 novembre (démo, téléphone) : l'application ne montre pas de commande d'exploitation. */
const sources = import.meta.glob('../{domains,components}/**/*.tsx', { query: '?raw', import: 'default', eager: true }) as Record<string, string>
const screens = Object.entries(sources).filter(([path]) => !path.endsWith('.test.tsx'))

/** Textes affichés : premier argument littéral de tr('…'). */
const labels = (text: string) => [...text.matchAll(/\btr\(\s*'((?:[^'\\]|\\.)*)'/g)].map((m) => m[1])

describe("aucune commande d'exploitation à l'écran", () => {
  it('ne cite pas de « python -m » dans les écrans de l’application', () => {
    const found = screens.filter(([, text]) => /python -m/.test(text)).map(([path]) => path)
    expect(found).toEqual([])
  })

  it('ne parle ni de backend, ni de README, ni d’une API qui ne répond pas (#290)', () => {
    const found = screens.flatMap(([path, text]) =>
      labels(text)
        .filter((l) => /\bbackend\b|\bREADME\b|API ne répond/i.test(l))
        .map((l) => `${path} : ${l}`),
    )
    expect(found).toEqual([])
  })
})
