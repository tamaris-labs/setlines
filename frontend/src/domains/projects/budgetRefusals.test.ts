import { afterEach, describe, expect, it } from 'vitest'

import { setDictForTests, setLangForTests } from '../../lib/i18n'
import { EN } from '../../lib/locales/en'
import { EN_SERVER } from '../../lib/locales/en-server'
import { importDetail } from './budgetRefusals'

describe('Détails de l’import budgétaire traduits (1.1.7)', () => {
  afterEach(() => setLangForTests('fr'))

  it('traduit un refus avec une valeur du fichier, la valeur gardée', () => {
    setLangForTests('en')
    setDictForTests({ ...EN, ...EN_SERVER })
    expect(importDetail('Projet « Médiathèque » introuvable')).toBe('Project “Médiathèque” not found')
    expect(importDetail("Plusieurs projets s'appellent « Voirie » : renommez-en un")).toBe('Several projects are called “Voirie”: rename one')
    expect(importDetail('Référence déjà vue ligne 12')).toBe('Reference already seen on row 12')
    expect(importDetail('Date manquante ou illisible')).toBe('Date missing or unreadable')
  })

  it('traduit les champs mis à jour et les parties séparées par « ; »', () => {
    setLangForTests('en')
    setDictForTests({ ...EN, ...EN_SERVER })
    expect(importDetail('Mis à jour : libellé, montant ; exercice 2027')).toBe('Updated: label, amount; financial year 2027')
    expect(importDetail("Commande soldée ou annulée : seule la date de paiement de ses factures peut changer (montant) ; rouvrez-la d'abord")).toBe(
      'Order closed or cancelled: only the payment date of its invoices can change (amount); reopen it first',
    )
  })

  it('rend le français tel quel en français, et un texte inconnu tel quel', () => {
    expect(importDetail('Projet « Médiathèque » introuvable')).toBe('Projet « Médiathèque » introuvable')
    setLangForTests('en')
    setDictForTests({ ...EN, ...EN_SERVER })
    expect(importDetail('Texte inconnu du serveur')).toBe('Texte inconnu du serveur')
  })
})
