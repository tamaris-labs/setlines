import { describe, expect, it } from 'vitest'
import { dansCetArbre } from '../test/socle'

/**
 * Garde-fous de la 0.7.2 (navigation, états, messages ; plan-0.7.2.md, étape E) : ce que la
 * version a retiré ne revient pas, et les listes gelées ne font que diminuer. La Pro n'est pas
 * lue d'ici (aucun fichier hors de `src/pro/` ne la charge, tests compris).
 */
const sources = import.meta.glob(['../**/*.tsx', '!../pro/**', '!../**/*.test.tsx'], { query: '?raw', import: 'default', eager: true }) as Record<string, string>
const files = Object.entries(sources).map(([path, text]) => [path.replace(/^\.\.\//, ''), text] as const)
const outsideBricks = files.filter(([path]) => !path.startsWith('components/ui/'))

describe('états (lot 2)', () => {
  it('un chargement passe par le squelette commun, jamais par un clignotement écrit à la main', () => {
    expect(files.filter(([, text]) => text.includes('animate-pulse')).map(([path]) => path)).toEqual([])
  })

  // Requêtes dont l'échec n'a pas de branche (ni QueryState, ni erreur lue) : des compléments, pour
  // la plupart (palette, visite, cartes facultatives), où l'absence de données est voulue. Liste
  // gelée au 3 décembre : un écran neuf dit son échec, un écran repris sort de la liste. Rangement
  // de la 0.7.4 : quatre requêtes déjà muettes sorties de fichiers communs qui avaient une erreur lue.
  const SILENT = [
    'components/ArbitrationReassign.tsx',
    'components/CommandPalette.tsx',
    'components/ContextTrail.tsx',
    'components/MaintenanceBanner.tsx',
    'components/PersonLoad.tsx',
    'components/QuickCreate.tsx',
    'components/TeamDemand.tsx',
    'components/Tour.tsx',
    'console/Prospects.tsx',
    'domains/agile/StoryDialog.tsx',
    'domains/arbitrage/DecisionsToRender.tsx',
    'domains/organisation/ProCard.tsx',
    'domains/organisation/SetupPage.tsx',
    'domains/planning/ProgrammeTimeline.tsx',
    'domains/platform/ConsoleMachine.tsx',
    'domains/platform/ConsoleSuivi.tsx',
    'domains/platform/HelpPage.tsx',
    'domains/portfolio/BenefitsSummary.tsx',
    'domains/portfolio/ComplianceCard.tsx',
    'domains/portfolio/OptionalCards.tsx',
    'domains/portfolio/ScoresCard.tsx',
    'domains/projects/CurrentSprint.tsx',
    'domains/projects/MobileSynthesis.tsx',
    'domains/projects/OriginLink.tsx',
    'domains/projects/ProgrammeBudgetPanel.tsx',
    'domains/projects/ProgrammeOutlook.tsx',
    'domains/projects/ScaleSettings.tsx',
  ]
  const silent = files
    .filter(([, text]) => text.includes('useQuery(') && !/QueryState|isError|\.error\b|error:|throwOnError|ErrorNotice/.test(text))
    .map(([path]) => path)
    .sort()

  it('une requête neuve dit son échec (liste gelée des requêtes muettes)', () => {
    expect(silent.filter((path) => !SILENT.includes(path))).toEqual([])
  })

  it('la liste gelée ne garde que des requêtes encore muettes', () => {
    expect(SILENT.filter((path) => dansCetArbre(path) && !silent.includes(path))).toEqual([])
  })
})

describe('cadre et navigation (lots 1 et 3)', () => {
  it('la barre du téléphone prend sa hauteur du jeton, pas d’une valeur écrite', () => {
    expect(files.filter(([, text]) => /(?<![\w-])top-14(?![\w-])/.test(text)).map(([path]) => path)).toEqual([])
  })

  it('le retour vers l’écran parent passe par la barre (BackLink), pas par un lien écrit à la main', () => {
    // Seule exception : la sortie du menu d'un projet vers tous les projets, dans le menu lui-même
    const handMade = outsideBricks
      .filter(([, text]) => /<a\b[^>]*>\s*\{tr\('(←|‹) /.test(text))
      .map(([path]) => path)
    expect(handMade).toEqual(['components/SideNav.tsx'])
  })
})

describe('bascules (lot 3)', () => {
  it('un bouton à deux états passe par ToggleButton ou Segmented (liste gelée)', () => {
    // Laissés à la main, raison écrite au plan : les pourcentages de la fiche de tâche (boutons
    // de valeur), la barre du Gantt, l'écran de suivi de la console
    const raw = outsideBricks.filter(([, text]) => text.includes('aria-pressed')).map(([path]) => path).sort()
    expect(raw).toEqual(['components/TaskSheet.tsx', 'domains/platform/ConsoleSuivi.tsx', 'gantt/GanttChart.tsx'])
  })
})
