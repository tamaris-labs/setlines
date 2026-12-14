import { describe, expect, it } from 'vitest'

import { TRIAL_URL } from './demoEntry'

/** rc.26 : fin de B-21 (régions défilantes de tous les écrans) et lien de la démonstration vers l'essai. */
const sources = import.meta.glob('../**/*.tsx', { query: '?raw', import: 'default', eager: true }) as Record<string, string>
const source = (suffix: string) => Object.entries(sources).find(([path]) => path.endsWith('/' + suffix))?.[1] ?? ''

describe('B-21, UX-04 : toute zone qui défile en largeur est une région nommée, atteignable au clavier', () => {
  it('aucun tableau ni carte défilant sans rôle, tabindex et nom', () => {
    const found = Object.entries(sources)
      .filter(([path]) => !/\.test\.tsx?$/.test(path))
      .flatMap(([path, text]) => text.split('\n').map((line, i) => ({ at: `${path}:${i + 1}`, line })))
      // Les rubans d'onglets et les colonnes à glisser (snap) sont des groupes, pas des régions
      .filter(({ line }) => /<(div|Card)\b[^>]*className="[^"]*\boverflow-x-auto\b/.test(line) && !/snap-x|role="group"|sl-segmented|<code/.test(line))
      // Nom traduit, avec ou sans paramètres, ou variable qui en porte un
      .filter(({ line }) => !/role="region" tabIndex=\{0\} aria-label=\{(tr\('[^']+'[,)]|[a-z]\w*\})/.test(line))
      .map(({ at }) => at)
    expect(found).toEqual([])
  })
})

describe('Démonstration : lien discret vers la demande d’essai', () => {
  it('mène au formulaire du site, objet « essai » présélectionné', () => {
    expect(TRIAL_URL).toBe('https://setlines.fr/contact.html?objet=essai')
  })
  it('ne s’affiche qu’en démonstration, dans un nouvel onglet', () => {
    const shell = source('Shell.tsx')
    // Organisation de démonstration, pas seulement serveur de démonstration (audit du 16/11)
    expect(shell).toMatch(/\{me\?\.demo_organisation && \(\n\s*<a href=\{TRIAL_URL\} target="_blank" rel="noopener"/)
  })
})
