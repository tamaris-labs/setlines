import { tr } from './i18n'

/** « N décisions à rendre » : l'en-tête de l'écran Arbitrage (audit rc.24, UX-15). Module pur. */
export function decisionsDueLabel(n: number): string {
  return n === 1 ? tr('1 décision à rendre') : tr('{n} décisions à rendre', { n })
}
