import { describe, expect, it } from 'vitest'

import { askedGovernanceView, budgetViews, governanceViews } from './projectViews'
import { viewHref } from './useSubView'

const access = (can_see_risks: boolean) => ({ access: { can_see_risks } }) as never

describe('vues des pages d’un projet (0.3.2, PR 4)', () => {
  it('l’adresse d’une vue : rien pour la première, « &vue= » derrière un onglet', () => {
    expect(viewHref('#/projets/p?onglet=budget', 'synthese', 'synthese')).toBe('#/projets/p?onglet=budget')
    expect(viewHref('#/projets/p?onglet=budget', 'commandes', 'synthese')).toBe('#/projets/p?onglet=budget&vue=commandes')
    expect(viewHref('#/projets/p/agile', 'backlog', 'sprint')).toBe('#/projets/p/agile?vue=backlog')
  })

  it('la gouvernance en trois vues, dans les droits', () => {
    expect(governanceViews(access(true), new Set()).map(([v, l]) => `${v}:${l}`)).toEqual(['risques:Risques', 'instances:Instances', 'equipe:Équipe'])
    // Sans les risques : la première vue dit ce qu'elle montre ; sans instances non plus : pas de vue vide
    expect(governanceViews(access(false), new Set()).map(([, l]) => l)).toEqual(['Arbitrages', 'Instances', 'Équipe'])
    expect(governanceViews(access(false), new Set(['instances'])).map(([v]) => v)).toEqual(['instances', 'equipe'])
  })

  it('les anciennes adresses ouvrent la bonne vue', () => {
    expect(askedGovernanceView('#/projets/p?onglet=arbitrages&arbitrage=a')).toBe('risques')
    expect(askedGovernanceView('#/projets/p?onglet=instances&action=x')).toBe('instances')
    expect(askedGovernanceView('#/projets/p?onglet=gouvernance&vue=equipe')).toBe('equipe')
    expect(askedGovernanceView('#/projets/p?onglet=gouvernance')).toBeNull()
  })

  it('AP/CP (Enveloppe en privé) seulement si une autorisation existe (P8)', () => {
    expect(budgetViews(true).map(([v]) => v)).not.toContain('apcp')
    expect(budgetViews(false).map(([v]) => v)).not.toContain('apcp')
    expect(budgetViews(true, true)).toContainEqual(['apcp', 'AP/CP'])
    expect(budgetViews(false, true)).toContainEqual(['apcp', 'Enveloppe'])
  })
})
