// Pièces de la coquille (0.3.1, découpe de Shell.tsx) : barre du bas, cloche, pastille d'échanges,
// groupes du menu, titre ajusté et titre de la barre du haut du téléphone.
import { IconCalendar, IconChecklist, IconClipboardList, IconFolders, IconGauge, IconInbox, IconMenu2, IconPresentation, IconTimeline } from '@tabler/icons-react'
import { useLayoutEffect, useRef, useState, type ReactNode } from 'react'

import { cn } from '../lib/cn'
import { navFor, thirdTab, type NavItem } from '../lib/nav'
import { NavIcon } from '../lib/navIcons'
import { parentPage, routes, type Page, type Route } from '../lib/router'
import { tr } from '../lib/i18n'
import { Count } from './ui/Badge'

const TAB_ICONS: Partial<Record<Page, ReactNode>> = {
  agenda: <IconCalendar size={22} stroke={1.8} aria-hidden="true" />,
  planning: <IconTimeline size={22} stroke={1.8} aria-hidden="true" />,
  committees: <IconPresentation size={22} stroke={1.8} aria-hidden="true" />,
  lineup: <IconClipboardList size={22} stroke={1.8} aria-hidden="true" />,
}

/**
 * Barre de navigation du bas (lot DC, S6), téléphone et tablette seulement : trois
 * destinations et « Plus », toujours visibles, un appui pour chacune. La troisième dépend du
 * profil ; « À traiter » est en cloche dans la barre du haut (retour du 12 novembre).
 */
export function BottomBar({
  nav,
  route,
  unread,
  menuOpen,
  menuButton,
  onMenu,
  away = false,
}: {
  nav: NonNullable<ReturnType<typeof navFor>>
  route: Route
  unread: number
  menuOpen: boolean
  menuButton: React.RefObject<HTMLButtonElement>
  onMenu: () => void
  away?: boolean
}) {
  const work = nav.profile === 'contributor' || nav.profile === 'external'
  // L'onglet porte le nom de l'écran qu'il ouvre (choix du 15 novembre, D-32) : le tableau de
  // bord, pour tous les profils. La vue d'ensemble de la direction reste dans « Plus »
  const inProject = route.page.startsWith('project') || route.page === 'meeting'
  // Un écran de détail allume l'onglet de sa liste : une demande ouverte, « Demandes » (0.7.4)
  const here = (page: Page) => route.page === page || parentPage(route.page) === page
  const tab = 'sl-tab flex min-w-0 flex-auto flex-col items-center justify-center gap-0.5 h-[var(--sl-tabbar-h)] text-[length:var(--sl-text-min)] no-underline'
  const tone = (on: boolean) => (on ? 'font-semibold text-accent' : 'text-muted hover:text-ink')
  const links: { key: string; label: string; href: string; on: boolean; icon: ReactNode; badge?: number }[] = [
    { key: 'home', label: work ? tr('Mon travail') : tr('Tableau de bord'), href: '#/tableau-de-bord', on: here('dashboard'), icon: work ? <IconChecklist size={22} stroke={1.8} aria-hidden="true" /> : <IconGauge size={22} stroke={1.8} aria-hidden="true" /> },
    { key: 'projects', label: tr('Projets'), href: '#/', on: here('portfolio') || inProject, icon: <IconFolders size={22} stroke={1.8} aria-hidden="true" /> },
  ]
  // Troisième bouton par profil (retour du 12 novembre) ; « À traiter » est en cloche en haut,
  // et ne revient ici que si le profil n'a rien d'autre à ouvrir
  const third = thirdTab(nav)
  links.push(
    third
      ? { key: third.id, label: third.label, href: routes.find((r) => r.id === third.id)?.path ?? '#/', on: here(third.id), icon: TAB_ICONS[third.id] ?? <IconCalendar size={22} stroke={1.8} aria-hidden="true" /> }
      : { key: 'inbox', label: tr('Notifications'), href: '#/notifications', on: route.page === 'notifications', icon: <IconInbox size={22} stroke={1.8} aria-hidden="true" />, badge: unread },
  )
  // Écran ouvert depuis « Plus » (aucun onglet ne le porte, mais le menu le propose) : « Plus »
  // reste allumé ; pas pour un écran ouvert d'ailleurs, comme la cloche du haut (relecture 0.7.4)
  const inMenu = [...nav.main, ...nav.explore, ...nav.admin].some((i) => i.id === route.page || i.id === parentPage(route.page))
  const fromMenu = !links.some((l) => l.on) && inMenu
  const bar = useRef<HTMLElement>(null)
  const glide = useGlide(bar, `${route.page}|${menuOpen}`)
  return (
    <nav ref={bar} aria-label={tr('Navigation rapide')} className={cn('sl-tabbar fixed inset-x-0 bottom-0 z-50 flex border-t border-line bg-bg/95 px-1 pb-[var(--sl-safe-bottom)] backdrop-blur transition-transform duration-200 ease-out motion-reduce:transition-none lg:hidden print:hidden', away && 'translate-y-full')}>
      {/* Pastille qui glisse d'un onglet à l'autre (0.1.7, D-32) ; sans mouvement si demandé */}
      <span aria-hidden="true" className="sl-tab-glide" data-ready={glide ? 'true' : undefined} />
      {links.map((l) => (
        <a key={l.key} href={l.href} data-mobile-tab={l.key} aria-current={l.on ? 'page' : undefined} className={cn(tab, tone(l.on))}>
          <span className="sl-tab-pill">
            {l.icon}
            {l.badge ? (
              <Count size="md" className="absolute -top-1 right-1" aria-hidden="true">
                {l.badge}
              </Count>
            ) : null}
          </span>
          <span className="max-w-full truncate whitespace-nowrap" title={l.label}>{l.label}</span>
          {l.badge ? <span className="sr-only">{tr(', {badge} non lue{v}', { badge: l.badge, v: l.badge > 1 ? 's' : '' })}</span> : null}
        </a>
      ))}
      <button
        ref={menuButton}
        type="button"
        data-mobile-tab="plus"
        data-here={fromMenu ? 'true' : undefined}
        aria-expanded={menuOpen}
        aria-controls="navigation-principale"
        onClick={onMenu}
        className={cn(tab, tone(menuOpen || fromMenu), 'bg-transparent')}
      >
        <span className="sl-tab-pill"><IconMenu2 size={22} stroke={1.8} aria-hidden="true" /></span>
        <span>{tr('Plus')}</span>
      </button>
    </nav>
  )
}

export function Bubble() {
  return (
    <svg aria-hidden="true" viewBox="0 0 20 20" width="18" height="18" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinejoin="round">
      <path d="M3.5 5.5a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v6a2 2 0 0 1-2 2H9l-3.5 3v-3h0a2 2 0 0 1-2-2z" />
    </svg>
  )
}

export function Bell() {
  return (
    <svg aria-hidden="true" viewBox="0 0 20 20" width="18" height="18" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinejoin="round">
      <path d="M5 8a5 5 0 0 1 10 0v4l1.5 2.5h-13L5 12z" />
      <path d="M8.2 16.5a2 2 0 0 0 3.6 0" strokeLinecap="round" />
    </svg>
  )
}

/**
 * Groupe du menu : la fonction d'abord, la signature surf en petites capitales à côté
 * (« Arbitrage  PEAK »), lue « Arbitrage, Peak » par un lecteur d'écran.
 */
export function NavGroup({ title, items, active, pathOf, quiet = false }: { title?: string; items: NavItem[]; active: string; pathOf: (p: Page) => string; quiet?: boolean }) {
  const list = (
    <ul className="m-0 flex list-none flex-col gap-0.5 p-0">
      {items.map((i) => (
        <li key={i.id}>
          <a
            href={pathOf(i.id)}
            data-tour={`nav-${i.id}`}
            aria-current={active === i.id ? 'page' : undefined}
            className={cn(
              'flex min-h-10 max-lg:min-h-[var(--sl-target-min)] max-lg:items-center items-baseline justify-between gap-2 rounded-ui-sm px-3 py-2 no-underline transition-colors',
              active === i.id ? 'bg-sunken font-semibold text-ink' : quiet ? 'text-muted hover:text-ink' : 'text-ink hover:bg-sunken',
            )}
          >
            <span className="flex min-w-0 items-center gap-2">
              <NavIcon id={i.id} work={i.label === tr('Mon travail')} />
              <span>{i.label}</span>
            </span>
            {i.sig && (
              <span className="sl-sig text-[length:var(--sl-text-min)] font-normal tracking-[0.09em] text-muted uppercase">
                <span className="sr-only">, </span>
                {i.sig}
              </span>
            )}
          </a>
        </li>
      ))}
    </ul>
  )
  if (!title) return list
  return (
    <section aria-labelledby={`menu-${title}`} className="flex flex-col gap-1">
      <p id={`menu-${title}`} className="m-0 px-3 text-[length:var(--sl-text-min)] font-semibold tracking-[0.06em] text-muted uppercase">
        {title}
      </p>
      {list}
    </section>
  )
}

/**
 * Place la pastille glissante sous l'onglet actif de la barre du bas (0.1.7). Rend vrai une fois la
 * première place prise : la transition ne joue qu'entre deux onglets, jamais à l'ouverture.
 */
function useGlide(bar: React.RefObject<HTMLElement | null>, key: string) {
  const [ready, setReady] = useState(false)
  useLayoutEffect(() => {
    const nav = bar.current
    const el = nav?.querySelector<HTMLElement>('.sl-tab-glide')
    if (!nav || !el) return
    const place = () => {
      // Menu « Plus » ouvert : la pastille y va, avant l'onglet de l'écran courant
      const pill = nav.querySelector<HTMLElement>(".sl-tab[aria-expanded='true'] .sl-tab-pill") ?? nav.querySelector<HTMLElement>(".sl-tab[aria-current='page'] .sl-tab-pill, .sl-tab[data-here] .sl-tab-pill")
      if (!pill) {
        el.dataset.on = 'false'
        return
      }
      const a = nav.getBoundingClientRect()
      const b = pill.getBoundingClientRect()
      el.style.setProperty('--glide-x', `${b.left - a.left}px`)
      el.style.setProperty('--glide-y', `${b.top - a.top}px`)
      el.dataset.on = 'true'
    }
    place()
    const frame = requestAnimationFrame(() => setReady(true))
    if (typeof ResizeObserver === 'undefined') return () => cancelAnimationFrame(frame)
    const ro = new ResizeObserver(place)
    ro.observe(nav)
    return () => {
      cancelAnimationFrame(frame)
      ro.disconnect()
    }
  }, [bar, key])
  return ready
}

/**
 * Titre de l'écran au téléphone (0.1.7) : sur une ligne s'il tient, sinon sur deux lignes en plus
 * petit, dans la même hauteur de barre ; au-delà, points de suspension et titre complet au survol.
 * Mesuré à l'affichage : aucune liste d'écrans à tenir à jour.
 */
export function FittedTitle({ text }: { text: string }) {
  const ref = useRef<HTMLParagraphElement>(null)
  const [long, setLong] = useState(false)
  useLayoutEffect(() => {
    const el = ref.current
    if (!el) return
    // Trois crans, dans l'ordre : le titre sur une ligne ; sinon l'Assistant replie son nom (lu,
    // non affiché ; #311 le veut nommé tant que la place le permet) ; sinon le titre sur deux lignes
    const header = el.closest('header')
    const overflows = () => el.scrollWidth > el.clientWidth + 1
    const measure = () => {
      el.dataset.fit = 'line'
      if (header) header.dataset.tight = 'false'
      let wrap = false
      if (header) header.dataset.compact = 'false'
      if (overflows()) {
        if (header) header.dataset.tight = 'true'
        // Audit visuel 0.1.11 : avant de couper le titre (« Proje/ts »), la recherche cède sa place
        if (overflows() && header) header.dataset.compact = 'true'
        // Retour du 13 novembre (« Ar… » à côté de « Valider… ») : si le titre ne tient toujours
        // pas, l'aide « ? » cède aussi sa place ; puis seulement le titre passe sur deux lignes
        if (overflows() && header) header.dataset.compact = 'max'
        wrap = overflows()
      }
      el.dataset.fit = wrap ? 'wrap' : 'line'
      setLong(wrap)
    }
    measure()
    // L'en-tête reste quand le titre s'en va (écran d'un projet) : il retrouve l'Assistant nommé
    const release = () => {
      if (header) header.dataset.tight = 'false'
      if (header) header.dataset.compact = 'false'
    }
    if (typeof ResizeObserver === 'undefined') return release
    const ro = new ResizeObserver(measure)
    ro.observe(el)
    return () => {
      ro.disconnect()
      release()
    }
  }, [text])
  return (
    <p ref={ref} data-fit={long ? 'wrap' : 'line'} className="sl-fitted-title m-0 min-w-0 flex-1 font-semibold tracking-[var(--sl-display-tracking)] text-ink" title={text}>
      {text}
    </p>
  )
}

export function MobileHeading({ as: Tag, children }: { as: 'h1' | 'div'; children: ReactNode }) {
  return <Tag className="m-0 flex min-w-0 flex-1 text-[1em]">{children}</Tag>
}
