import { useQueryClient } from '@tanstack/react-query'
import { Suspense, useEffect, type CSSProperties } from 'react'
import { Toaster } from 'sonner'

import { ApiError, whenUnauthenticated } from './api'
import { AccessDenied } from './components/AccessDenied'
import { RateLimited } from './components/RateLimited'
import { moduleDenial, pageDenial } from './lib/pageGuard'
import { pro } from './lib/extensions'
import { useHidden } from './lib/modules'
import { clearRecents, setRecentsOwner } from './lib/places'

import { Shell } from './components/Shell'
import { DocumentViewerHost } from './components/DocumentLink'
import { usePreferences } from './lib/preferences'
import { useRoute } from './lib/router'
import { useMobile } from './lib/breakpoint'
import { useMe } from './lib/session'
import { LoginPage } from './domains/identity/LoginPage'
import { rememberRequested } from './lib/deepLink'
import { OrganisationChoicePage } from './domains/identity/OrganisationChoicePage'
import { SecondFactorEnrollGate } from './components/SecondFactorCard'
import { needsOrganisationChoice } from './lib/organisationChoice'
import { tr } from './lib/i18n'
import { finDemarrage } from './lib/demarrage'
import { page } from './lib/lazyPage'

// Écrans chargés à la demande (A3.5) : un morceau par écran, téléchargé à sa première ouverture
const CrewPage = page(() => import('./domains/organisation/CrewPage'), 'CrewPage')
const TeamPage = page(() => import('./domains/resources/TeamsPage'), 'TeamPage')
const TeamsPage = page(() => import('./domains/resources/TeamsPage'), 'TeamsPage')
const ApprovalsPage = page(() => import('./domains/resources/ApprovalsPage'), 'ApprovalsPage')
const CommitteesPage = page(() => import('./domains/governance/CommitteesPage'), 'CommitteesPage')
const DesignSystemPage = page(() => import('./domains/platform/DesignSystemPage'), 'DesignSystemPage')
const ExternalHome = page(() => import('./domains/collaboration/ExternalHome'), 'ExternalHome')
const FeedbackPage = page(() => import('./domains/collaboration/FeedbackPage'), 'FeedbackPage')
const ImportPage = page(() => import('./domains/planning/ImportPage'), 'ImportPage')
const NewProjectPage = page(() => import('./domains/projects/NewProjectPage'), 'NewProjectPage')
const PeakPage = page(() => import('./domains/arbitrage/PeakPage'), 'PeakPage')
const WorkshopPage = page(() => import('./domains/arbitrage/WorkshopPage'), 'WorkshopPage')
const DecisionsPage = page(() => import('./domains/governance/DecisionsPage'), 'DecisionsPage')
const PlanPage = page(() => import('./domains/portfolio/PlanPage'), 'PlanPage')
const LotsPage = page(() => import('./domains/planning/LotsPage'), 'LotsPage')
const BoardPage = page(() => import('./domains/planning/BoardPage'), 'BoardPage')
const MeetingPage = page(() => import('./domains/governance/MeetingPage'), 'MeetingPage')
const AgilePage = page(() => import('./domains/agile/AgilePage'), 'AgilePage')
const NotificationsPage = page(() => import('./domains/collaboration/NotificationsPage'), 'NotificationsPage')
const ExchangesPage = page(() => import('./domains/collaboration/ExchangesPage'), 'ExchangesPage')
const MapPage = page(() => import('./domains/portfolio/MapPage'), 'MapPage')
const LineupPage = page(() => import('./domains/requests/LineupPage'), 'LineupPage')
const RequestPage = page(() => import('./domains/requests/LineupPage'), 'RequestPage')
const DashboardPage = page(() => import('./domains/portfolio/DashboardPage'), 'DashboardPage')
const PerimeterPage = page(() => import('./domains/portfolio/PerimeterPage'), 'PerimeterPage')
const PlanOrTimeline = page(() => import('./domains/planning/PlanningPage'), 'PlanOrTimeline')
const PlanningPage = page(() => import('./domains/planning/PlanningPage'), 'PlanningPage')
const PortfolioPage = page(() => import('./domains/portfolio/PortfolioPage'), 'PortfolioPage')
const ProjectPage = page(() => import('./domains/projects/ProjectPage'), 'ProjectPage')
const SharePage = page(() => import('./domains/collaboration/SharePage'), 'SharePage')
const HelpPage = page(() => import('./domains/platform/HelpPage'), 'HelpPage')
const PlatformPage = page(() => import('./domains/platform/PlatformPage'), 'PlatformPage')
const QualityPage = page(() => import('./domains/projects/QualityPage'), 'QualityPage')
const SetupPage = page(() => import('./domains/organisation/SetupPage'), 'SetupPage')
const ProcurementPage = page(() => import('./domains/budget/ProcurementPage'), 'ProcurementPage')
const AgendaPage = page(() => import('./domains/governance/AgendaPage'), 'AgendaPage')
const ConsentPage = page(() => import('./domains/identity/ConsentPage'), 'ConsentPage')
const MySessionsPage = page(() => import('./domains/organisation/SecurityPanel'), 'MySessionsPage')

export function App() {
  const route = useRoute()
  const { theme } = usePreferences()
  // Téléphone et tablette (lot DC, S4) : notifications brèves en haut, au centre, hors de la barre du bas
  const mobile = useMobile()
  const me = useMe()
  const hidden = useHidden(me.data)
  const qc = useQueryClient()

  // Session expirée pendant l'usage : retour à la page de connexion, récents oubliés (1.0.9)
  useEffect(
    () =>
      whenUnauthenticated(() => {
        clearRecents()
        setRecentsOwner(null)
        qc.setQueryData(['me'], null)
      }),
    [qc],
  )

  // L'application a de quoi s'afficher (session connue, ou partage externe) : l'écran de démarrage s'efface
  const pret = !me.isPending || route.page === 'share'
  useEffect(() => {
    if (pret) finDemarrage()
  }, [pret])

  const toaster = (
    <>
    <Toaster
      theme={theme}
      position={mobile ? 'top-center' : 'bottom-right'}
      // Une fenêtre ouverte coupe les clics hors d'elle : « Annuler » doit rester cliquable
      // (recette des méthodes du 31 octobre : suppression depuis une fiche)
      // Couleurs par les variables de la bibliothèque : l'erreur (`richColors`) prend le fond et le
      // filet de danger de l'avis d'erreur (0.7.2, lot 4)
      style={
        {
          pointerEvents: 'auto',
          '--normal-bg': 'var(--sl-surface)',
          '--normal-text': 'var(--sl-ink)',
          '--normal-border': 'var(--sl-line)',
          '--error-bg': 'var(--sl-danger-soft)',
          '--error-text': 'var(--sl-ink)',
          '--error-border': 'var(--sl-danger)',
          '--border-radius': 'var(--sl-radius-sm)',
          fontFamily: 'var(--sl-font-body)',
        } as CSSProperties
      }
      // Au téléphone, sous la barre du haut (retour et titre restent visibles), deux à la fois
      mobileOffset={{ top: 'calc(var(--sl-bar-h-phone) + 8px)' }}
      visibleToasts={mobile ? 2 : 3}
      toastOptions={{
        classNames: { error: 'sl-toast-error', closeButton: 'sl-toast-close' },
        closeButtonAriaLabel: tr('Fermer la notification'),
      }}
    />
    <p id="sl-alerte" role="alert" className="sr-only" />
    </>
  )

  // Partage externe : accessible sans compte, même si une session est ouverte
  if (route.page === 'share' && route.id)
    return (
      <>
        <Suspense fallback={<p className="p-8 text-muted">{tr('Chargement…')}</p>}>
          <SharePage token={route.id} />
        </Suspense>
        {/* Hors de la coque : l'aperçu d'image de l'application installée y est monté à part (panel de la 0.8.5) */}
        <DocumentViewerHost />
        {toaster}
      </>
    )

  if (me.isPending) return <p className="p-8 text-muted">{tr('Chargement…')}</p>
  // Trop de demandes (429, rc.25) : un délai à attendre, distinct de l'écran de panne
  if (me.error instanceof ApiError && me.error.status === 429)
    return <RateLimited seconds={me.error.retryAfter} onRetry={() => void me.refetch()} />
  if (me.isError)
    return (
      <main className="mx-auto flex min-h-screen max-w-md flex-col items-center justify-center gap-3 p-8 text-center">
        <h1 className="m-0 text-[length:var(--sl-page-title)] font-display-style">{navigator.onLine ? tr('Setlines ne répond pas') : tr('Pas de réseau')}</h1>
        <p className="m-0 text-muted">
          {navigator.onLine
            ? tr('Le serveur est momentanément indisponible. Réessayez dans un instant.')
            : tr('Setlines a besoin d’une connexion pour afficher vos projets : rien n’est gardé sur l’appareil, pour que vos données restent protégées.')}
        </p>
        <button type="button" className="rounded-ui-sm bg-accent px-4 py-2 font-semibold text-accent-ink" onClick={() => window.location.reload()}>{tr('Réessayer')}</button>
      </main>
    )
  if (!me.data) {
    // Adresse ouverte sans session : retrouvée après la connexion (D16)
    rememberRequested()
    return (
      <>
        <LoginPage />
        {toaster}
      </>
    )
  }

  // Plusieurs organisations, arrivée par le lien de connexion : le choix avant toute donnée
  if (needsOrganisationChoice(me.data))
    return (
      <>
        <OrganisationChoicePage me={me.data} />
        {toaster}
      </>
    )

  // Double facteur exigé de toute l'organisation et pas encore posé (0.2.6) : rien d'autre avant
  if (me.data.second_factor_enroll_due)
    return (
      <>
        <SecondFactorEnrollGate organisation={me.data.tenant} />
        {toaster}
      </>
    )

  // Autoriser une application (OAuth, 0.3.3) : écran seul, sans menu, ouvert par un assistant
  if (route.page === 'authorize')
    return (
      <>
        <Suspense fallback={<p className="p-8 text-muted">{tr('Chargement…')}</p>}>
          <ConsentPage />
        </Suspense>
        {toaster}
      </>
    )

  // Page réservée : un refus explicite, jamais une page vide ni un retour silencieux à l'accueil
  const denial = pageDenial(route.page, me.data)
  // Module masqué ouvert par son adresse (#327) : l'écran ne s'ouvre pas, et dit pourquoi
  const off = moduleDenial(route.page, route.id, hidden, me.data)

  return (
    <>
      <Shell route={route}>
        <Suspense fallback={<p className="p-8 text-muted">{tr('Chargement…')}</p>}>
        {denial ? (
          <AccessDenied message={denial} />
        ) : off ? (
          <AccessDenied {...off} />
        ) : route.page === 'project' && route.id ? (
          <ProjectPage key={route.id} id={route.id} />
        ) : route.page === 'project-plan' && route.id ? (
          <PlanOrTimeline key={route.id} id={route.id} />
        ) : route.page === 'meeting' && route.id ? (
          <MeetingPage key={route.id} id={route.id} />
        ) : route.page === 'notifications' ? (
          <NotificationsPage />
        ) : route.page === 'exchanges' ? (
          <ExchangesPage />
        ) : route.page === 'project-agile' && route.id ? (
          <AgilePage key={route.id} id={route.id} />
        ) : route.page === 'project-lots' && route.id ? (
          <LotsPage key={route.id} id={route.id} />
        ) : route.page === 'project-board' && route.id ? (
          <BoardPage key={route.id} id={route.id} />
        ) : route.page === 'planning' ? (
          <PlanningPage />
        ) : route.page === 'agenda' ? (
          <AgendaPage />
        ) : route.page === 'plan' && me.data.is_member ? (
          <PlanPage />
        ) : route.page === 'map' && me.data.is_member ? (
          <MapPage />
        ) : route.page === 'lineup' && me.data.is_member ? (
          <LineupPage />
        ) : route.page === 'request' && route.id && me.data.is_member ? (
          <RequestPage key={route.id} id={route.id} />
        ) : route.page === 'dashboard' ? (
          <DashboardPage />
        ) : route.page === 'perimeter' && me.data.is_member ? (
          <PerimeterPage />
        ) : route.page === 'peak' ? (
          <PeakPage />
        ) : route.page === 'workshop' ? (
          <WorkshopPage />
        ) : route.page === 'decisions' ? (
          <DecisionsPage />
        ) : route.page === 'new' ? (
          <NewProjectPage />
        ) : route.page === 'import' ? (
          <ImportPage />
        ) : route.page === 'committees' && me.data.is_member ? (
          <CommitteesPage />
        ) : route.page === 'teams' && me.data.is_member ? (
          <TeamsPage />
        ) : route.page === 'team' && route.id && me.data.is_member ? (
          <TeamPage key={route.id} id={route.id} />
        ) : route.page === 'skills' && me.data.is_member && pro.SkillsPage ? (
          <pro.SkillsPage />
        ) : route.page === 'approvals' && me.data.is_member ? (
          <ApprovalsPage />
        ) : route.page === 'crew' ? (
          <CrewPage />
        ) : route.page === 'feedback' ? (
          <FeedbackPage />
        ) : route.page === 'design' ? (
          <DesignSystemPage />
        ) : route.page === 'procurement' && me.data.is_member ? (
          <ProcurementPage />
        ) : route.page === 'platform' && me.data.platform_admin ? (
          <PlatformPage />
        ) : route.page === 'sessions' ? (
          <MySessionsPage />
        ) : route.page === 'help' ? (
          <HelpPage />
        ) : route.page === 'quality' && me.data.is_member ? (
          <QualityPage />
        ) : route.page === 'setup' && me.data.is_admin ? (
          <SetupPage />
        ) : me.data.is_member ? (
          <PortfolioPage />
        ) : (
          <ExternalHome />
        )}
        </Suspense>
      </Shell>
      {toaster}
    </>
  )
}
