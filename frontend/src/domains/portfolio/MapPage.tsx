import { keepPreviousData, useQuery, useQueryClient } from '@tanstack/react-query'
import { Suspense, lazy, useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react'

import { api, type CrossRisk, type MapData, type MapProject } from '../../api'
import { WeatherIcon, weatherLabel } from '../../components/WeatherIcon'
import { Badge, Kbd } from '../../components/ui/Badge'
import { CodeMark } from '../../components/ui/CodeMark'
import { Card, cardBox } from '../../components/ui/Card'
import { Segmented } from '../../components/ui/Tabs'
import { ToggleButton } from '../../components/ui/ToggleButton'
import { Field, Input, Select } from '../../components/ui/Field'
import { FormShell } from '../../components/ui/FormShell'
import type { Issue } from '../../lib/apiError'
import { WorkshopLink } from './WorkshopLink'
import { projectsAtRisk } from '../../lib/decisionContext'
import { Button, linkButton } from '../../components/ui/Button'
import { toast } from '../../components/ui/toast'
import { csvBlob, download } from '../../lib/download'
import { inProgress } from '../../lib/portfolioCount'
import { fileName, stem, toCsv } from '../../lib/exports'
import { cn } from '../../lib/cn'
import { day, euros, localToday, pct } from '../../lib/format'
import {
  buildTree,
  colorLabel,
  consolidate, consolidateNode,
  contributors,
  definitions,
  headline,
  layout,
  LENSES,
  lensLabel,
  measureLabel,
  liveLeaves,
  arrivalFacts,
  seaSpread,
  measureOf,
  effectiveMeasure,
  pathTo,
  toneOf,
  walk,
  type ColorBy,
  type IndicatorKey,
  type Lens,
  type MapNode,
  type Measure,
  type Tile,
} from '../../lib/indicators'
import { definitionFor, futureStops, indicatorKeys, outlookSummary, projectionTitle, sliderLabel, sliderStops, timeMode, type TimeMode } from '../../lib/outlook'
import { weeks } from '../../lib/peak'
import { crossRisksFor, zoneLabel, zoneOf } from '../../lib/risks'
import { ZoneBadge } from '../../components/RisksPanel'
import { FoldList } from '../../components/ui/Fold'
import { planPath, projectPath } from '../../lib/router'
import { QueryState } from '../../components/ui/QueryState'
import { ScreenHeader } from '../../components/ui/ScreenHeader'
import { EmptyState } from '../../components/ui/EmptyState'
import { Loading } from '../../components/ui/Skeleton'
import { useMobile } from '../../lib/breakpoint'
import { ByDevice } from '../../components/ui/ByDevice'
import { percentText, tr } from '../../lib/i18n'
import { createGate } from '../../lib/createGate'
import { useMe } from '../../lib/session'
import { useHidden } from '../../lib/modules'
import { PortfolioCompliance } from './PortfolioCompliance'
import { HelpFold } from '../../components/ui/HelpFold'
import { ScoresCard } from './ScoresCard'
import { scrollBehavior } from '../../lib/motion'

/** État de la carte dans l'adresse : « #/carte?l=org&t=budget&c=weather&v=carte&p=a,b ». */
interface MapState {
  lens: Lens
  /** Lentilles suivantes, chacune subdivise la précédente (lot CM : au-delà de deux) */
  then: Lens[]
  measure: Measure
  color: ColorBy
  /** La carte par défaut ; la synthèse vit au tableau de bord depuis la 0.1.18 (accueil unique) */
  view: 'carte' | 'tableau' | 'sites'
  path: string[]
  /** Date de la photo du portefeuille (curseur temporel) ; vide : aujourd'hui */
  at: string | null
  /** CL (0.1.20) : les projets archivés, masqués par défaut */
  archived: boolean
}

function readState(): MapState {
  const q = new URLSearchParams(window.location.hash.split('?')[1] ?? '')
  const pick = <T extends string>(v: string | null, allowed: readonly T[], fallback: T) =>
    allowed.includes(v as T) ? (v as T) : fallback
  return {
    lens: pick(q.get('l'), LENSES, 'org'),
    then: (q.get('e') ?? '').split(',').filter((l): l is Lens => LENSES.includes(l as Lens)).slice(0, 3),
    measure: pick(q.get('t'), ['budget', 'effort', 'count'] as const, 'budget'),
    color: pick(q.get('c'), ['weather', 'delta', 'risk'] as const, 'weather'),
    // Sans affichage dans l'adresse, ou avec l'ancienne « synthese » d'une vue enregistrée : la carte
    view: pick(q.get('v'), ['carte', 'tableau', 'sites'] as const, 'carte'),
    path: (q.get('p') ?? '').split(',').filter(Boolean),
    at: /^\d{4}-\d{2}-\d{2}$/.test(q.get('d') ?? '') ? q.get('d') : null,
    archived: q.get('a') === '1',
  }
}

/** Réglages d'une vue, sans le chemin ni la date : ce qu'on enregistre comme vue (lot CM). */
function viewQuery(s: MapState): string {
  const q = new URLSearchParams({ l: s.lens, t: s.measure, c: s.color, v: s.view })
  if (s.then.length) q.set('e', s.then.join(','))
  return q.toString().replace(/%2C/g, ',')
}

const EXPLAINED: readonly IndicatorKey[] = ['weather', 'progress', 'budget', 'delay', 'protected', 'stale']

/** Indicateur à expliquer à l'arrivée (retour depuis l'atelier de décision). */
function readExplain(): IndicatorKey | null {
  const v = new URLSearchParams(window.location.hash.split('?')[1] ?? '').get('i') as IndicatorKey | null
  return v && EXPLAINED.includes(v) ? v : null
}

function writeState(s: MapState, push: boolean) {
  const q = new URLSearchParams({ l: s.lens, t: s.measure, c: s.color, v: s.view })
  if (s.then.length) q.set('e', s.then.join(','))
  if (s.path.length) q.set('p', s.path.join(','))
  if (s.at) q.set('d', s.at)
  if (s.archived) q.set('a', '1')
  const hash = `#/carte?${q.toString().replace(/%2C/g, ',').replace(/%3A/g, ':')}`
  if (hash === window.location.hash) return
  if (push) window.history.pushState(null, '', hash)
  else window.history.replaceState(null, '', hash)
}

// Carte des sites (lot CO) : chargée à la demande, avec sa bibliothèque de carte
const SitesView = lazy(() => import('./SitesView'))

const reduced = () => window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ?? false

/** Carrés de projets (choix D) : la mer fonce quand elle grossit, lisible sans couleur (0.8.5, `.sl-map-square`) */
const square = (w: string) => (w === 'none' ? 'border border-line-strong bg-sunken' : 'sl-map-square')
const SEA_RANK: Record<string, number> = { rough: 0, swell: 1, calm: 2, none: 3 }
/** Côté du plus grand carré qui loge `count` projets dans la place libre d'une zone ; null si rien ne tient */
function squareSide(count: number, w: number, h: number): number | null {
  for (const side of [46, 38, 30, 24, 18, 14]) {
    const cols = Math.floor((w + 4) / (side + 4))
    if (cols > 0 && Math.ceil(count / cols) * (side + 4) - 4 <= h) return side
  }
  return null
}

const fill: Record<string, string> = {
  calm: 'bg-calm/16 border-calm/40 hover:bg-calm/24',
  swell: 'bg-swell/22 border-swell/50 hover:bg-swell/30',
  rough: 'bg-rough/22 border-rough/55 hover:bg-rough/30',
  neutral: 'bg-sunken border-line-strong hover:bg-line',
}

export function MapPage() {
  // La date du curseur temporel vient de l'adresse ; changer de date garde la carte affichée
  const [at, setAt] = useState<string | null>(() => readState().at)
  useEffect(() => {
    const sync = () => setAt(readState().at)
    window.addEventListener('hashchange', sync)
    window.addEventListener('setline-map-date', sync)
    return () => {
      window.removeEventListener('hashchange', sync)
      window.removeEventListener('setline-map-date', sync)
    }
  }, [])
  // Rechargée à chaque visite : créer, importer ou replanifier un projet change la carte
  const query = useQuery({ queryKey: ['map', at], queryFn: () => api.map(at), placeholderData: keepPreviousData, refetchOnMount: 'always' })
  const options = useQuery({ queryKey: ['create-options'], queryFn: api.create.options })
  // Même règle que le portefeuille : on propose de créer seulement à qui peut créer
  const isAdmin = Boolean(useMe().data?.is_admin)
  const gate = options.data ? createGate(options.data, isAdmin) : null
  const canCreate = gate === 'open'
  if (!query.data)
    return (
      <QueryState query={query} shape="block" fallback={tr('La carte n’a pas pu être chargée.')}>
        {() => null}
      </QueryState>
    )
  // Les sites existent sans projet : la vue Sites reste ouverte même sur une carte vide
  if (!query.data.projects.length && !at && readState().view !== 'sites')
    return (
      <div className="flex max-w-3xl flex-col gap-4">
        <ScreenHeader title={tr('Panorama')} />
        <p className="m-0 text-muted">{tr('La carte se dessine dès qu’un projet existe : la surface dira son poids, la couleur son état.')}{gate === 'no-rights' && tr(' Aucun projet ne vous est encore ouvert dans cette organisation.')}
        </p>
        {gate === 'no-portfolio' && (
          <p className="m-0">
            {tr('Votre organisation n’a pas encore de portefeuille : créez-en un dans les Réglages, puis votre premier projet.')}{' '}
            <a href="#/parametrage" className="sl-link">{tr('Ouvrir les Réglages')}</a>
          </p>
        )}
        {canCreate && (
        <div className="flex flex-wrap gap-2">
          <a className={linkButton('primary')} href="#/nouveau">{tr('Créer un projet')}</a>
          <a className={linkButton('secondary')} href="#/import">{tr('Importer un planning')}</a>
        </div>
        )}
      </div>
    )
  return <MapView data={query.data} />
}

function MapView({ data }: { data: MapData }) {
  const [state, setState] = useState<MapState>(readState)
  // Retour depuis l'atelier : l'indicateur de départ se rouvre (« &i=protected »)
  const [explain, setExplain] = useState<IndicatorKey | null>(readExplain)
  const [stageEl, setStageEl] = useState<HTMLDivElement | null>(null)
  const zoomFrom = useRef<{ x: number; y: number; w: number; h: number } | null>(null)
  const [size, setSize] = useState({ w: 0, h: 0 })

  // Retour arrière du navigateur : l'adresse fait foi
  useEffect(() => {
    const sync = () => setState(readState())
    window.addEventListener('popstate', sync)
    window.addEventListener('hashchange', sync)
    return () => {
      window.removeEventListener('popstate', sync)
      window.removeEventListener('hashchange', sync)
    }
  }, [])

  const update = useCallback((patch: Partial<MapState>, push = false) => {
    setState((s) => {
      const next = { ...s, ...patch }
      writeState(next, push)
      return next
    })
  }, [])

  // Clôture qui fige (CL, 0.1.20) : un projet archivé quitte la carte, sauf filtre « Archivés »
  const anyArchived = data.projects.some((p) => p.archived)
  const shown = useMemo(() => (state.archived ? data : { ...data, projects: data.projects.filter((p) => !p.archived) }), [data, state.archived])
  const tree = useMemo(() => buildTree(shown, state.lens, state.then), [shown, state.lens, state.then])
  const dates = useQuery({ queryKey: ['map-dates'], queryFn: api.mapDates, staleTime: 300_000 })
  // Risques transverses (rc.12, reste du lot R4) : ceux d'une direction ou d'un portefeuille
  const cross = useQuery({ queryKey: ['cross-risks'], queryFn: () => api.crossRisk.list(), enabled: !state.at })
  // Projection (rc.12, lot EJ) : fins de mois à venir, jusqu'après la fin du dernier projet
  const mode = timeMode(state.at, data.today)
  const ahead = useMemo(() => futureStops(data.today), [data.today])
  const keys = indicatorKeys(mode)
  const shownExplain = explain && keys.includes(explain) ? explain : null
  const setDate = (d: string | null) => {
    update({ at: d, path: [] })
    window.dispatchEvent(new Event('setline-map-date'))
  }
  const [saving, setSaving] = useState(false)
  const mobile = useMobile()
  const trail = walk(tree, state.path)
  const current = trail[trail.length - 1]
  // Règle unique (D-22, #302) : projets en cours ; un programme, tout le programme (0.5.0, lot 5)
  const ind = useMemo(() => consolidateNode(current), [current])
  // Projets en grosse mer du niveau, nommés à côté de la carte : dates protégées menacées d'abord
  const roughList = useMemo(() => current.leaves.filter((p) => inProgress(p) && !p.masked && p.weather === 'rough').sort((a, b) => Number(b.protected_risk) - Number(a.protected_risk)), [current])

  // Mesure du cadre de la carte
  // (le cadre disparaît au niveau d'un projet : on le remesure à chaque fois qu'il revient)
  useLayoutEffect(() => {
    const el = stageEl
    if (!el) return
    const measure = () => setSize({ w: el.clientWidth, h: el.clientHeight })
    measure()
    const ro = new ResizeObserver(measure)
    ro.observe(el)
    return () => ro.disconnect()
  }, [stageEl])

  const tiles = useMemo(() => layout(current, state.measure, size.w, size.h), [current, state.measure, size])
  const meta = useQuery({ queryKey: ['meta'], queryFn: api.meta })
  const facts = useMemo(() => arrivalFacts(current.children.length ? current.children : [current]), [current])

  // Zoom sémantique : la nouvelle vue part de la zone cliquée (300 ms)
  useLayoutEffect(() => {
    const el = stageEl
    const from = zoomFrom.current
    zoomFrom.current = null
    if (!el || !from || reduced() || !size.w) return
    const sx = from.w / size.w
    const sy = from.h / size.h
    el.animate(
      [
        { transform: tr('translate({x}px, {y}px) scale({sx}, {sy})', { x: from.x, y: from.y, sx, sy }), opacity: 0.4 },
        { transform: 'none', opacity: 1 },
      ],
      { duration: 300, easing: 'cubic-bezier(0.2, 0.7, 0.2, 1)' },
    )
  }, [current.key, size.w, size.h, stageEl])

  const zoomIn = (n: MapNode, tile?: Tile) => {
    if (!n.children.length) return
    let path = pathTo(tree, n.key) ?? [...state.path, n.key]
    // Un groupe qui ne contient qu'un portefeuille s'ouvre directement sur ses projets
    let target = n
    while (target.children.length === 1 && target.children[0].level !== 'project') {
      target = target.children[0]
      path = [...path, target.key]
    }
    zoomFrom.current = tile ? { x: tile.x, y: tile.y, w: tile.w, h: tile.h } : null
    setExplain(null)
    update({ path }, true)
  }
  const goTo = (depth: number) => {
    setExplain(null)
    update({ path: state.path.slice(0, depth) }, true)
  }
  const select = (n: MapNode, tile?: Tile) => (n.children.length ? zoomIn(n, tile) : update({ path: pathTo(tree, n.key) ?? state.path }, true))

  // Échap : remonter d'un niveau (ou fermer l'explication)
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== 'Escape' || (e.target as HTMLElement)?.closest?.('[role="dialog"]')) return
      if (explain) setExplain(null)
      else if (trail.length > 1) {
        // On ne s'arrête pas sur un groupe sauté à la descente
        let depth = trail.length - 2
        while (depth > 0 && trail[depth].children.length === 1 && trail[depth].level !== 'project') depth--
        goTo(depth)
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  })

  const highlighted = useMemo(() => {
    if (!explain) return null
    return new Set(contributors(explain, current.leaves, euros).map((c) => c.id))
  }, [explain, current])
  const lit = (n: MapNode) => !highlighted || n.leaves.some((p) => highlighted.has(p.id))

  const leafProject = !current.children.length ? current.project : undefined

  // Réglages de la vue : en ligne sur ordinateur, repliés au téléphone
  const controls = (
    <div className="flex flex-wrap items-center gap-x-5 gap-y-2">
      <Control label={tr('Regrouper par')} hint={tr('Regroupe les projets selon un critère : méthode, météo, équipe, exercice…')}>
        <Select
          aria-label={tr('Regrouper par')}
          value={state.lens}
          onChange={(e) => {
            setExplain(null)
            const lens = e.target.value as Lens
            update({ lens, then: state.then.filter((l) => l !== lens), path: [] })
          }}
          className="w-auto"
        >
          {LENSES.map((l) => (
            <option key={l} value={l}>
              {lensLabel[l]}
            </option>
          ))}
        </Select>
        {[0, 1, 2].slice(0, state.then.length + 1).map((i) => (
          <span key={i} className="flex items-center gap-2">
            <span className="text-muted">{tr('puis')}</span>
            <Select
              aria-label={tr('Puis par (niveau {v})', { v: i + 2 })}
              value={state.then[i] ?? ''}
              onChange={(e) => {
                setExplain(null)
                const v = e.target.value as Lens | ''
                const next = v ? [...state.then.slice(0, i), v] : state.then.slice(0, i)
                update({ then: next, path: [] })
              }}
              className="w-auto"
            >
              <option value="">—</option>
              {LENSES.filter((l) => l !== state.lens && !state.then.slice(0, i).includes(l)).map((l) => (
                <option key={l} value={l}>
                  {lensLabel[l]}
                </option>
              ))}
            </Select>
          </span>
        ))}
      </Control>
      <Control label={tr('Taille')}>
        <Segmented
          label={tr('Taille des zones')}
          value={state.measure}
          options={(['budget', 'effort', 'count'] as const).map((m) => [m, measureLabel[m]] as const)}
          onChange={(measure) => update({ measure })}
        />
      </Control>
      <Control label={tr('Couleur')}>
        <Segmented
          label={tr('Couleur des zones')}
          value={state.color}
          options={(['weather', 'delta', 'risk'] as const).map((c) => [c, colorLabel[c]] as const)}
          onChange={(color) => update({ color })}
        />
      </Control>
      {anyArchived && (
        <label className="flex min-h-[var(--sl-target-min)] items-center gap-2 text-muted">
          <input type="checkbox" checked={state.archived} onChange={(e) => update({ archived: e.target.checked, path: [] })} />
          {tr('Archivés')}
        </label>
      )}
    </div>
  )
  return (
    <div className="flex flex-col gap-4">
      <ScreenHeader
        title={tr('Panorama')}
        secondary={[
          { label: tr('Enregistrer la vue'), title: tr('Enregistrer ces réglages dans vos favoris'), onSelect: () => setSaving(true), group: 'setting' as const },
          ...(state.view === 'tableau' ? [{ label: tr('Exporter (CSV)'), onSelect: () => void exportCsv(current, trail.map((n) => n.name)), group: 'export' as const }] : []),
        ]}
        inline={2}
      >
        <div className="flex flex-wrap items-end justify-between gap-x-4 gap-y-2">
          <HelpFold id="vue-ensemble" className="max-lg:hidden">
            {tr('La surface dit le poids, la couleur l\'état.')}{' '}<ByDevice pointer={<>{tr('Cliquez pour zoomer,')}{' '}<Kbd>{tr('Échap')}</Kbd>{' '}{tr('pour remonter.')}</>} touch={tr('Touchez une zone pour zoomer.')} />
          </HelpFold>
          <Segmented
            label={tr('Affichage')}
            value={state.view}
            options={[
              ['carte', tr('Carte')],
              ['tableau', tr('Tableau')],
              ['sites', tr('Sites')],
            ]}
            onChange={(view) => update({ view })}
          />
        </div>
      </ScreenHeader>
      {state.view === 'sites' ? (
        <Suspense fallback={<Loading shape="block" />}>
          <SitesView />
        </Suspense>
      ) : (
      <>

      <TimeSlider dates={dates.data ?? []} future={ahead} today={data.today} at={state.at} hypotheses={data.hypotheses ?? []} onChange={setDate} />
      {saving && <SaveView query={viewQuery(state)} onClose={() => setSaving(false)} />}
      {/* Au téléphone (audit D1, rc.13) : la carte d'abord ; les réglages se replient sous un
          résumé, toujours à un appui */}
      {mobile ? (
        <details className={cardBox}>
          <summary className="flex min-h-row cursor-pointer items-center gap-2 px-4 py-2">
            <span className="font-semibold">{tr('Réglages de la vue')}</span>
            <span className="min-w-0 truncate text-[length:var(--sl-text-min)] text-muted">
              {[lensLabel[state.lens], ...state.then.map((l) => lensLabel[l])].join(' puis ')} · {measureLabel[state.measure]} · {colorLabel[state.color]}
            </span>
          </summary>
          <div className="border-t border-line px-4 py-3">
            {controls}
          </div>
        </details>
      ) : (
        controls
      )}

      <nav aria-label={tr('Niveau de la carte')} className="flex flex-wrap items-center gap-1 text-[length:var(--sl-text)]">
        {trail.map((n, i) => (
          <span key={n.key} className="flex items-center gap-1">
            {i > 0 && <span className="text-muted">›</span>}
            {i < trail.length - 1 ? (
              <button type="button" onClick={() => goTo(i)} className="rounded px-1 text-accent hover:underline">
                <CodeMark code={n.code} />{n.name}
              </button>
            ) : (
              <span className="px-1 font-semibold" aria-current="location">
                <CodeMark code={n.code} />{n.name}
              </span>
            )}
          </span>
        ))}
      </nav>

      {!leafProject && facts.rough + facts.protectedRisk > 0 && (
        // Phrase d'arrivée (Panorama parlant, demande du 17/11) : ce qui coince, en une ligne
        <p className="m-0 text-[length:var(--sl-text)]">
          {facts.rough > 0 && (
            <a href="#/?meteo=rough" className="font-semibold text-rough hover:underline">
              {tr(facts.rough > 1 ? '{n} projets en grosse mer' : '{n} projet en grosse mer', { n: facts.rough })}
            </a>
          )}
          {facts.rough > 0 && current.children.length > 1 && zonesText(facts.zones, state.lens === 'org' && trail.length === 1 ? (meta.data?.unit_label === 'Entité' ? 'entity' : 'direction') : 'zone')}
          {facts.rough > 0 && facts.protectedRisk > 0 && ' · '}
          {facts.protectedRisk > 0 && tr(facts.protectedRisk > 1 ? '{k} dates protégées menacées' : '{k} date protégée menacée', { k: facts.protectedRisk })}
        </p>
      )}

      {current.level === 'project' && current.children.length > 0 && <p className="m-0 text-[length:var(--sl-text-small)] text-muted">{tr('Règle du programme : tout le programme, sous-projets terminés compris, brouillons exclus ; avancement pondéré par la charge.')}</p>}
      {/* Relevé du niveau (audit visuel, choix D) : les chiffres en grand au-dessus de la carte, plus
          dans un panneau ; chacun reste un bouton qui ouvre son explication */}
      <ul aria-label={tr('Indicateurs du niveau')} className="m-0 grid list-none max-lg:order-1 grid-cols-[repeat(auto-fit,minmax(9.5rem,1fr))] gap-x-3 gap-y-1 border-y border-line p-0 py-2">
        {keys.map((k) => (
          <li key={k} className="min-w-0">
            <ToggleButton
              variant="tile"
              pressed={shownExplain === k}
              onPressedChange={() => setExplain(shownExplain === k ? null : k)}
              className={cn('flex h-full w-full flex-col items-start gap-0.5 rounded-ui-sm px-2 py-1.5 text-left transition-colors hover:bg-sunken', shownExplain === k && 'bg-accent-soft')}
            >
              <span className="flex items-center gap-1.5 font-data text-[length:var(--sl-card-title)] leading-tight font-semibold">
                {k === 'weather' && <WeatherIcon weather={ind.weather} size={18} />}
                {headline(k, ind, euros)}
              </span>
              <span className="text-[length:var(--sl-text-small)] text-muted">
                {definitionFor(k, mode, definitions).label}
                {k === 'weather' && ', ' + tr('{count} projet{v}', { count: ind.count, v: ind.count > 1 ? 's' : '' })}
                {k === 'budget' && ind.budgetCommitted !== null && ind.budgetPlanned
                  ? ' ' + tr('· {round} % engagé{v}', { round: Math.round((ind.budgetCommitted / ind.budgetPlanned) * 100), v: ind.budgetSpent ? tr(' · {round} % facturé', { round: Math.round((ind.budgetSpent / ind.budgetPlanned) * 100) }) : '' })
                  : null}
                {k === 'delay' && ind.delayMean !== null ? ' ' + tr('· moy. {weeks}', { weeks: weeks(Math.round(ind.delayMean)) }) : null}
              </span>
            </ToggleButton>
          </li>
        ))}
        <li className="flex min-w-0 flex-col gap-0.5 px-2 py-1.5" title={tr('jours : jours de travail d’une personne')}>
          <span className="font-data text-[length:var(--sl-card-title)] leading-tight font-semibold">{tr('{n} j', { n: Math.round(ind.effortLeft) })}</span>
          <span className="text-[length:var(--sl-text-small)] text-muted">
            {tr('de travail restant sur {n}', { n: Math.round(ind.effortTotal) })}
            {mode !== 'today' && tr(' (celle du jour)')}
          </span>
        </li>
      </ul>

      <div className="grid min-w-0 gap-4 lg:grid-cols-[minmax(0,1fr)_340px]">
        <div className="min-w-0">
          {leafProject ? (
            <ProjectFocus project={leafProject} />
          ) : state.view === 'carte' ? (
            <div className={`overflow-hidden ${cardBox} p-2`}>
              <div ref={setStageEl} className="relative h-[min(62vh,620px)] min-h-[340px] origin-top-left" role="list" aria-label={tr('Carte : {name}', { name: current.name })}>
                {tiles.map((t) => (
                  <TileView
                    key={t.node.key}
                    tile={t}
                    color={state.color}
                    measure={effectiveMeasure(current, state.measure)}
                    dim={!lit(t.node)}
                    onOpen={() => select(t.node, t)}
                  />
                ))}
              </div>
              <Legend color={state.color} mode={mode} />
              {effectiveMeasure(current, state.measure) !== state.measure && (
                <p className="m-0 px-1 pt-1 text-[length:var(--sl-text-small)] text-muted">{tr('Certains budgets ne vous sont pas visibles à ce niveau : la taille des zones suit le nombre de projets.')}</p>
              )}
            </div>
          ) : (
            <TableView node={current} onOpen={(n) => select(n)} highlighted={highlighted} />
          )}
        </div>

        <aside aria-label={tr('Ce qui demande attention à ce niveau')} className="flex min-w-0 flex-col gap-3">
          {/* L'explication d'un indicateur en tête (0.2.1, C5) : cliquée, elle se voit sans défiler */}
          {shownExplain && <Explanation k={shownExplain} mode={mode} node={current} context={{ lens: state.lens, then: state.then, path: state.path, today: data.today }} onOpen={(id) => {
            const path = pathTo(tree, id)
            if (path) {
              setExplain(null)
              update({ path }, true)
            }
          }} />}
          {/* Les projets en grosse mer, nommés (audit visuel, choix D) : seulement ceux que la personne peut lire */}
          {!leafProject && roughList.length > 0 && (
            <Card className="p-4">
              <h2 className="m-0 flex items-baseline gap-2 text-[length:var(--sl-panel-title)] font-display-style">{tr('En grosse mer')}{' '}<span className="font-data text-[length:var(--sl-text-min)] font-normal text-muted">{roughList.length}</span></h2>
              <ul className="m-0 mt-2 list-none p-0">
                {roughList.slice(0, 5).map((p) => (
                  <li key={p.id} className="flex items-baseline justify-between gap-2 border-t border-line py-2 first:border-t-0">
                    <a href={projectPath(p.id)} className="min-w-0 text-ink no-underline hover:underline"><CodeMark code={p.code} />{p.name}</a>
                    {p.protected_risk && <span className="shrink-0 text-[length:var(--sl-text-small)] text-rough">{tr('◆ date protégée')}</span>}
                  </li>
                ))}
              </ul>
              {roughList.length > 5 && (
                <a href="#/?meteo=rough" className="mt-1 inline-block text-accent hover:underline">{tr('et {n} autre{v}', { n: roughList.length - 5, v: roughList.length - 5 > 1 ? 's' : '' })}</a>
              )}
            </Card>
          )}
          {/* Risques transverses (lot EE) : seulement au présent */}
          {mode === 'today' && <><CrossRisksCard risks={crossRisksFor(cross.data ?? [], current.leaves, data.org_units, current === tree)} /><PortfolioCompliance ids={current.leaves.map((p) => p.id)} whole={current === tree} /><ScoresCard ids={current.leaves.map((p) => p.id)} /></>}
        </aside>
      </div>
      </>
      )}
    </div>
  )
}

function Control({ label, hint, children }: { label: string; hint?: string; children: React.ReactNode }) {
  return (
    // Repli sur téléphone : la lentille et ses « puis » passent à la ligne au lieu de déborder
    <div className="flex min-w-0 flex-wrap items-center gap-2">
      <span className="text-muted" title={hint}>{label}</span>
      {children}
    </div>
  )
}

function TileView({
  tile,
  color,
  measure,
  dim,
  onOpen,
}: {
  tile: Tile
  color: ColorBy
  measure: Measure
  dim: boolean
  onOpen: () => void
}) {
  const n = tile.node
  const tone = toneOf(n, color)
  const live = liveLeaves(n)
  const ind = consolidate(live)
  const roomy = tile.w > 110 && tile.h > 54
  // Panorama parlant (demande du 17/11) : la zone garde sa couleur d'ensemble et montre sa
  // répartition, ses projets en grosse mer et ses dates protégées menacées
  const zone = color === 'weather' && n.children.length > 0 && n.level !== 'project'
  const spread = zone ? seaSpread(live) : null
  const rough = spread?.rough ?? 0
  // Un carré par projet : la surface de la zone garde le poids, les carrés montrent les projets un à un
  const side = zone && roomy && live.length > 0 ? squareSide(live.length, tile.w - 24, tile.h - 138) : null
  const ordered = side ? [...live].sort((a, b) => Number(a.masked) - Number(b.masked) || SEA_RANK[a.weather ?? 'none'] - SEA_RANK[b.weather ?? 'none'] || Number(b.protected_risk) - Number(a.protected_risk)) : []
  const value =
    measure === 'budget'
      ? ind.budgetPlanned === null
        ? null
        : euros(ind.budgetPlanned)
      : measure === 'effort'
        ? tr('{n} jours', { n: Math.round(measureOf(n, 'effort')) })
        : tr('{count} projet{v}', { count: live.length, v: live.length > 1 ? 's' : '' })
  const detail = ind.undisclosed
    ? tr('confidentiel')
    : color === 'weather'
      ? weatherLabel[ind.weather]
      : color === 'risk'
        ? riskDetail(ind.riskMax)
        : weeks(ind.delayMax)
  return (
    <button
      type="button"
      role="listitem"
      onClick={onOpen}
      title={`${n.name} — ${detail}${value ? ` — ${value}` : ''}`}
      aria-label={`${n.name}, ${detail}${value ? `, ${value}` : ''}${rough ? tr(', {n} en grosse mer', { n: rough }) : ''}${n.children.length ? tr(', ouvrir') : ''}`}
      className={cn(
        'absolute flex flex-col items-start overflow-hidden rounded-ui-sm border p-2.5 text-left text-ink transition-[left,top,width,height,opacity,background-color] duration-300 ease-out focus-visible:z-10',
        side !== null ? 'justify-start gap-2' : 'justify-between',
        side !== null ? 'border-line-strong bg-surface hover:bg-sunken' : fill[tone], // direction en carrés : fond neutre (0.3.0)
        dim && 'opacity-30',
        n.project?.masked && 'border-dashed',
        rough > 0 && 'border-2 border-rough',
      )}
      style={{ left: tile.x, top: tile.y, width: tile.w, height: tile.h }}
    >
      {tile.w > 44 && tile.h > 26 && (
        <span className={cn('line-clamp-2 font-semibold leading-tight', !roomy && 'text-[length:var(--sl-text-min)]')}>{roomy && <CodeMark code={n.code} />}{n.name}</span>
      )}
      {roomy && side !== null && (
        <>
          <span className="flex w-full flex-wrap items-baseline gap-x-1.5">
            <span className="font-data text-[length:var(--sl-card-title)] leading-tight font-semibold">{value ?? '—'}</span>
            {measure !== 'count' && <span className="text-[length:var(--sl-text-min)]">{'· '}{tr('{count} projet{v}', { count: live.length, v: live.length > 1 ? 's' : '' })}</span>}
          </span>
          <span className="flex flex-wrap gap-1" aria-hidden="true">
            {ordered.map((p) => (
              <i
                key={p.id}
                title={p.masked ? tr('Projet confidentiel, réservé à son équipe') : p.name}
                className={cn('relative block rounded-ui-xs', p.masked ? 'border border-dashed border-line-strong' : square(p.weather ?? 'none'))}
                data-weather={p.masked ? undefined : (p.weather ?? undefined)}
                data-small={side < 24 || undefined}
                style={{ width: side, height: side }}
              >
                {p.protected_risk && side >= 24 && <b className="sl-map-protected">◆</b>}
              </i>
            ))}
          </span>
        </>
      )}
      {roomy && side === null && (
        <span className="flex w-full flex-wrap items-center justify-between gap-1 text-[length:var(--sl-text-min)] text-ink">
          <span className="font-data">{value ?? '—'}</span>
          <span className="flex items-center gap-1">
            {ind.protectedRisk > 0 && <span className="text-ink" title={tr('Date protégée menacée')}>◆</span>}
            {n.children.length > 0 && n.level !== 'project' ? `${live.length} proj.` : ind.undisclosed ? '' : pct(ind.progress)}
          </span>
        </span>
      )}
      {roomy && spread && spread.total > 0 && (
        <span className="mt-auto flex w-full flex-col gap-1">
          {rough > 0 && (
            <Badge tone="rough" className="w-fit">
              {tr('{n} grosse mer', { n: rough })}{ind.protectedRisk > 0 ? ' ◆' : ''}
            </Badge>
          )}
          <span className="flex h-2 w-full overflow-hidden rounded-full" aria-hidden="true">
            <i className="block bg-calm" style={{ width: `${(spread.calm / spread.total) * 100}%` }} />
            <i className="block bg-swell" style={{ width: `${(spread.swell / spread.total) * 100}%` }} />
            <i className="block bg-rough" style={{ width: `${(spread.rough / spread.total) * 100}%` }} />
          </span>
        </span>
      )}
    </button>
  )
}

/**
 * Spot : les risques transverses du niveau affiché (rc.12). Ils ne colorent pas les zones, faites
 * de projets ; ils sont listés à côté, du plus critique au moins critique.
 */
function CrossRisksCard({ risks }: { risks: CrossRisk[] }) {
  if (!risks.length) return null
  return (
    <Card className="p-4">
      <h2 className="m-0 flex items-baseline gap-2 text-[length:var(--sl-panel-title)] font-display-style">{tr('Risques transverses')}{' '}<span className="font-data text-[length:var(--sl-text-min)] font-normal text-muted">{risks.length}</span>
      </h2>
      <p className="m-0 mt-1 text-[length:var(--sl-text-small)] text-muted max-lg:hidden">{tr('D’une direction ou d’un portefeuille, hors des projets : ils ne colorent pas les zones.')}</p>
      <FoldList
        className="m-0 mt-2 list-none p-0"
        items={risks}
        row={(r) => (
          <li key={r.id} className="flex flex-col gap-0.5 border-t border-line py-2 first:border-t-0">
            <span className="flex flex-wrap items-center gap-2">
              <ZoneBadge zone={r.zone} value={r.criticality} />
              <span className="font-medium">{r.label}</span>
            </span>
            <span className="text-[length:var(--sl-text-small)] text-muted">
              {r.scope === 'direction' ? 'direction' : 'portefeuille'} {r.target}
              {r.owner ? ` · ${r.owner.name}` : ''}
            </span>
          </li>
        )}
      />
    </Card>
  )
}

/** Pire risque ouvert d'une zone de la carte, en mots (Risques) */
function riskDetail(max: number | null): string {
  if (max === null) return tr('risques non visibles')
  if (max === 0) return tr('aucun risque ouvert')
  return tr('pire risque {toLowerCase} ({max})', { toLowerCase: zoneLabel[zoneOf(max)].toLowerCase(), max })
}

function Legend({ color, mode }: { color: ColorBy; mode: TimeMode }) {
  const items =
    color === 'weather'
      ? ([
          ['calm', weatherLabel.calm],
          ['swell', weatherLabel.swell],
          ['rough', weatherLabel.rough],
        ] as const)
      : color === 'risk'
        ? ([
            ['calm', tr('Aucun risque ouvert, ou faible (criticité 1 à 3)')],
            ['swell', tr('Modéré (4 à 8)')],
            ['rough', tr('Fort ou critique (9 à 16)')],
            ['neutral', tr('Risques non visibles pour vous')],
          ] as const)
        : ([
            ['calm', tr('À l\'heure ou en avance')],
            ['swell', tr('1 à 4 semaines')],
            ['rough', tr('Plus de 4 semaines')],
            ['neutral', mode === 'future' ? tr('Sans fin projetable') : tr('Sans plan validé')],
          ] as const)
  return (
    <div className="flex flex-wrap items-center gap-4 px-1 pt-2 text-[length:var(--sl-text-small)] text-muted">
      {items.map(([tone, label]) => (
        <span key={tone} className="flex items-center gap-1.5">
          <span className={cn('inline-block rounded-ui-xs', color === 'weather' && tone !== 'neutral' ? 'h-3.5 w-3.5' : 'h-3 w-3', color === 'weather' && tone !== 'neutral' ? 'sl-map-square' : cn('border', fill[tone]))} data-weather={color === 'weather' && tone !== 'neutral' ? tone : undefined} />
          {label}
        </span>
      ))}
      <span className="flex items-center gap-1.5">
        <span className="text-rough">◆</span>{' '}{tr('date protégée menacée')}</span>
      {/* Les carrés gardent la météo, quelle que soit la couleur des zones (panel de la 0.8.5) */}
      {color !== 'weather' && <span className="flex items-center gap-1.5">
        <span className="sl-map-square inline-block h-3.5 w-3.5 rounded-ui-xs" data-weather="swell" data-small />
        {tr('carrés : météo de chaque projet (contour calme, hachures houle, plein grosse mer)')}</span>}
      {color === 'risk' && (
        <span className="w-full">{tr('Couleur « Risques » : la pire criticité, probabilité × impact de 1 à 16, parmi les risques ouverts des projets de la zone. Un projet dont vous ne voyez pas les risques reste neutre ; les risques déclarés ne sont pas les dates protégées menacées, calculées par le planning.')}</span>
      )}
    </div>
  )
}

function Explanation({
  k,
  mode,
  node,
  context,
  onOpen,
}: {
  k: IndicatorKey
  mode: TimeMode
  node: MapNode
  context: { lens: Lens; then: Lens[]; path: string[]; today: string }
  onOpen: (id: string) => void
}) {
  const def = definitionFor(k, mode, definitions)
  const list = contributors(k, node.leaves, euros)
  const top = Math.max(...list.map((c) => c.share), 0) || 1
  // Sur tablette et téléphone, l'explication s'ouvre loin du chiffre cliqué : on l'amène à l'écran,
  // sinon le clic semble sans effet (contre-vérification 0.2.1)
  const box = useRef<HTMLDivElement>(null)
  useEffect(() => {
    // Après la mise en page : le navigateur a pu décaler la page pour garder le bouton en place
    const timer = window.setTimeout(() => {
      const el = box.current
      if (!el) return
      const r = el.getBoundingClientRect()
      if (r.top < 0 || r.top > window.innerHeight - 80) el.scrollIntoView({ block: 'start', behavior: scrollBehavior() })
    }, 50)
    return () => window.clearTimeout(timer)
  }, [k])
  return (
    <div ref={box} className="scroll-mt-4">
    <Card className="flex flex-col gap-3 p-4" aria-live="polite">
      <div>
        <h3 className="m-0 text-[length:var(--sl-text)] font-semibold">{tr('{label} : d\'où vient ce chiffre ?', { label: def.label })}</h3>
        <p className="m-0 mt-1 text-muted">{def.definition}</p>
      </div>
      <p className="m-0 rounded-ui-sm bg-sunken px-3 py-2 text-[length:var(--sl-text-small)]">
        <span className="font-semibold">{tr('Règle ·')}</span>
        {def.rule}
      </p>
      {/* L'atelier de décision part de l'état du jour : pas depuis une projection */}
      {k === 'protected' && mode === 'today' && list.length > 0 && (
        <div className="flex flex-col items-start gap-1.5">
          <WorkshopLink
            context={{
              from: 'spot',
              indicator: 'protected',
              lens: context.lens,
              then: context.then,
              path: context.path,
              observed: context.today,
              // Identifiants seulement : l'atelier les relit avec les droits de qui l'ouvre
              ids: list.map((c) => c.id),
            }}
          />
          <span className="text-[length:var(--sl-text-small)] text-muted">{tr('Ici : {projectsAtRisk}. L’atelier compte autrement, en mois d’équipe en surcharge sur toutes les équipes partagées.', { projectsAtRisk: projectsAtRisk(list.length) })}</span>
        </div>
      )}
      {list.length ? (
        <ol className="m-0 flex list-none flex-col gap-1 p-0">
          {list.slice(0, 8).map((c) => (
            <li key={c.id}>
              <button
                type="button"
                onClick={() => onOpen(c.id)}
                className="flex w-full flex-col gap-1 rounded-ui-sm px-2 py-1.5 text-left hover:bg-sunken"
              >
                <span className="flex w-full justify-between gap-2">
                  <span className="min-w-0 truncate" title={c.name}><CodeMark code={c.code} />{c.name}</span>
                  <span className="shrink-0 font-data text-muted">{c.value}</span>
                </span>
                <span className="h-1 w-full overflow-hidden rounded-full bg-sunken">
                  <span className="block h-full rounded-full bg-accent" style={{ width: `${Math.max(3, (c.share / top) * 100)}%` }} />
                </span>
              </button>
            </li>
          ))}
          {list.length > 8 && <li className="px-2 text-muted">{tr('et {v} autre(s)', { v: list.length - 8 })}</li>}
        </ol>
      ) : (
        <p className="m-0 text-muted">
          {k === 'budget' && node.leaves.some((p) => p.budget_planned === null)
            ? tr('Certains montants ne vous sont pas visibles : le total n’est pas affiché.')
            : tr('Aucun projet ne pèse sur cet indicateur à ce niveau.')}
        </p>
      )}
      <p className="m-0 text-[length:var(--sl-text-small)] text-muted">{tr('Les projets concernés restent en couleur sur la carte.')}</p>
    </Card>
    </div>
  )
}

function TableView({
  node,
  onOpen,
  highlighted,
}: {
  node: MapNode
  onOpen: (n: MapNode) => void
  highlighted: Set<string> | null
}) {
  return (
    <Card role="region" tabIndex={0} aria-label={tr('Tableau de la carte, défilant')} className="overflow-x-auto">
      <table className="sl-table w-full border-collapse text-left">
        <caption className="sr-only">{tr('Tableau de la carte')}</caption>
        <thead>
          <tr className="border-b border-line text-muted">
            <th className="px-4 py-2.5 font-medium">{tr('Nom')}</th>
            <th className="px-3 py-2.5 font-medium">{tr('Projets')}</th>
            <th className="px-3 py-2.5 font-medium">{tr('Météo')}</th>
            <th className="px-3 py-2.5 text-right font-medium">{tr('Avancement')}</th>
            <th className="px-3 py-2.5 text-right font-medium">{tr('Budget')}</th>
            <th className="px-3 py-2.5 text-right font-medium">{tr('Écart')}</th>
            <th className="px-3 py-2.5 text-right font-medium">{tr('Dates menacées')}</th>
          </tr>
        </thead>
        <tbody>
          {node.children.map((c) => {
            const ind = consolidateNode(c)
            const lit = !highlighted || c.leaves.some((p) => highlighted.has(p.id))
            return (
              <tr key={c.key} className={cn('border-b border-line last:border-0', !lit && 'opacity-40')}>
                <td className="px-4 py-2.5">
                  <button type="button" onClick={() => onOpen(c)} className="text-left font-semibold text-accent hover:underline">
                    <CodeMark code={c.code} />{c.name}
                  </button>
                </td>
                <td className="px-3 py-2.5 font-data">{ind.count}</td>
                <td className="px-3 py-2.5">
                  <span className="flex items-center gap-1.5">
                    {ind.undisclosed ? (
                      tr('non communiqué')
                    ) : (
                      <>
                        <WeatherIcon weather={ind.weather} size={16} /> {weatherLabel[ind.weather]}
                        {/* La règle se lit sur la ligne (0.2.1, C5) : la météo d'un ensemble suit la part
                            du budget en grosse mer, la houle n'y entre pas (cahier des charges) */}
                        {ind.count > 1 && (
                          <span className="text-muted" title={definitions.weather.rule}>
                            {tr('· {p} % du budget en grosse mer', { p: Math.round(ind.roughShare * 100) })}
                          </span>
                        )}
                      </>
                    )}
                  </span>
                </td>
                <td className="px-3 py-2.5 text-right font-data">{ind.undisclosed ? '—' : pct(ind.progress)}</td>
                <td className="px-3 py-2.5 text-right font-data">{euros(ind.budgetPlanned)}</td>
                <td className="px-3 py-2.5 text-right font-data">{weeks(ind.delayMax)}</td>
                <td className="px-3 py-2.5 text-right font-data">{ind.protectedRisk || '—'}</td>
              </tr>
            )
          })}
        </tbody>
      </table>
    </Card>
  )
}

/** Dernier niveau : le projet, ses jalons et l'accès à la fiche et au planning. */
function ProjectFocus({ project }: { project: MapProject }) {
  const hidden = useHidden(useMe().data)
  const detail = useQuery({
    queryKey: ['project', project.id],
    queryFn: () => api.project.get(project.id),
    enabled: !project.masked,
  })
  if (project.masked)
    return (
      <Card className="p-6">
        <p className="m-0 font-semibold">{tr('Projet confidentiel, réservé à son équipe')}<span className="mt-1 block font-normal text-muted">{tr('Vous en voyez le poids dans les consolidations, pas le contenu.')}</span></p>
        {project.budget_planned !== null && (
          <p className="m-0 mt-2 font-data">{tr('Budget prévu : {euros}', { euros: euros(project.budget_planned) })}</p>
        )}
      </Card>
    )
  const milestones = detail.data?.milestones ?? []
  return (
    <Card className="flex flex-col gap-4 p-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2">
          {project.weather && <WeatherIcon weather={project.weather} />}
          <span className="text-muted">
            {project.weather ? weatherLabel[project.weather] : ''} · {percentText(project.progress ?? 0)} · {day(project.start_date)} → {day(project.end_date)}
          </span>
          {project.outlook && <span className="w-full text-[length:var(--sl-text-small)]"><span className="font-semibold">{tr('Projeté ·')}</span>{outlookSummary(project.outlook, project.progress)}</span>}
        </div>
        <div className="flex gap-2">
          {!hidden.has('planning') && <a className={linkButton('secondary', 'sm')} href={planPath(project.id)}>{tr('Planning')}</a>}
          <a className={linkButton('primary', 'sm')} href={projectPath(project.id)}>{tr('Ouvrir la fiche')}</a>
        </div>
      </div>
      <div>
        <h3 className="m-0 mb-2 text-[length:var(--sl-text)] font-semibold">{tr('Jalons')}{project.outlook && <span className="font-normal text-muted">{tr('· état du jour')}</span>}</h3>
        <QueryState
          query={detail}
          shape="list"
          lines={2}
          fallback={tr('Les jalons ne se sont pas chargés.')}
          isEmpty={() => milestones.length === 0}
          empty={<EmptyState size="block">{tr('Aucun jalon.')}</EmptyState>}
        >
          {() => (
          <ol className="m-0 flex list-none flex-col p-0">
            {milestones.map((m) => (
              <li key={m.id}>
                <a
                  href={projectPath(project.id)}
                  className="flex items-center justify-between gap-3 border-b border-line py-2 text-ink no-underline last:border-0 hover:text-accent"
                >
                  <span className="flex items-center gap-2">
                    <span className={cn(m.done ? 'text-calm' : m.late ? 'text-rough' : 'text-muted')}>◆</span>
                    <CodeMark code={m.code} />{m.name}
                    {m.protected && <Badge tone={m.late ? 'rough' : 'neutral'}>{m.late ? tr('Menacé') : tr('Protégé')}</Badge>}
                  </span>
                  <span className="font-data text-muted">{day(m.planned_date)}</span>
                </a>
              </li>
            ))}
          </ol>
          )}
        </QueryState>
      </div>
    </Card>
  )
}

/** Le niveau affiché en tableau, en CSV (tracé au journal). */
async function exportCsv(node: MapNode, trail: string[]) {
  try {
    await api.recordExport('map-csv')
    const rows = node.children.map((c) => {
      const ind = consolidateNode(c)
      return [
        c.name,
        ind.count,
        ind.undisclosed ? tr('non communiqué') : weatherLabel[ind.weather],
        ind.undisclosed ? '' : ind.progress,
        ind.budgetPlanned,
        ind.budgetCommitted,
        ind.budgetSpent,
        ind.delayMax,
        ind.protectedRisk,
        Math.round(ind.effortLeft),
      ]
    })
    const csv = toCsv([
      [tr('Nom'), tr('Projets'), tr('Météo'), tr('Avancement (%)'), tr('Budget prévu (€)'), tr('Budget engagé (€)'), tr('Facturé (€)'), tr('Écart max (semaines)'), tr('Dates protégées menacées'), tr('Charge restante (jours)')],
      ...rows,
    ])
    download(csvBlob(csv), `${fileName(stem('carte'), ...trail, localToday())}.csv`)
  } catch (e) {
    toast.error((e as Error).message)
  }
}

/**
 * Curseur temporel (lot CM) : le portefeuille tel qu'il était chaque lundi, d'après les photos
 * hebdomadaires ; au milieu, la carte du jour ; à droite (rc.12, lot EJ), sa projection en fin
 * de mois au rythme constaté. Les droits restent ceux d'aujourd'hui.
 */
function TimeSlider({
  dates,
  future,
  today,
  at,
  hypotheses,
  onChange,
}: {
  dates: string[]
  future: string[]
  today: string
  at: string | null
  hypotheses: string[]
  onChange: (d: string | null) => void
}) {
  const stops = useMemo(() => {
    const base = sliderStops(dates, today, future)
    // Une date venue de l'adresse hors des arrêts proposés garde sa place sur le curseur
    if (!at || base.includes(at)) return base
    const i = base.findIndex((d) => (d ?? today) > at)
    return i < 0 ? [...base, at] : [...base.slice(0, i), at, ...base.slice(i)]
  }, [dates, today, future, at])
  const index = at ? stops.indexOf(at) : stops.indexOf(null)
  const mode = timeMode(at, today)
  const [playing, setPlaying] = useState(false)
  useEffect(() => {
    if (!playing) return
    const t = window.setTimeout(() => {
      if (index >= stops.length - 1) setPlaying(false)
      else onChange(stops[index + 1])
    }, 900)
    return () => window.clearTimeout(t)
  }, [playing, index, stops, onChange])
  if (stops.length < 2) return null
  const label = sliderLabel(at, today)
  const first = stops[0]
  const last = stops[stops.length - 1]
  return (
    <div
      className={cn(
        'flex flex-wrap items-center gap-3 rounded-ui border px-4 py-2',
        mode === 'past' ? 'border-swell/50 bg-swell/8' : mode === 'future' ? 'border-accent/50 bg-accent-soft/40' : 'border-line bg-surface',
      )}
    >
      <span className="text-[length:var(--sl-text-small)] font-semibold whitespace-nowrap">{tr('Portefeuille {label}', { label })}</span>
      <Button
        size="sm"
        variant="ghost"
        aria-label={playing ? tr('Arrêter le défilement') : tr('Faire défiler les dates')}
        onClick={() => {
          if (!playing && index >= stops.length - 1) onChange(stops[0])
          setPlaying((p) => !p)
        }}
      >
        {playing ? '❚❚' : '▶'}
      </Button>
      <input
        type="range"
        min={0}
        max={stops.length - 1}
        value={Math.max(0, index)}
        aria-label={tr('Date du portefeuille : photos passées, aujourd’hui, projections')}
        aria-valuetext={label}
        onChange={(e) => {
          setPlaying(false)
          onChange(stops[Number(e.target.value)])
        }}
        className="min-w-[12rem] flex-1 accent-[var(--sl-accent)]"
      />
      <span className="text-[length:var(--sl-text-min)] text-muted whitespace-nowrap">
        {/* Avec l'année : la projection finit l'an prochain, « 31 oct. » seul se lisait comme passé (0.1.18) */}
        {first ? day(first) : tr('aujourd’hui')} → {last ? `${day(last)} (projection)` : tr('aujourd’hui')}
      </span>
      {mode === 'past' && (
        <span className="w-full text-[length:var(--sl-text-small)] text-muted">{tr('Météo, avancement, montants et dates de ce lundi-là ; la charge et les écarts restent ceux du jour.')}</span>
      )}
      {mode === 'future' && at && (
        <div className="flex w-full flex-col gap-1" role="status">
          <p className="m-0 font-semibold">{projectionTitle(at)}</p>
          <p className="m-0 text-[length:var(--sl-text-small)] text-muted">{tr('Un calcul d’après le planning de chaque projet, pas une prévision : avancement, retard, dates protégées et météo sont projetés ; montants, charge et droits restent ceux du jour.')}</p>
          {hypotheses.length > 0 && (
            <details className="text-[length:var(--sl-text-small)]">
              <summary className="cursor-pointer text-accent">{tr('Hypothèses de la projection')}</summary>
              <ul className="m-0 mt-1 flex flex-col gap-1 pl-5 text-muted">
                {hypotheses.map((h) => (
                  <li key={h}>{h}</li>
                ))}
              </ul>
            </details>
          )}
        </div>
      )}
      {mode !== 'today' && (
        <Button size="sm" variant="secondary" onClick={() => onChange(null)}>{tr('Revenir à aujourd’hui')}</Button>
      )}
    </div>
  )
}

/** Enregistre les réglages de la carte dans les favoris de la personne, sous un nom. */
function SaveView({ query, onClose }: { query: string; onClose: () => void }) {
  const qc = useQueryClient()
  const [name, setName] = useState('')
  const validate = (): Issue[] => (name.trim() ? [] : [{ field: 'name', text: tr('Le nom de la vue est à renseigner') }])
  const submit = async () => {
    const list = await api.favorites.add('map', null, { name: name.trim(), query })
    qc.setQueryData(['favorites'], list)
    toast.success(tr('Vue « {trim} » ajoutée à vos favoris', { trim: name.trim() }))
  }
  return (
    <FormShell
      variant="center"
      onClose={onClose}
      title={tr('Enregistrer la vue')}
      description={tr('Regroupements, taille, couleur et affichage : elle s’ouvrira depuis vos favoris, sur tous vos appareils.')}
      validate={validate}
      onSubmit={submit}
      submitLabel={tr('Enregistrer la vue')}
    >
      <Field name="name" label={tr('Nom de la vue')} required>
        {(id, hint, invalid) => <Input id={id} maxLength={80} value={name} onChange={(e) => setName(e.target.value)} placeholder={tr('Par thème puis méthode')} aria-describedby={hint} aria-invalid={invalid} aria-required />}
      </Field>
    </FormShell>
  )
}

/** « dans 3 directions », « dans 1 entité », « dans 2 zones » : la phrase d'arrivée du Panorama. */
function zonesText(m: number, noun: 'direction' | 'entity' | 'zone'): string {
  const words = {
    direction: m > 1 ? tr(' dans {m} directions', { m }) : tr(' dans {m} direction', { m }),
    entity: m > 1 ? tr(' dans {m} entités', { m }) : tr(' dans {m} entité', { m }),
    zone: m > 1 ? tr(' dans {m} zones', { m }) : tr(' dans {m} zone', { m }),
  }
  return words[noun]
}
