import { describe, expect, it } from 'vitest'

import { importButtonLabel, importDone, importSummary, outcomeLabel } from './BulkImport'

const report = (applied: boolean, created: number, kept: number, errors: number) => ({ applied, created, kept, errors, lines: [] })

describe('imports en nombre : textes accordés (audit administrateur 0.1.10, point 6)', () => {
  it('accorde le bilan au nombre, sans « (s) »', () => {
    expect(importSummary('projects', report(true, 1, 0, 2))).toBe('Import fait : 1 projet créé, 0 déjà là, 2 lignes refusées.')
    expect(importSummary('projects', report(false, 3, 1, 1))).toBe('Essai : 3 projets à créer, 1 déjà là, 1 ligne refusée. Rien n’est encore écrit.')
    expect(importSummary('people', report(true, 2, 0, 0))).toBe('Import fait : 2 personnes ajoutées, 0 déjà là, 0 ligne refusée.')
    expect(importSummary('people', report(false, 1, 0, 0))).toBe('Essai : 1 personne à ajouter, 0 déjà là, 0 ligne refusée. Rien n’est encore écrit.')
  })

  it('accorde le message de fin et le bouton', () => {
    expect(importDone('people', 1)).toBe('1 personne ajoutée')
    expect(importDone('people', 4)).toBe('4 personnes ajoutées')
    expect(importDone('projects', 1)).toBe('1 projet créé')
    expect(importDone('projects', 2)).toBe('2 projets créés')
    expect(importButtonLabel(1)).toBe('Importer 1 ligne')
    expect(importButtonLabel(12)).toBe('Importer 12 lignes')
  })

  it('dit « créé » après l’import, « à créer » pendant l’essai (point 5)', () => {
    expect(outcomeLabel('created', false, 'projects')).toBe('À créer')
    expect(outcomeLabel('created', true, 'projects')).toBe('Créé')
    expect(outcomeLabel('created', false, 'people')).toBe('À ajouter')
    expect(outcomeLabel('created', true, 'people')).toBe('Ajoutée')
    expect(outcomeLabel('kept', true, 'people')).toBe('Déjà là')
    expect(outcomeLabel('error', false, 'projects')).toBe('Refusée')
  })

  it('ne garde aucune écriture « (s) » ou « (e) » dans l’écran', () => {
    const source = Object.values(import.meta.glob('./BulkImport.tsx', { query: '?raw', import: 'default', eager: true }))[0] as string
    expect(source).not.toMatch(/\p{L}\((e|s|es)\)/u)
  })
})
