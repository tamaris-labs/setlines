import { describe, expect, it } from 'vitest'

import source from './WorkshopPage.tsx?raw'

// Vérification 0.2.8 : un chef de projet sans droit sur les scénarios (403) lisait « Aucun
// scénario enregistré » ; l'atelier dit l'accès réservé, comme Décisions.
describe('atelier de décision', () => {
  it('un refus de lire les scénarios affiche l’accès réservé, pas une liste vide', () => {
    // 0.7.2 : l'enveloppe commune affiche le refus (403) en place, jamais une liste vide
    expect(source).toMatch(/if \(!saved\.data\)\s*return \(\s*<QueryState query=\{saved\}/)
  })
})
