/**
 * Pourquoi « Nouveau projet » ne propose rien (#290, PEM-01). Sans portefeuille, une
 * administratrice lisait « vos droits ne permettent pas » : la vraie cause est l'absence de
 * portefeuille, qu'elle seule peut créer.
 */
export type CreateGate = 'open' | 'no-portfolio' | 'no-rights'

export function createGate(options: { portfolios: unknown[]; parents: unknown[] }, isAdmin: boolean): CreateGate {
  if (options.portfolios.length || options.parents.length) return 'open'
  // L'administratrice a tous les droits : sans portefeuille proposé, il n'en existe aucun
  return isAdmin ? 'no-portfolio' : 'no-rights'
}
