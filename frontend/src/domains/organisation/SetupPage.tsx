import { useQuery } from '@tanstack/react-query'
import { Suspense, lazy, useEffect, useState, type ReactNode } from 'react'
import { ChannelsPanel } from '../../components/ChannelsPanel'
import { DevLinksSection } from './DevLinksSection'
import { DiscussionsPanel } from './DiscussionsPanel'
import { ExpertsPanel } from './ExpertsPanel'
import { HostingPanel, hostingQuery } from './HostingPanel'
import { BackupPhraseCard, BackupPhraseReminder, MailTestCard } from './InstallationCards'
import { MailboxPanel } from './MailboxPanel'
import { PlanTemplatesCard, WorkCalendarCard } from './PlanningSettings'
import { PrivacyPanel } from './PrivacyPanel'
import { TrialDataCard } from './TrialDataCard'
import { SecondFactorGate } from '../../components/SecondFactorCard'
import { SecurityPanel } from './SecurityPanel'
import { Tab, TabContent, TabGrid, TabGroup, Tabs } from '../../components/ui/Tabs'
import { ApiAccessPanel } from './ApiAccessPanel'
import { pro } from '../../lib/extensions'
import { BodiesPanel } from './BodiesPanel'
import { TrainingPanel } from './TrainingPanel'
import { hashParam } from '../../lib/router'
import { useMe } from '../../lib/session'
import { ScreenHeader } from '../../components/ui/ScreenHeader'
import { ProExplained } from '../../components/ui/ProMark'
import { RatesPanel } from './RatesPanel'
import { RoiSettingsPanel } from './RoiSettingsPanel'
import { ModulesPanel } from './ModulesPanel'
import { PRESET_LABEL, sizeOf, useHidden } from '../../lib/modules'
import { tr } from '../../lib/i18n'
import { AiSettingsPanel } from './AiSettingsPanel'
import { CreditControlCard, LoadAlertCard, PlanCard, SectorCard, SponsorCard } from './SetupCards'
import { LabelsCard, Propose, Referentials } from './SetupLists'
import { SsoPanel } from './SsoPanel'
import { NetworkFolderSettings } from './NetworkFolderSettings'
import { StorageSettingsPanel } from './StorageSettingsPanel'
import { IconCheck, IconChecklist, IconCloud, IconDatabase, IconKey, IconListDetails, IconMessages, IconPlugConnected, IconServer, IconShieldLock, IconSparkles, IconToggleRight, IconWand } from '@tabler/icons-react'
import { BottomSheet } from '../../components/ui/Sheet'
import { SectionSelect } from '../../components/ui/SectionSelect'
import { useBackCloses } from '../../lib/sheetHistory'
import { cn } from '../../lib/cn'
import { Detail } from '../../components/ui/Detail'
import { revealId } from '../../lib/hashTarget'
import { askedTab, settingTarget, type FoldedSetting } from '../../lib/setupSettings'

function moduleOptions(): Record<string, ReactNode> {
  return {
    // Les équipes restent dans Référentiels : on les crée avant d'arbitrer (parcours de démarrage)
    peak: <SponsorCard />,
    plan: <PlanCard />,
    planning: (
      <>
        <WorkCalendarCard />
        <PlanTemplatesCard />
      </>
    ),
    work: <LabelsCard />,
    time: <RatesPanel />,
    teams: <LoadAlertCard />,
    budget_detail: (
      <>
        <SectorCard />
        <CreditControlCard />
        <RoiSettingsPanel />
      </>
    ),
  }
}

/**
 * Sections des Réglages, groupées comme à l'écran (0.3.2, PR 4) : la feuille du téléphone les
 * reprend avec leurs icônes (validées par le propriétaire le 25/11).
 */
const CompliancePanel = lazy(() => import('./CompliancePanel').then((m) => ({ default: m.CompliancePanel })))

const SETUP_GROUPS: { label: string; items: { id: string; label: string; Icon: typeof IconListDetails }[] }[] = [
  {
    label: tr('Organisation'),
    items: [
      { id: 'referentiels', label: tr('Référentiels'), Icon: IconListDetails },
      { id: 'proposer', label: tr('Démarrer avec l’IA'), Icon: IconWand },
      { id: 'donnees', label: tr('Données et RGPD'), Icon: IconDatabase },
      { id: 'conformite', label: tr('Conformité'), Icon: IconChecklist },
      { id: 'hebergement', label: tr('Hébergement'), Icon: IconServer },
    ],
  },
  {
    // Groupe « Outils » : un groupe et son onglet ne portent plus le même nom (« Fonctions › Fonctions »)
    label: tr('Outils'),
    items: [
      { id: 'fonctions', label: tr('Fonctions'), Icon: IconToggleRight },
      { id: 'canaux', label: tr('Discussions, canaux et courriel'), Icon: IconMessages },
      { id: 'stockage', label: tr('Stockage'), Icon: IconCloud },
      { id: 'api', label: tr('API et assistants'), Icon: IconPlugConnected },
    ],
  },
  {
    label: tr('IA et sécurité'),
    items: [
      { id: 'ia', label: tr('Intelligence artificielle'), Icon: IconSparkles },
      { id: 'connexion', label: tr('Connexion unique'), Icon: IconKey },
      { id: 'securite', label: tr('Sécurité'), Icon: IconShieldLock },
    ],
  },
]
const SETUP_IDS = SETUP_GROUPS.flatMap((g) => g.items.map((i) => i.id))

function readSetupTab(): string {
  const asked = askedTab(hashParam('onglet'), hashParam('reglage'))
  return asked && SETUP_IDS.includes(asked) ? asked : 'referentiels'
}

// Pli d'un réglage avancé (P6, 0.7.3) : fermé, ouvert par l'adresse ou la palette
const foldedId = (id: FoldedSetting['id']) => `reglage-${id}`

const setupHref = (id: string) => (id === 'referentiels' ? '#/parametrage' : `#/parametrage?onglet=${id}`)

/** Réglages : référentiels de l'organisation, proposition par l'IA, choix de l'IA. */
export function SetupPage() {
  const me = useMe().data
  // Section portée par l'adresse (0.3.2, PR 4) : le sélecteur du téléphone et le retour la suivent
  const [tab, setTabState] = useState(readSetupTab)
  const [sheet, setSheet] = useState(false)
  const follow = useBackCloses(sheet, () => setSheet(false))
  // Réglage replié désigné par l'adresse (`&reglage=experts`) : chaque changement d'adresse le cherche
  const [seek, setSeek] = useState(0)
  useEffect(() => {
    const sync = () => {
      setTabState(readSetupTab())
      setSeek((n) => n + 1)
    }
    window.addEventListener('hashchange', sync)
    return () => window.removeEventListener('hashchange', sync)
  }, [])
  useEffect(() => {
    const id = settingTarget(tab, hashParam('reglage'))
    if (!id) return
    const t = window.setTimeout(() => revealId(id), 60)
    return () => window.clearTimeout(t)
  }, [tab, seek])
  const setTab = (v: string) => {
    setTabState(v)
    window.history.replaceState(null, '', setupHref(v))
  }
  // Hébergement (rc.22, lot CD) : seulement là où l'installation appartient à l'organisation
  const hidden = useHidden(me)
  const size = sizeOf(hidden)
  const hosting = useQuery({ ...hostingQuery, enabled: !me?.second_factor_due })
  // Onglet demandé par l'adresse mais absent ici (hébergement non relié, conformité masquée) :
  // les Référentiels, plutôt qu'un panneau vide (vérification des profils, 1.1.3)
  const absent = (tab === 'hebergement' && !hosting.isPending && !hosting.data) || (tab === 'conformite' && hidden.has('compliance'))
  const shown = absent ? 'referentiels' : tab
  // Le paramétrage d'une fonction masquée se masque avec elle (demande du 12 novembre)
  // Double facteur exigé et pas encore passé (lot EK) : rien d'autre que son activation
  if (me?.second_factor_due) return <SecondFactorGate title={tr('Réglages')} />
  return (
    <div className="flex flex-col gap-5">
      <ScreenHeader title={tr('Réglages')} />
      {/* Socle et Pro distingués dans la démonstration (1.1.1) */}
      {me?.demo_organisation && <ProExplained />}
      {/* Téléphone (0.3.2, PR 4) : la section dans un sélecteur sous le titre, les autres dans la
          feuille « Aller à », par groupe ; l'ordinateur garde ses onglets groupés */}
      {(() => {
        const groups = SETUP_GROUPS.map((g) => ({ ...g, items: g.items.filter((i) => (i.id !== 'hebergement' || hosting.data) && (i.id !== 'conformite' || !hidden.has('compliance'))) }))
        const group = groups.find((g) => g.items.some((i) => i.id === shown)) ?? groups[0]
        const item = group.items.find((i) => i.id === shown) ?? group.items[0]
        return (
          <>
            <SectionSelect className="-mx-gutter px-gutter" icon={<item.Icon size={18} stroke={1.8} aria-hidden="true" />} section={group.label} view={item.label} open={sheet} onOpen={() => setSheet(true)} />
            <BottomSheet open={sheet} onClose={() => setSheet(false)} title={tr('Aller à')} fit flush>
              <nav
                aria-label={tr('Sections du paramétrage')}
                className="flex max-h-[var(--sl-sheet-large)] flex-col gap-3 overflow-y-auto px-2 pb-3"
                onClick={(e) => {
                  const a = (e.target as HTMLElement).closest('a')
                  if (!a) return
                  e.preventDefault()
                  follow(a.getAttribute('href') ?? '#/parametrage')
                }}
              >
                {groups.map((g) => (
                  <section key={g.label} aria-label={g.label} className="flex flex-col gap-0.5">
                    <h3 className="m-0 px-3 text-[length:var(--sl-text-small)] font-semibold text-muted">{g.label}</h3>
                    {g.items.map((i) => (
                      <a
                        key={i.id}
                        href={setupHref(i.id)}
                        aria-current={i.id === shown ? 'page' : undefined}
                        className={cn('flex min-h-[var(--sl-target-min)] items-center gap-2 rounded-ui-sm px-3 no-underline', i.id === shown ? 'bg-sunken font-semibold text-ink' : 'text-ink hover:bg-sunken')}
                      >
                        <i.Icon size={18} stroke={1.8} aria-hidden="true" className="shrink-0 text-muted" />
                        <span className="min-w-0 flex-1">{i.label}</span>
                        {i.id === shown && <IconCheck size={16} stroke={2} aria-hidden="true" className="shrink-0 text-accent" />}
                      </a>
                    ))}
                  </section>
                ))}
              </nav>
            </BottomSheet>
          </>
        )
      })()}
      <BackupPhraseReminder />
      <Tabs value={shown} onValueChange={setTab} className="flex flex-col gap-4">
        <div className="grid gap-x-4 gap-y-3 lg:grid-cols-4">
          {/* La taille de l’organisation en tête (0.3.1) : on la lit ici, on la change dans Fonctions */}
          <div className="flex min-w-0 flex-col gap-1">
            <span className="text-[length:var(--sl-text-small)] font-semibold text-muted">{tr('Taille de l’organisation')}</span>
            <span className="flex flex-wrap items-center gap-x-3 py-1.5">
              <span className="font-semibold">{size ? PRESET_LABEL[size] : tr('Personnalisée')}</span>
              <button type="button" className="sl-link" onClick={() => setTab('fonctions')}>
                {tr('Modifier')}
              </button>
            </span>
          </div>
          <TabGrid label={tr('Sections du paramétrage')} className="lg:col-span-3 max-lg:hidden">
            <TabGroup label={tr('Organisation')}>
              <Tab value="referentiels">{tr('Référentiels')}</Tab>
              <Tab value="proposer">{tr('Démarrer avec l’IA')}</Tab>
              <Tab value="donnees">{tr('Données et RGPD')}</Tab>
              {!hidden.has('compliance') && <Tab value="conformite">{tr('Conformité')}</Tab>}
              {hosting.data && <Tab value="hebergement">{tr('Hébergement')}</Tab>}
            </TabGroup>
            <TabGroup label={tr('Outils')}>
              <Tab value="fonctions">{tr('Fonctions')}</Tab>
              <Tab value="canaux">{tr('Discussions, canaux et courriel')}</Tab>
              <Tab value="stockage">{tr('Stockage')}</Tab>
              <Tab value="api">{tr('API et assistants')}</Tab>
            </TabGroup>
            <TabGroup label={tr('IA et sécurité')}>
              <Tab value="ia">{tr('Intelligence artificielle')}</Tab>
              <Tab value="connexion">{tr('Connexion unique')}</Tab>
              <Tab value="securite">{tr('Sécurité')}</Tab>
            </TabGroup>
          </TabGrid>
        </div>
        <TabContent value="referentiels">
          <Referentials />
        </TabContent>
        <TabContent value="fonctions">
          <div className="flex flex-col gap-5">
            <ModulesPanel options={moduleOptions()} />
            <DevLinksSection />
            {pro.GroupMembershipPanel && <Suspense fallback={null}><pro.GroupMembershipPanel /></Suspense>}
            <BodiesPanel />
          </div>
        </TabContent>
        <TabContent value="proposer">
          <Propose onDone={() => setTab('referentiels')} />
        </TabContent>
        <TabContent value="ia">
          <div className="flex flex-col gap-5">
            <AiSettingsPanel />
            <Detail id={foldedId('experts')} label={tr('Avancé : experts de l’assistant')} defaultOpen={false}>
              <ExpertsPanel />
            </Detail>
          </div>
        </TabContent>
        <TabContent value="connexion">
          <div className="flex flex-col gap-5">
            <SsoPanel />
            {pro.ScimPanel && <Suspense fallback={null}><pro.ScimPanel /></Suspense>}
          </div>
        </TabContent>
        {/* API et assistants (1.0.8) : jetons, applications et assistants extérieurs, des interfaces
            de l'organisation ; sorti du pli « Avancé » de l'onglet Intelligence artificielle */}
        <TabContent value="api">
          <ApiAccessPanel />
        </TabContent>
        <TabContent value="stockage">
          <div className="flex flex-col gap-5">
            <StorageSettingsPanel />
            <NetworkFolderSettings />
          </div>
        </TabContent>
        <TabContent value="canaux">
          <div className="flex flex-col gap-5">
            <DiscussionsPanel />
            <ChannelsPanel />
            {pro.WebhooksPanel && <Suspense fallback={null}><pro.WebhooksPanel /></Suspense>}
            {pro.ScheduledReportsPanel && <Suspense fallback={null}><pro.ScheduledReportsPanel /></Suspense>}
            <MailTestCard />
            <MailboxPanel />
          </div>
        </TabContent>
        <TabContent value="securite">
          <div className="flex flex-col gap-5">
            <BackupPhraseCard />
            <SecurityPanel />
          </div>
        </TabContent>
        <TabContent value="donnees">
          <div className="flex flex-col gap-5">
            {me && <TrialDataCard name={me.tenant} />}
            <PrivacyPanel />
            <Detail id={foldedId('formation')} label={tr('Avancé : comptes de formation')} defaultOpen={false}>
              <TrainingPanel />
            </Detail>
          </div>
        </TabContent>
        {!hidden.has('compliance') && (
          <TabContent value="conformite">
            <Suspense fallback={null}>
              <CompliancePanel />
            </Suspense>
          </TabContent>
        )}
        {hosting.data && (
          <TabContent value="hebergement">
            <HostingPanel />
          </TabContent>
        )}
      </Tabs>
    </div>
  )
}

