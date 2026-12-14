/**
 * Icônes des entrées de menu (0.1.7, D-32) : une icône Tabler devant chaque destination, au
 * téléphone comme à l'ordinateur. À part de `nav.ts`, qui reste un module pur et testé.
 */
import {
  IconCalendar,
  IconCalendarEvent,
  IconChartBar,
  IconChecklist,
  IconCircleCheck,
  IconFileImport,
  IconFolders,
  IconGauge,
  IconLayoutGrid,
  IconListCheck,
  IconMessageReport,
  IconMessages,
  IconPresentation,
  IconRepeat,
  IconReportMoney,
  IconScale,
  IconServer,
  IconSettings,
  IconSchool,
  IconShieldCheck,
  IconShoppingCart,
  IconTimeline,
  IconUsers,
  IconUsersGroup,
  type Icon,
} from '@tabler/icons-react'

import type { Page } from './router'
import type { ProjectTab } from '../components/ProjectTabs'

const PAGES: Partial<Record<Page, Icon>> = {
  map: IconLayoutGrid,
  portfolio: IconFolders,
  lineup: IconFileImport,
  peak: IconScale,
  plan: IconCalendarEvent,
  planning: IconChartBar,
  agenda: IconCalendar,
  committees: IconPresentation,
  procurement: IconShoppingCart,
  teams: IconUsersGroup,
  skills: IconSchool,
  quality: IconCircleCheck,
  crew: IconUsers,
  setup: IconSettings,
  feedback: IconMessageReport,
  platform: IconServer,
}

const TABS: Record<ProjectTab, Icon> = {
  synthese: IconLayoutGrid,
  increments: IconRepeat,
  planning: IconTimeline,
  travail: IconListCheck,
  budget: IconReportMoney,
  gouvernance: IconShieldCheck,
  echanges: IconMessages,
  parametres: IconSettings,
}

/** Icône d'une page du menu ; le tableau de bord se dit « Mon travail » pour qui exécute. */
export function NavIcon({ id, work = false, size = 18 }: { id: Page; work?: boolean; size?: number }) {
  const C = id === 'dashboard' ? (work ? IconChecklist : IconGauge) : PAGES[id]
  return C ? <C size={size} stroke={1.8} aria-hidden="true" className="sl-nav-icon shrink-0" /> : null
}

/** Icône d'une section de projet. */
export function TabIcon({ id, size = 18 }: { id: ProjectTab; size?: number }) {
  const C = TABS[id]
  return <C size={size} stroke={1.8} aria-hidden="true" className="sl-nav-icon shrink-0" />
}
