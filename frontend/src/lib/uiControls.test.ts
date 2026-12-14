import { readdirSync, readFileSync, statSync } from 'node:fs'
import { join, relative, resolve, sep } from 'node:path'
import { describe, expect, it } from 'vitest'
import { dansCetArbre } from '../test/socle'

// Contrôles de la 0.7.1 (lot 6 ; cahier des composants, § 6). Ils lisent les sources, comme
// primaryActions.test.ts. Les listes gelées ne font que baisser : un fichier migré en sort
// dans la même PR (le test le signale).
const src = resolve(__dirname, '..')

function files(dir: string): string[] {
  return readdirSync(dir).flatMap((name) => {
    const path = join(dir, name)
    if (statSync(path).isDirectory()) return files(path)
    return /\.tsx?$/.test(name) && !/\.test\.tsx?$/.test(name) ? [path] : []
  })
}

const sources = files(src)
  .map((path) => ({ file: relative(src, path).split(sep).join('/'), text: readFileSync(path, 'utf8') }))
  .filter((s) => !s.file.startsWith('components/ui/'))

/** Une fenêtre qui contient un formulaire hors de la coque commune (FormShell) */
const rawFormDialog = (text: string) => text.includes('<DialogContent') && /<form[\s>]/.test(text)

/** Une notification d'erreur qui montre le texte brut de l'API : notifyError le fait */
const rawErrorToasts = (text: string) => (text.match(/toast\.error\([^;]{0,200}?\.message/gs) ?? []).length

describe('contrôles de la 0.7.1', () => {
  it('une fenêtre de saisie passe par la coque commune', () => {
    const now = sources.filter((s) => s.file.endsWith('.tsx') && rawFormDialog(s.text)).map((s) => s.file)
    expect(now.filter((f) => !FORM_DIALOGS.includes(f)), 'fenêtre à formulaire hors de FormShell').toEqual([])
    expect(FORM_DIALOGS.filter((f) => dansCetArbre(f) && !now.includes(f)), 'fichier migré : le retirer de FORM_DIALOGS').toEqual([])
  })

  it('une erreur de l’API se notifie par notifyError', () => {
    const now = Object.fromEntries(
      sources
        .filter((s) => s.file !== 'lib/apiError.ts')
        .map((s) => [s.file, rawErrorToasts(s.text)] as const)
        .filter(([, n]) => n > 0),
    )
    const over = Object.entries(now).filter(([f, n]) => n > (ERROR_TOASTS[f] ?? 0))
    expect(over, 'toast.error(….message) : passer par notifyError (lib/apiError.ts)').toEqual([])
    const lower = Object.entries(ERROR_TOASTS).filter(([f, n]) => dansCetArbre(f) && (now[f] ?? 0) < n)
    expect(lower, 'notifications migrées : baisser ERROR_TOASTS').toEqual([])
  })
})

/** Fenêtres à formulaire sans la coque, relevé du 3 décembre 2026 après les lots 5a et 5b */
const FORM_DIALOGS = [
  'console/actions.tsx',
]

/** `toast.error(….message)` par fichier, relevé du 3 décembre 2026 */
const ERROR_TOASTS: Record<string, number> = {
  'domains/organisation/ApiAccessPanel.tsx': 2,
  'components/ArbitrationsPanel.tsx': 1,
  'components/AssistantPanel.tsx': 1,
  'components/AssistedAccess.tsx': 2,
  'components/BenefitsPanel.tsx': 3,
  'components/BulkImport.tsx': 2,
  'components/CalendarSync.tsx': 3,
  'components/ChannelsPanel.tsx': 1,
  'components/DiscussButton.tsx': 1,
  'domains/portfolio/FeatureSuggestion.tsx': 1,
  'domains/platform/ConsoleMaintenance.tsx': 2,
  'domains/resources/PeopleLoad.tsx': 1,
  'components/Marks.tsx': 1,
  'domains/organisation/MyApiCard.tsx': 1,
  'components/ProjectCodeCard.tsx': 1,
  'components/Related.tsx': 2,
  'components/RenderPane.tsx': 1,
  'components/SecondFactorCard.tsx': 1,
  'domains/organisation/SecurityPanel.tsx': 7,
  'components/Shell.tsx': 1,
  'components/SideNav.tsx': 2,
  'components/TaskLines.tsx': 1,
  'components/TaskSheet.tsx': 1,
  'components/ThreadPanel.tsx': 5,
  'components/TimePanel.tsx': 1,
  'domains/organisation/TrainingPanel.tsx': 1,
  'domains/agile/AgilePage.tsx': 4,
  'domains/agile/BacklogImport.tsx': 2,
  'domains/agile/Rituals.tsx': 5,
  'domains/agile/SprintPlanning.tsx': 3,
  'domains/arbitrage/PeakPage.tsx': 4,
  'domains/arbitrage/PeakScenarios.tsx': 2,
  'domains/arbitrage/WorkshopPage.tsx': 2,
  'domains/budget/ProcurementPage.tsx': 5,
  'domains/collaboration/FeedbackPage.tsx': 1,
  'domains/collaboration/InboxRow.tsx': 1,
  'domains/collaboration/NotificationsPage.tsx': 2,
  'domains/collaboration/SharePage.tsx': 3,
  'domains/collaboration/WeatherAlerts.tsx': 2,
  'domains/governance/CommitteesPage.tsx': 5,
  'domains/governance/MeetingPage.tsx': 5,
  'domains/identity/LoginPage.tsx': 3,
  'domains/identity/OrganisationChoicePage.tsx': 1,
  'domains/organisation/AiSettingsPanel.tsx': 3,
  'domains/organisation/BodiesPanel.tsx': 1,
  'domains/organisation/CompliancePanel.tsx': 6,
  'domains/organisation/CrewPage.tsx': 4,
  'domains/organisation/DiscussionsPanel.tsx': 1,
  'domains/organisation/ExpertsPanel.tsx': 7,
  'domains/organisation/HandoverDialog.tsx': 1,
  'domains/organisation/HostingPanel.tsx': 1,
  'domains/organisation/InstallationCards.tsx': 2,
  'domains/organisation/MailboxPanel.tsx': 2,
  'domains/organisation/ModulesPanel.tsx': 2,
  'domains/organisation/PlanningSettings.tsx': 2,
  'domains/organisation/PrivacyPanel.tsx': 1,
  'domains/organisation/RatesPanel.tsx': 2,
  'domains/organisation/RoiSettingsPanel.tsx': 1,
  'domains/organisation/SetupCards.tsx': 8,
  'domains/organisation/SetupLists.tsx': 5,
  'domains/organisation/SsoGroups.tsx': 1,
  'domains/organisation/SsoPanel.tsx': 3,
  'domains/organisation/TrialDataCard.tsx': 1,
  'domains/planning/BoardPage.tsx': 6,
  'domains/planning/ExportMenu.tsx': 1,
  'domains/planning/ImportPage.tsx': 3,
  'domains/planning/LotsPage.tsx': 5,
  'domains/planning/PlanningPage.tsx': 1,
  'domains/planning/ScrumTimeline.tsx': 2,
  'domains/platform/ConsoleAntivirus.tsx': 1,
  'domains/platform/ConsoleOperations.tsx': 1,
  'domains/platform/ConsoleSupervision.tsx': 2,
  'domains/platform/PlatformPage.tsx': 3,
  'domains/portfolio/DashboardCustomize.tsx': 2,
  'domains/portfolio/DashboardPage.tsx': 4,
  'domains/portfolio/MapPage.tsx': 1,
  'domains/portfolio/MyWeek.tsx': 3,
  'domains/portfolio/PlanPage.tsx': 1,
  'domains/portfolio/PortfolioPage.tsx': 1,
  'domains/portfolio/PortfolioRisks.tsx': 1,
  'domains/portfolio/SitesView.tsx': 2,
  'domains/portfolio/ViewsBar.tsx': 3,
  'domains/projects/BudgetAp.tsx': 2,
  'domains/projects/BudgetImport.tsx': 3,
  'domains/projects/BudgetPanel.tsx': 6,
  'domains/projects/ComplianceBlock.tsx': 1,
  'domains/projects/CrewPanel.tsx': 3,
  'domains/projects/DependenciesPanel.tsx': 3,
  'domains/projects/FilesPanel.tsx': 3,
  'domains/projects/FundingTab.tsx': 1,
  'domains/projects/IncrementContent.tsx': 6,
  'domains/projects/IncrementReview.tsx': 3,
  'domains/projects/IncrementsTab.tsx': 1,
  'domains/projects/InstancesPanel.tsx': 4,
  'domains/projects/MyTasksPanel.tsx': 1,
  'domains/projects/NewProjectPage.tsx': 2,
  'domains/projects/ProjectScoring.tsx': 1,
  'domains/projects/ProjectSheetButton.tsx': 1,
  'domains/projects/ProjectSites.tsx': 1,
  'domains/projects/ScaleTeamPanel.tsx': 2,
  'domains/projects/SponsorControl.tsx': 1,
  'domains/projects/TrashPanel.tsx': 1,
  'domains/projects/useProject.ts': 3,
  'domains/requests/LineupPage.tsx': 3,
  'domains/requests/RequestFeed.tsx': 1,
  'domains/resources/AbsenceImport.tsx': 4,
  'domains/resources/ApprovalsPage.tsx': 1,
  'domains/resources/PeopleWeeks.tsx': 1,
  'domains/resources/TeamsPage.tsx': 2,
  'gantt/usePlan.ts': 3,
  'lib/useFavorite.ts': 1,
  'pro/CapacitySplitPanel.tsx': 1,
  'pro/CodeLinkPanel.tsx': 2,
  'pro/DeputyPicker.tsx': 1,
  'pro/FeatureDependenciesPanel.tsx': 2,
  'pro/GroupMembershipPanel.tsx': 1,
  'pro/GroupPanorama.tsx': 1,
  'pro/GroupsPlatformPanel.tsx': 1,
  'pro/JiraPanel.tsx': 2,
  'pro/ScheduledReportsPanel.tsx': 2,
  'pro/ScimPanel.tsx': 1,
  'pro/SkillsPage.tsx': 4,
  'pro/TaskJira.tsx': 1,
  'pro/WebhooksPanel.tsx': 1,
  'start.tsx': 1,
}
