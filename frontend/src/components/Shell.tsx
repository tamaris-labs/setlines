import { leavesMenu } from '../lib/menuSheet'
import { useHashTarget } from '../lib/hashTarget'
import { helpHref } from '../lib/helpLink'
import { useQueryClient } from '@tanstack/react-query'
import { lazy, Suspense, useEffect, useRef, useState, type ReactNode } from 'react'

import { api } from '../api'
import { accountLabel, roleLabel } from '../lib/access'

import { cn } from '../lib/cn'
import { usePreferences } from '../lib/preferences'
import { useInstall } from '../lib/pwa'
import { useNewVersion } from '../lib/newVersion'
import { fullLabel, navFor } from '../lib/nav'
import { useMobile } from '../lib/breakpoint'
import { useKeyboardInset } from '../lib/keyboard'
import { useOnline } from '../lib/online'
import { useScrollHiddenBars } from '../lib/scrollBars'
import { IconBell, IconChevronLeft, IconSearch } from '@tabler/icons-react'
import { designSystemShown, hashParam, isWide, parentOf, routes, type Page, type Parent, type Route } from '../lib/router'
import { bareArrival, startHash, takeRequested } from '../lib/deepLink'
import { switchSession, useMe } from '../lib/session'
import { useQuery } from '@tanstack/react-query'
import { notificationsQuery } from '../domains/collaboration/notificationsQuery'
import { AssistantPanel, Spark } from './AssistantPanel'
import { Places, ProjectNav, projectLocation, useHashTick, useHasAp } from './SideNav'
import { BackLink } from './ui/BackLink'
import { BottomSheet } from './ui/Sheet'
import { rememberRecent, type ProjectView } from '../lib/places'
import { TabIcon } from '../lib/navIcons'
import { useBackCloses } from '../lib/sheetHistory'
import { SectionSelect } from './ui/SectionSelect'
import { ConfirmHost } from './ui/confirm'
import { DocumentViewerHost } from './DocumentLink'
import { LaunchHost } from './LaunchDialog'
import { MobileBarSlot, ParentSlot, ScreenBarSlot } from './ui/PageTitle'
import { QuickCreate, isCreateShortcut, isPlainKey } from './QuickCreate'
import { QuickCreateFab } from './QuickCreateFallback'
import { FeedbackDialog } from './FeedbackDialog'
import { Logo } from './Logo'
import { BottomBar, Bell, Bubble, FittedTitle, MobileHeading, NavGroup } from './ShellParts'
import { EntityIcon } from './Marks'
import { CodeMark } from './ui/CodeMark'
import { SessionTimeout } from './SessionTimeout'
import { Tour } from './Tour'
import { Badge, Count, Kbd } from './ui/Badge'
import { Button } from './ui/Button'
import { toast } from './ui/toast'
import { Menu, MenuContent, MenuItem, MenuLabel, MenuRadio, MenuSeparator, MenuTrigger } from './ui/Menu'
import { DEMO_MODES, demoPreset, presetOf, setDemoPreset, smallTeam, useHidden, type DemoMode } from '../lib/modules'
import { TRIAL_URL } from '../lib/demoEntry'
import { LANGS, type Lang, chooseLang, lang, locale, tr } from '../lib/i18n'
import { MaintenanceBanner } from './MaintenanceBanner'
import { pro } from '../lib/extensions'
import { PRODUIT } from '../lib/produit'
import { AssistedBanner } from './AssistedAccess'
import { InvitationsBanner } from './InvitationsBanner'

const CommandPalette = lazy(() => import('./CommandPalette').then((m) => ({ default: m.CommandPalette })))
const CalendarSync = lazy(() => import('./CalendarSync').then((m) => ({ default: m.CalendarSync })))

/** Vrai dès que `open` l'a été une fois : le composant reste monté ensuite (fermeture animée) */
function useEver(open: boolean) {
  const [ever, setEver] = useState(open)
  if (open && !ever) setEver(true)
  return ever
}

/** Coquille de l'application : navigation, palette Ctrl+K, retours et préférences. */
/** Écrans que App.tsx réserve aux membres ; une personne externe y voit son accueil */
const MEMBER_ONLY = new Set(['plan', 'map', 'lineup', 'committees', 'teams', 'procurement', 'quality', 'portfolio'])

/** P10 (0.1.20) : l'adresse nue du chargement n'a valu arrivée qu'une fois */
let bareHandled = false

export function Shell({ route, children }: { route: Route; children: ReactNode }) {
  // La fiche projet se rattache au portefeuille dans la navigation
  const active =
    route.page === 'project' ? 'portfolio' : route.page === 'project-plan' || route.page === 'project-board' || route.page === 'project-agile' || route.page === 'project-lots' ? 'planning' : route.page === 'request' ? 'lineup' : route.page === 'meeting' ? 'portfolio' : route.page
  const prefs = usePreferences()
  const [paletteOpen, setPaletteOpen] = useState(false)
  const paletteEver = useEver(paletteOpen)
  const [createOpen, setCreateOpen] = useState(false)
  // Menu latéral repliable (retour du 30 octobre) : choix mémorisé dans ce navigateur
  const [collapsed, setCollapsed] = useState(() => {
    try {
      return localStorage.getItem('setline-nav-collapsed') === '1'
    } catch {
      return false
    }
  })
  const toggleNav = () =>
    setCollapsed((c) => {
      try {
        localStorage.setItem('setline-nav-collapsed', c ? '0' : '1')
      } catch {
        /* navigation privée : le choix vaut pour la session */
      }
      return !c
    })
  const [feedbackOpen, setFeedbackOpen] = useState(false)
  const [barSlot, setBarSlot] = useState<HTMLDivElement | null>(null)
  // Parent donné par l'écran quand la route ne le dit pas (une séance : son projet, 0.7.2)
  const [givenParent, setGivenParent] = useState<Parent | null>(null)
  const [mobileSlot, setMobileSlot] = useState<HTMLDivElement | null>(null)
  useNewVersion()
  // Sur téléphone et tablette, la navigation complète s'ouvre en feuille depuis « Plus »
  const [menuOpen, setMenuOpen] = useState(false)
  useEffect(() => setMenuOpen(false), [route.page, route.id])
  // Toute nouvelle adresse la referme aussi (même écran, autre vue ou filtre)
  useEffect(() => {
    const close = () => setMenuOpen(false)
    window.addEventListener('hashchange', close)
    return () => window.removeEventListener('hashchange', close)
  }, [])
  const navRef = useRef<HTMLElement>(null)
  const menuButton = useRef<HTMLButtonElement>(null)
  // Feuille du bas (lot DC, S6) : focus dedans, Échap pour fermer et retour au bouton « Plus » ;
  // la page derrière ne défile pas et garde sa position
  useEffect(() => {
    if (!menuOpen) return
    const previous = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    // Premier élément réellement affiché (le logo et la recherche sont masqués dans le volet)
    Array.from(navRef.current?.querySelectorAll<HTMLElement>('a[href], button') ?? []).find((el) => el.offsetParent !== null)?.focus()
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== 'Escape') return
      setMenuOpen(false)
      menuButton.current?.focus()
    }
    window.addEventListener('keydown', onKey)
    return () => {
      document.body.style.overflow = previous
      window.removeEventListener('keydown', onKey)
    }
  }, [menuOpen])
  const me = useMe().data
  // Style proposé par l'organisation (0.1.2) : il vaut pour qui n'a pas choisi le sien
  const { setOrgStyle } = prefs
  const proposedStyle = me?.proposed_style ?? null
  useEffect(() => setOrgStyle(proposedStyle), [proposedStyle, setOrgStyle])
  const pwa = useInstall()
  const qc = useQueryClient()
  const notifications = useQuery({ ...notificationsQuery, enabled: Boolean(me) })
  const unread = notifications.data?.unread ?? 0
  const mobile = useMobile()
  // Champ visible au-dessus du clavier, pour toute l'application (0.7.3)
  useKeyboardInset(mobile)
  const online = useOnline()
  // Pastille de l'icône de l'application installée (lot DC, P3.2), au téléphone et sur tablette
  useEffect(() => {
    if (!mobile) return
    const n = navigator as Navigator & { setAppBadge?: (count?: number) => Promise<void>; clearAppBadge?: () => Promise<void> }
    if (unread > 0) n.setAppBadge?.(unread).catch(() => undefined)
    else n.clearAppBadge?.().catch(() => undefined)
  }, [unread, mobile])
  const hidden = useHidden(me)
  // Petite équipe en démonstration (1.1.1) : menu réduit
  const nav = me ? navFor(me, hidden, smallTeam(me)) : null
  // Dans un projet, la barre latérale devient la sienne (lot CC) ; ailleurs, la navigation globale
  const projectId = route.id && route.page.startsWith('project') ? route.id : undefined
  const project = useQuery({ queryKey: ['project', projectId], queryFn: () => api.project.get(projectId!), enabled: Boolean(projectId && me) })
  // Fiche d'équipe : son nom dans la barre du haut et l'onglet (audit 0.1.9), même requête que la page
  const teamId = route.page === 'team' ? route.id : undefined
  const team = useQuery({ queryKey: ['team', teamId], queryFn: () => api.teams.get(teamId!), enabled: Boolean(teamId && me) })
  // Écrans globaux visités : dans les récents (les écrans d'un projet s'y inscrivent eux-mêmes)
  useEffect(() => {
    // Seulement les écrans que la personne a dans sa navigation : un écran refusé (console de
    // la plateforme depuis une démonstration, retour du 30 octobre) n'apparaît jamais
    const r = routes.find((x) => x.id === route.page)
    const allowed = nav ? [...nav.main, ...nav.explore, ...nav.admin].some((i) => i.id === route.page) || route.page === 'help' : false
    if (!projectId && r && !route.id && allowed) rememberRecent({ key: r.id, href: r.path, label: r.label })
  }, [route.page, route.id, projectId, nav])
  const pathOf = (page: Page) => routes.find((r) => r.id === page)?.path ?? '#/'
  const home = nav ? pathOf(nav.home) : '#/'
  // Barre du haut au téléphone : le titre de l'écran (la navigation est dans la barre du bas)
  const navItem = nav ? [...nav.main, ...nav.explore, ...nav.admin].find((i) => i.id === route.page) : undefined
  // Retour depuis un projet au téléphone : son parent (programme), sinon la liste des projets
  const parent = project.data?.breadcrumb.at(-1)
  useHashTick()
  // Message, action, décision ou arbitrage désigné par l'adresse : mis en évidence (lot SJ)
  useHashTarget()
  const [placeOpen, setPlaceOpen] = useState(false)
  const [syncOpen, setSyncOpen] = useState(false)
  const syncEver = useEver(syncOpen)
  useEffect(() => {
    const close = () => setPlaceOpen(false)
    window.addEventListener('hashchange', close)
    return () => window.removeEventListener('hashchange', close)
  }, [])
  // Au téléphone, les barres laissent l'écran au contenu en défilement (rc.8) ; jamais quand un
  // menu ou une feuille de navigation est ouvert
  const scrolledAway = useScrollHiddenBars(mobile) && !placeOpen && !menuOpen
  const hasAp = useHasAp(projectId)
  const location = project.data && projectId ? projectLocation(project.data, route, hidden, me?.sector === 'public', Boolean(me?.is_member), hasAp) : null
  const unreadExchanges = Boolean(location?.tabs.some((t) => t.id === 'echanges' && t.count))
  // Le geste retour ferme la feuille « Aller à » (0.3.2, PR 4, décision du propriétaire)
  const followPlace = useBackCloses(placeOpen, () => setPlaceOpen(false))
  // Retour depuis l'aide ou « À traiter » : l'écran précédent s'il existe dans l'historique de
  // l'onglet, l'accueil sinon (arrivée directe par un lien)
  const backToPrevious = (e: { preventDefault: () => void }) => {
    e.preventDefault()
    if (window.history.length > 1) window.history.back()
    else window.location.hash = home
  }
  const upHref = parent ? `#/projets/${parent.id}` : '#/'
  const upLabel = parent ? tr('Retour à {name}', { name: parent.name }) : tr('Retour aux projets')
  // Écrans réservés aux membres (App.tsx) : une personne externe y retrouve « Vos projets », et la
  // barre du téléphone le dit au lieu du nom de l'adresse demandée (N26, A10 : « Comités »)
  const externalHome = me?.is_member === false && MEMBER_ONLY.has(route.page)
  // Écran de détail hors projet (demande, équipe, séance…) : son parent, déduit de la route
  const detailParent = !projectId && !externalHome ? givenParent ?? parentOf(route) : null
  const screenTitle = projectId
    ? tr('Projets')
    : externalHome
    ? tr('Vos projets')
    : route.page === 'team'
      ? team.data?.name ?? tr('Équipes')
      : route.page === 'notifications'
      ? tr('Notifications')
      : route.page === 'exchanges'
        ? tr('Mes échanges')
        : navItem
        ? fullLabel(navItem)
        : routes.find((r) => r.id === route.page)?.label ?? 'setlines'
  // Titre de l'onglet (audit U04, critère WCAG 2.4.2) : l'écran, et le projet dans un projet ;
  // « Notifications » partout, au bureau comme au téléphone (audit 0.1.18, P28)
  const tabTitle = projectId
    ? project.data
      ? `${location?.title ?? tr('Projet')} · ${project.data.name}`
      : tr('Projet')
    : route.page === 'notifications'
      ? tr('Notifications')
      : route.page === 'meeting'
        ? tr('Séance')
        : route.page === 'request'
          ? tr('Demande')
          : screenTitle === 'setlines'
            ? ''
            : screenTitle
  useEffect(() => {
    // « Setlines Démo » ou « Setlines Essai » selon l'instance (instance-libelle.sh)
    const app = document.querySelector<HTMLMetaElement>('meta[name="application-name"]')?.content || PRODUIT
    document.title = tabTitle ? tr('{tabTitle} · {app}', { tabTitle, app }) : app
  }, [tabTitle])
  // Après la connexion (« #/?accueil »), chacun arrive sur son écran : la carte pour la
  // direction, Mon travail pour un contributeur… (arbitrage A5)
  useEffect(() => {
    // La page demandée avant la connexion passe d'abord (lien profond, D16)
    // P10 (0.1.20) : l'adresse nue au chargement (« / », « #/ ») vaut une arrivée, une seule fois
    if (!nav) return
    const bare = !bareHandled && bareArrival(startHash) && bareArrival(window.location.hash)
    bareHandled = true
    if (route.page === 'portfolio' && (bare || hashParam('accueil') !== null)) window.location.replace(takeRequested() ?? home)
  }, [nav, route.page, home])
  // Autre organisation : nouvelle session ; rien de l'organisation quittée ne reste à l'écran
  const changeOrganisation = async (id: string, name: string) => {
    try {
      const next = await api.auth.switchOrganisation(id)
      switchSession(qc, next)
      window.location.hash = '#/?accueil'
      toast.success(tr('Vous êtes dans {name}', { name }))
    } catch (e) {
      toast.error((e as Error).message)
    }
  }
  const signOut = async () => {
    await api.auth.logout().catch(() => undefined)
    // L'adresse d'abord : la page quittée n'est pas retenue pour la prochaine connexion (D16)
    window.location.hash = '#/'
    switchSession(qc, null)
  }

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault()
        setPaletteOpen((o) => !o)
      } else if (e.key === '[' && isPlainKey(e, true)) {
        e.preventDefault()
        toggleNav()
      } else if (isCreateShortcut(e) && me?.is_member) {
        e.preventDefault()
        setCreateOpen(true)
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [me?.is_member])
  // « + » de saisie rapide (0.4.1, QuickCreateFallback et « … » des écrans) : même création que la touche C
  useEffect(() => {
    const onCreate = () => setCreateOpen(true)
    window.addEventListener('setline:create', onCreate)
    return () => window.removeEventListener('setline:create', onCreate)
  }, [])

  return (
    <div className="flex min-h-screen flex-col lg:flex-row">
      {/* Premier arrêt du clavier (étude gestion de projet, G4) : passer menu et barre d'outils.
          Un bouton plutôt qu'un lien : l'ancre « #contenu » changerait d'écran (routage par ancre). */}
      <button
        type="button"
        onClick={() => document.getElementById('contenu')?.focus()}
        className="sr-only z-[70] rounded-ui bg-surface px-4 py-2 font-semibold text-ink shadow-pop focus:not-sr-only focus:fixed focus:left-4 focus:top-4"
      >{tr('Aller au contenu')}</button>
      {/* Téléphone et tablette (moins de 1024 px, lot DC) : barre du haut réduite au logo et au
          titre de l'écran, navigation dans la barre du bas ; au-delà, barre latérale. */}
      <header data-in-project={projectId ? 'true' : undefined} className={cn('sticky top-0 z-50 flex h-bar-phone w-full items-center gap-2 border-b border-line bg-bg/95 px-4 backdrop-blur transition-transform duration-200 ease-out motion-reduce:transition-none lg:hidden print:hidden', scrolledAway && '-translate-y-full')}>
        {projectId ? (
          // Dans un projet (rc.8, retour du 31 octobre) : comme une application mobile, la barre
          // dit où l'on est — la vue en titre, le projet dessous — et le titre ouvre la même
          // navigation que la barre latérale de l'ordinateur ; plus de rangées d'onglets
          <>
            <a
              href={upHref}
              aria-label={upLabel}
              className="-ml-2 flex size-[var(--sl-target-min)] shrink-0 items-center justify-center rounded-ui-sm text-muted no-underline hover:bg-sunken hover:text-ink"
            >
              <IconChevronLeft size={22} stroke={1.75} aria-hidden="true" />
            </a>
            {/* Un seul titre de niveau 1 par écran : celui-ci au téléphone, celui de l'en-tête du
                projet sur ordinateur (le parcours de démarrage attend le premier titre visible).
                Sur une ligne (0.3.2, PR 4) : la section et la vue sont dans le sélecteur dessous */}
            <MobileHeading as={mobile ? 'h1' : 'div'}>
              <span className="flex min-w-0 items-center gap-1.5 px-1">
                <EntityIcon name={project.data?.icon} className="shrink-0" />
                {/* Code devant le nom (1.2.0, codes courts) : c'est le nom qui se tronque */}
                <CodeMark code={project.data?.code} />
                <span className="min-w-0 truncate font-semibold text-ink" title={project.data?.name}>{project.data?.name ?? tr('Projet')}</span>
              </span>
            </MobileHeading>
          </>
        ) : (
          <>
            {/* Aide et À traiter s'ouvrent depuis la barre (retour du 13 novembre) : une flèche ramène
                à l'écran d'où l'on vient, et le même bouton, touché une seconde fois, aussi */}
            {detailParent ? (
              // Écran de détail (0.7.2, option A) : la barre dit où mène la flèche, « ‹ Demandes » ;
              // le titre entier est dans la page
              <BackLink className="-ml-2 flex-1" parent={detailParent} />
            ) : route.page === 'help' || route.page === 'notifications' ? (
              <a href={home} onClick={backToPrevious} data-mobile-back aria-label={tr('Revenir à l’écran précédent')} className="-ml-2 flex size-[var(--sl-target-min)] shrink-0 items-center justify-center rounded-ui-sm text-muted no-underline hover:bg-sunken hover:text-ink">
                <IconChevronLeft size={22} stroke={1.75} aria-hidden="true" />
              </a>
            ) : (
              <a href={home} aria-label={tr('Accueil')} className="sl-bar-logo flex shrink-0 items-center text-brand no-underline">
                <Logo size={22} />
              </a>
            )}
            {!detailParent && <FittedTitle text={screenTitle} />}
          </>
        )}
        {/* Actions de l'écran : au téléphone, sur la ligne du titre (maquette Registre) */}
        <div ref={setMobileSlot} className="sl-mobile-slot flex shrink-0 items-center empty:hidden" />
        {/* Aide de l'écran (audit 0.1.10, N10) : le « ? » du titre n'existe pas au téléphone */}
        {(helpHref(route.page) || route.page === 'help') && (
          <a
            href={helpHref(route.page) ?? '#/aide'}
            data-mobile-help
            onClick={route.page === 'help' ? backToPrevious : undefined}
            aria-current={route.page === 'help' ? 'page' : undefined}
            aria-label={route.page === 'help' ? tr('Fermer l’aide, revenir à l’écran précédent') : tr('Aide sur cet écran')}
            title={route.page === 'help' ? tr('Revenir à l’écran précédent') : tr('Aide sur cet écran')}
            className={cn('-mx-1 flex size-[var(--sl-target-min)] shrink-0 items-center justify-center rounded-ui-sm font-semibold no-underline hover:bg-sunken hover:text-ink print:hidden', route.page === 'help' ? 'text-accent' : 'text-muted')}
          >
            ?
          </a>
        )}
        {/* À traiter (retour du 12 novembre) : une cloche et son compte, plus un bouton du bas. Elle
            ne sert plus de retour (0.3.2, PR 4) : la flèche de gauche suffit, la cloche reste en place */}
        <a
          href="#/notifications"
          data-mobile-inbox
          aria-current={route.page === 'notifications' ? 'page' : undefined}
          aria-label={unread ? tr('Notifications, {badge} non lue{v}', { badge: unread, v: unread > 1 ? 's' : '' }) : tr('Notifications')}
          title={tr('Notifications')}
          className={cn('relative -mx-1 flex size-[var(--sl-target-min)] shrink-0 items-center justify-center rounded-ui-sm no-underline hover:bg-sunken hover:text-ink', route.page === 'notifications' ? 'text-accent' : 'text-muted')}
        >
          <IconBell size={22} stroke={1.8} aria-hidden="true" />
          {unread > 0 && (
            <Count aria-hidden="true" className="absolute top-0.5 right-0 leading-4">{unread}</Count>
          )}
        </a>
        {/* Recherche (0.1.7, D-32) : dans l'en-tête de chaque écran, plus dans la barre du bas */}
        <Button size="icon" variant="ghost" aria-label={tr('Rechercher')} data-mobile-search className="-mx-1 shrink-0" onClick={() => setPaletteOpen(true)}>
          <IconSearch size={22} stroke={1.8} aria-hidden="true" />
        </Button>
        {/* Assistant (lot DC, S3) : dans la barre du haut, plus en bouton flottant sur le contenu */}
        {/* Nommé (#311, DES-09) : l'étoile seule ne disait pas ce qu'elle ouvre ; le nom se replie
            (lu, non affiché) quand l'écran pose ses actions sur la ligne (0.1.7) */}
        <Button size="sm" variant="ghost" data-mobile-assistant className="sl-mobile-assistant min-h-[var(--sl-target-min)] min-w-[var(--sl-target-min)] shrink-0 justify-center gap-1 px-1.5 text-[length:var(--sl-text-min)]" onClick={() => window.dispatchEvent(new CustomEvent('setline:assistant', { detail: null }))}>
          <Spark />
          <span className="sl-mobile-assistant-label">{tr('Assistant')}</span>
        </Button>
      </header>

      {/* Sections d'un projet au téléphone (0.3.2, PR 4) : un sélecteur sous la barre ouvre la
          feuille « Aller à », sections et vues comprises ; le retour du téléphone la ferme */}
      {mobile && project.data && location && (
        <>
          <SectionSelect
            className="px-4"
            icon={<TabIcon id={location.active as ProjectView} />}
            section={location.active === 'travail' && location.subs ? location.subs.short : (location.tabs.find((t) => t.id === location.active)?.label ?? tr('Projet'))}
            view={location.viewName}
            mark={unreadExchanges ? <span aria-hidden="true" className="size-2 shrink-0 rounded-full bg-accent" /> : undefined}
            markLabel={unreadExchanges ? tr('Messages non lus dans Échanges') : undefined}
            open={placeOpen}
            onOpen={() => setPlaceOpen(true)}
          />
          <BottomSheet open={placeOpen} onClose={() => setPlaceOpen(false)} title={tr('Aller à')} fit flush>
            <div className="max-h-[var(--sl-sheet-large)] overflow-y-auto">
              <ProjectNav project={project.data} route={route} onNavigate={followPlace} sheet />
            </div>
          </BottomSheet>
        </>
      )}

      {/* Hors connexion (lot DC, § 3.4) : un bandeau clair plutôt que des erreurs successives */}
      {mobile && !online && (
        <p role="status" className="sticky top-bar-phone z-40 m-0 border-b border-swell/40 bg-swell/16 px-4 py-2 text-ink lg:hidden">{tr('Hors connexion. Ce que vous saisissez reste à l\'écran : enregistrez au retour du réseau. Rien n\'est gardé sur l\'appareil.')}</p>
      )}
      {menuOpen && <div aria-hidden="true" className="fixed inset-0 z-40 bg-overlay lg:hidden" onClick={() => setMenuOpen(false)} />}
      {collapsed && (
        <div className="sl-rail sticky top-0 hidden print:hidden! h-screen w-12 shrink-0 flex-col items-center gap-3 border-r border-line py-4 lg:flex">
          <a href={home} aria-label={tr('Accueil')} className="text-brand no-underline">
            <Logo size={20} />
          </a>
          <button type="button" onClick={toggleNav} aria-label={tr('Déplier le menu')} title={tr('Déplier le menu ( [ )')} className="rounded-ui-sm px-1.5 py-0.5 text-[length:var(--sl-panel-title)] text-muted hover:bg-sunken hover:text-ink">
            »
          </button>
          <button type="button" onClick={() => setPaletteOpen(true)} aria-label={tr('Rechercher, agir (Ctrl K)')} title={tr('Rechercher (Ctrl K)')} className="rounded-ui-sm px-1.5 py-1 text-[length:var(--sl-panel-title)] leading-none text-muted hover:bg-sunken hover:text-ink">
            ⌕
          </button>
          <a href="#/notifications" aria-label={tr('Notifications{v}', { v: unread ? tr(' : {unread} non lue{v}', { unread, v: unread > 1 ? 's' : '' }) : '' })} className="relative rounded-ui-sm px-1.5 py-1 text-muted no-underline hover:text-ink">
            <Bell />
            {unread > 0 && <Count className="absolute -top-0.5 -right-1">{unread}</Count>}
          </a>
          <button type="button" onClick={() => window.dispatchEvent(new CustomEvent('setline:assistant', { detail: null }))} aria-label={tr('Assistant')} title={tr('Assistant')} className="rounded-ui-sm px-1.5 py-1 text-muted hover:bg-sunken hover:text-ink">
            <Spark />
          </button>
        </div>
      )}
      <nav
        ref={navRef}
        id="navigation-principale"
        aria-label={tr('Navigation principale')}
        onClick={(e) => {
          if (menuOpen && leavesMenu(e.target)) setMenuOpen(false)
        }}
        className={cn(
          'flex-col gap-5 p-4 lg:sticky lg:top-0 lg:flex lg:h-screen lg:w-60 lg:shrink-0 lg:overflow-y-auto lg:border-r lg:border-line print:hidden!',
          collapsed && 'lg:hidden',
          menuOpen
            ? 'fixed inset-x-0 bottom-0 z-55 flex max-h-[85dvh] overflow-y-auto overscroll-contain rounded-t-ui border-t border-line bg-bg pt-2 pb-[calc(var(--sl-safe-bottom)+1rem)] shadow-pop lg:static lg:max-h-none lg:w-60 lg:rounded-none lg:border-t-0 lg:pt-4 lg:pb-4 lg:shadow-none'
            : 'hidden',
        )}
      >
        {menuOpen && (
          <div className="flex items-center justify-between gap-2 lg:hidden">
            <span className="px-3 font-semibold text-ink">{tr('Plus')}</span>
            <button
              type="button"
              aria-label={tr('Fermer le menu')}
              onClick={() => {
                setMenuOpen(false)
                menuButton.current?.focus()
              }}
              className="flex h-control min-w-control items-center justify-center rounded-ui-sm px-3 text-muted hover:bg-sunken hover:text-ink"
            >{tr('Fermer')}</button>
          </div>
        )}
        <div className="hidden items-center justify-between gap-2 px-2 lg:flex">
          <a href={home} className="flex items-center gap-2.5 text-brand no-underline">
            <Logo size={22} />
            <span className="text-[length:var(--sl-card-title)] font-semibold tracking-tight text-ink">{tr('setlines')}</span>
          </a>
          <button type="button" onClick={toggleNav} aria-label={tr('Replier le menu')} title={tr('Replier le menu ( [ )')} className="rounded-ui-sm px-1.5 py-0.5 text-muted hover:bg-sunken hover:text-ink">
            «
          </button>
        </div>

        <button
          type="button"
          onClick={() => setPaletteOpen(true)}
          data-tour="palette"
          className="hidden h-control items-center justify-between rounded-ui-sm border border-line bg-surface px-3 text-muted hover:border-line-strong lg:flex"
        >{tr('Rechercher…')}{' '}<Kbd>{tr('Ctrl K')}</Kbd>
        </button>

        <a
          href="#/notifications"
          aria-current={route.page === 'notifications' ? 'page' : undefined}
          className={cn(
            'hidden items-center justify-between rounded-ui-sm px-3 py-2 no-underline transition-colors lg:flex',
            route.page === 'notifications' ? 'bg-sunken font-semibold text-ink' : 'text-muted hover:text-ink',
          )}
        >
          <span className="flex items-center gap-2">
            <Bell />{' '}{tr('Notifications')}</span>
          {unread > 0 && <Badge tone="rough">{unread}</Badge>}
        </a>
        {/* Mes échanges (lot DK) : les fils de la personne ; au téléphone, dans le menu « Plus » */}
        <a
          href="#/echanges"
          aria-current={route.page === 'exchanges' ? 'page' : undefined}
          className={cn(
            'flex min-h-10 items-center gap-2 rounded-ui-sm px-3 py-2 no-underline transition-colors max-lg:min-h-[var(--sl-target-min)]',
            route.page === 'exchanges' ? 'bg-sunken font-semibold text-ink' : 'text-muted hover:text-ink',
          )}
        >
          <Bubble />{' '}{tr('Mes échanges')}</a>

        {nav && project.data ? (
          <div className="flex flex-col gap-4">
            <ProjectNav project={project.data} route={route} />
            <Places currentHref={window.location.hash} />
          </div>
        ) : (
          nav && (
            <div className="flex flex-col gap-4">
              <NavGroup items={nav.main} active={active} pathOf={pathOf} />
              {nav.explore.length > 0 && <NavGroup title={tr('Explorer')} items={nav.explore} active={active} pathOf={pathOf} quiet />}
              {nav.admin.length > 0 && <NavGroup title={tr('Administration')} items={nav.admin} active={active} pathOf={pathOf} quiet />}
              {/* Favoris et récents sous le menu fixe (#311, USA-11) : le menu ne bouge plus */}
              <Places currentHref={window.location.hash} />
            </div>
          )
        )}

        <div className="mt-auto flex flex-col gap-2">
          {me && (
            <Menu>
              <MenuTrigger asChild>
                <button
                  type="button"
                  className="flex flex-col items-start gap-0.5 rounded-ui-sm px-3 py-2 text-left hover:bg-sunken"
                  aria-haspopup="menu"
                >
                  {/* Nom lu : le texte visible, puis la fonction du bouton (WCAG 2.5.3, étude G9) */}
                  <span className="font-semibold text-ink">{me.user.name}</span>
                  <span className="flex flex-wrap items-center gap-1.5 text-[length:var(--sl-text-small)] text-muted">
                    {me.is_member ? (me.tenant_role && !(me.tenant_role === 'reader' && me.user.title) ? roleLabel[me.tenant_role] : me.user.title ?? tr('Membre')) : (
                      <Badge tone={me.account_type === 'vendor' ? 'swell' : 'accent'}>
                        {accountLabel[me.account_type]}
                        {me.company ? ` · ${me.company.name}` : ''}
                      </Badge>
                    )}
                  </span>
                  <span className="sr-only">{tr(': menu du compte')}</span>
                </button>
              </MenuTrigger>
              <MenuContent>
                <MenuLabel>{me.tenant}</MenuLabel>
                {(me.organisations?.length ?? 0) > 1 &&
                  me.organisations!
                    .filter((o) => !o.current)
                    .map((o) => (
                      <MenuItem key={o.id} onSelect={() => void changeOrganisation(o.id, o.name)}>{tr('Passer à {name}', { name: o.name })}</MenuItem>
                    ))}
                {me.expires_on && <MenuLabel>{tr('Accès jusqu\'au {toLocaleDateString}', { toLocaleDateString: new Date(me.expires_on).toLocaleDateString(locale()) })}</MenuLabel>}
                <MenuSeparator />
                {pwa.canInstall && (
                  <MenuItem onSelect={() => void pwa.install().then((ok) => ok && toast.success(tr('Setlines est installée')))}>{tr('Installer l’application')}</MenuItem>
                )}
                {pwa.iosHint && <MenuLabel>{tr('Pour installer : Partager › Sur l’écran d’accueil')}</MenuLabel>}
                {me.demo && <MenuItem onSelect={signOut}>{tr('Changer de profil (démonstration)')}</MenuItem>}
                {me.demo_organisation && (
                  <>
                    <MenuSeparator />
                    <MenuLabel>{tr('Essayer un réglage (pour vous seul)')}</MenuLabel>
                    <MenuRadio
                      value={demoPreset() ?? presetOf(new Set(me.hidden_modules ?? [])) ?? 'portefeuille'}
                      onChange={(p) => setDemoPreset(p as DemoMode)}
                      options={(Object.keys(DEMO_MODES) as DemoMode[]).map((p) => [p, DEMO_MODES[p].label] as [string, string])}
                    />
                    <MenuSeparator />
                  </>
                )}
                <MenuItem onSelect={() => setSyncOpen(true)}>{tr('Synchroniser mon agenda')}</MenuItem>
                <MenuItem onSelect={() => (window.location.hash = '#/mes-sessions')}>{tr('Mes sessions')}</MenuItem>
                {designSystemShown && <MenuItem onSelect={() => (window.location.hash = '#/design-system')}>{tr('Design system')}</MenuItem>}
                <MenuItem onSelect={() => window.location.assign(api.privacy.myExportUrl)}>{tr('Mes données (export)')}</MenuItem>
                <MenuItem onSelect={signOut}>{tr('Se déconnecter')}</MenuItem>
              </MenuContent>
            </Menu>
          )}
          <a
            href="#/aide"
            data-tour="nav-help"
            aria-current={active === 'help' ? 'page' : undefined}
            className={cn('rounded-ui-sm px-3 py-2 no-underline', active === 'help' ? 'bg-sunken font-semibold text-ink' : 'text-muted hover:text-ink')}
          >{tr('Aide')}</a>
          {me?.demo_organisation && (
            <a href={TRIAL_URL} target="_blank" rel="noopener" data-testid="demo-trial" className="rounded-ui-sm px-3 py-2 text-muted no-underline hover:text-ink">
              {tr('Demander un essai')}
              <span className="sr-only">{tr(' (site de Setlines, nouvel onglet)')}</span>
            </a>
          )}
          <button
            type="button"
            data-tour="assistant"
            onClick={() => window.dispatchEvent(new CustomEvent('setline:assistant', { detail: null }))}
            className="flex items-center gap-2 rounded-ui-sm bg-transparent px-3 py-2 text-left text-muted hover:text-ink"
          >
            <Spark />{' '}{tr('Assistant')}</button>
          <Button variant="secondary" onClick={() => setFeedbackOpen(true)}>{tr('Envoyer un retour')}</Button>
          <Menu>
            <MenuTrigger asChild>
              <Button variant="ghost" className="justify-between">{tr('Style d’affichage')}<span className="text-muted">
                  {{ registre: tr('Registre'), pilotage: tr('Pilotage'), editorial: tr('Éditorial'), tech: tr('Tech') }[prefs.style]}
                </span>
              </Button>
            </MenuTrigger>
            <MenuContent>
              <MenuLabel>{tr('Style')}</MenuLabel>
              <MenuRadio
                value={prefs.style}
                onChange={prefs.setStyle}
                options={[
                  ['registre', tr('Registre')],
                  ['pilotage', tr('Pilotage')],
                  ['editorial', tr('Éditorial')],
                  ['tech', tr('Tech')],
                ]}
              />
              {prefs.ownStyle && prefs.orgStyle && (
                <MenuItem onSelect={prefs.resetStyle}>{tr('Reprendre le style de l’organisation')}</MenuItem>
              )}
              <MenuSeparator />
              <MenuLabel>{tr('Thème')}</MenuLabel>
              <MenuRadio
                value={prefs.theme}
                onChange={prefs.setTheme}
                options={[
                  ['light', tr('Clair')],
                  ['dark', tr('Sombre')],
                ]}
              />
              <MenuSeparator />
              <MenuLabel>{tr('Densité')}</MenuLabel>
              <MenuRadio
                value={prefs.density}
                onChange={prefs.setDensity}
                options={[
                  ['comfortable', tr('Confortable')],
                  ['compact', tr('Compacte')],
                ]}
              />
              <MenuLabel>{tr('Raccourcis à une touche')}</MenuLabel>
              <MenuRadio
                value={prefs.shortcuts ? 'on' : 'off'}
                onChange={(v) => prefs.setShortcuts(v === 'on')}
                options={[
                  ['on', tr('Activés')],
                  ['off', tr('Désactivés')],
                ]}
              />
              <MenuSeparator />
              {/* Langue (lot PA) : le choix recharge la page */}
              <MenuLabel>{tr('Langue')}</MenuLabel>
              <MenuRadio
                value={lang() === 'en' ? 'en' : 'fr'}
                onChange={(l) => void api.auth.setLanguage(l as 'fr' | 'en').catch(() => undefined).finally(() => chooseLang(l as Lang))}
                options={LANGS.map((l) => [l.id, l.label] as [string, string])}
              />
            </MenuContent>
          </Menu>
        </div>
      </nav>

      {nav && (
        <BottomBar
          nav={nav}
          route={route}
          unread={unread}
          menuOpen={menuOpen}
          menuButton={menuButton}
          onMenu={() => setMenuOpen((o) => !o)}
          away={scrolledAway}
        />
      )}

      {/* Bandeau de maintenance (rc.21.1) au-dessus du contenu, sur toute la largeur */}
      <div className="flex min-w-0 flex-1 flex-col">
      <MaintenanceBanner />
      {me && pro.LicenceNotice && (
        <Suspense fallback={null}>
          <pro.LicenceNotice />
        </Suspense>
      )}
      {me && <AssistedBanner me={me} />}
      {me && <InvitationsBanner />}
      <main id="contenu" tabIndex={-1} className="min-w-0 flex-1 outline-none p-gutter pb-24 max-lg:pb-[calc(var(--sl-tabbar-h)+var(--sl-safe-bottom)+var(--sl-fab-space))]">
        {/* Clé par écran : chaque arrivée sur une page rejoue le léger glissé d'entrée */}
        {/* En-tête de 48 px des écrans globaux (lot CQ) : le titre de la page s'y place ; les
            écrans d'un projet ont le leur (ProjectSubHead), au même endroit et de même hauteur */}
        {!projectId && (
          <div
            ref={setBarSlot}
            className="sl-screen-bar sticky top-bar-phone z-30 -mt-gutter mb-gutter flex min-h-bar items-center gap-2 border-b border-line bg-bg/95 px-gutter py-1.5 backdrop-blur empty:hidden max-lg:static lg:top-0"
          />
        )}
        <ParentSlot.Provider value={setGivenParent}>
        <ScreenBarSlot.Provider value={projectId ? null : barSlot}>
          <MobileBarSlot.Provider value={mobileSlot}>
          {/* La largeur vient du cadre (0.7.2, lot 1) : un écran n'écrit plus la sienne, sauf
              un outil plein écran déclaré dans les routes (`wide`) */}
          <div key={`${route.page}:${route.id ?? ''}`} className={cn('sl-page', !isWide(route) && 'mx-auto w-full min-w-0 max-w-page')}>
            {children}
          </div>
          </MobileBarSlot.Provider>
        </ScreenBarSlot.Provider>
        </ParentSlot.Provider>
      </main>
      </div>

      {/* Palette et synchronisation de l'agenda : chargées à leur première ouverture (1.0.3) */}
      {paletteEver && (
        <Suspense fallback={null}>
          <CommandPalette
            open={paletteOpen}
            onOpenChange={setPaletteOpen}
            onFeedback={() => setFeedbackOpen(true)}
          />
        </Suspense>
      )}
      <FeedbackDialog open={feedbackOpen} onOpenChange={setFeedbackOpen} />
      {syncEver && (
        <Suspense fallback={null}>
          <CalendarSync open={syncOpen} onOpenChange={setSyncOpen} />
        </Suspense>
      )}
      <ConfirmHost />
      <DocumentViewerHost />
      <LaunchHost />
      {me?.is_member && <QuickCreateFab />}
      <QuickCreate open={createOpen} onOpenChange={setCreateOpen} projectId={route.id && route.page.startsWith('project') ? route.id : undefined} />
      <AssistantPanel route={route} />
      <Tour />
      <SessionTimeout />
    </div>
  )
}

