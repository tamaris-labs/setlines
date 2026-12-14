import { describe, expect, it } from 'vitest'

import { withHashParam } from './sheetParam'

describe('fiche dans l’adresse (audit U02)', () => {
  it('ajoute le paramètre', () => {
    expect(withHashParam('#/projets/a/planning', 'tache', 't1')).toBe('#/projets/a/planning?tache=t1')
  })
  it('remplace la valeur sans toucher aux autres paramètres', () => {
    expect(withHashParam('#/projets/a/agile?vue=backlog&tache=t1', 'tache', 't2')).toBe('#/projets/a/agile?vue=backlog&tache=t2')
  })
  it('retire le paramètre à la fermeture', () => {
    expect(withHashParam('#/projets/a/planning?tache=t1', 'tache', null)).toBe('#/projets/a/planning')
    expect(withHashParam('#/tableau-de-bord?tache=t1&x=1', 'tache', null)).toBe('#/tableau-de-bord?x=1')
  })
  it('adresse vide : l’accueil', () => {
    expect(withHashParam('', 'tache', null)).toBe('#/')
  })
})
