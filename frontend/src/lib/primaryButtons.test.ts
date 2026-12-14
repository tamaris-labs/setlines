import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { describe, expect, it } from 'vitest'

import { screens } from '../test/sourceScreens'
import { dansCetArbre } from '../test/socle'

// Un bouton plein par zone (décision 7 du 3 décembre, cahier des composants 0.7, § 3.5) : au plus
// un variant="primary" par fichier. Les fichiers déjà au-delà sont gelés avec leur compte, qui ne
// fait que baisser ; un cas d'états exclusifs (un seul bouton plein affiché à la fois) s'y écrit
// avec sa raison.
const src = resolve(__dirname, '..')

const FROZEN: Record<string, number> = {
  'components/BenefitsPanel.tsx': 2,
  'components/CalendarSync.tsx': 2,
  'components/LaunchDialog.tsx': 2,
  'domains/organisation/MyApiCard.tsx': 2,
  'components/SecondFactorCard.tsx': 2,
  'components/ThreadPanel.tsx': 2,
  'domains/agile/BacklogImport.tsx': 3,
  'domains/budget/ProcurementPage.tsx': 3,
  'domains/organisation/CompliancePanel.tsx': 2,
  'domains/planning/ImportPage.tsx': 2,
  // Catalogue : montre chaque variante et chaque état, ce n'est pas une zone de travail
  'domains/platform/catalogue/ButtonDemo.tsx': 4,
  'domains/projects/IncrementContent.tsx': 4,
  'domains/projects/ProjectPage.tsx': 3,
  'pro/CodeLinkPanel.tsx': 2,
}

const count = (file: string) => (readFileSync(resolve(src, file), 'utf8').match(/variant="primary"/g) ?? []).length

describe('un bouton plein par zone', () => {
  it('au plus un variant="primary" par fichier, hors liste gelée', () => {
    const over = screens().filter((f) => count(f) > (FROZEN[f] ?? 1)).map((f) => `${f} : ${count(f)} (plafond ${FROZEN[f] ?? 1})`)
    expect(over).toEqual([])
  })

  it('la liste gelée ne fait que baisser : un compte revenu sous son plafond se met à jour', () => {
    const stale = Object.entries(FROZEN).filter(([f, n]) => {
      if (!dansCetArbre(f)) return false
      try {
        return count(f) < n
      } catch {
        return true
      }
    })
    expect(stale.map(([f, n]) => `${f} : ${n} → ${(() => { try { return count(f) } catch { return 'supprimé' } })()}`)).toEqual([])
  })
})
