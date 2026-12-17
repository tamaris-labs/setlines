import type { MapData, MapProject, Weather } from '../../api'
import { WeatherIcon, weatherLabel } from '../../components/WeatherIcon'
import { CodeMark } from '../../components/ui/CodeMark'
import { coded } from '../../lib/codes'
import { LockIcon } from './PortfolioPage'
import { buildTree, consolidate, type MapNode } from '../../lib/indicators'
import { synthesis, timeline, type TimelineRow } from '../../lib/overview'
import { euros } from '../../lib/format'
import { weeks } from '../../lib/peak'
import { projectPath } from '../../lib/router'
import { cn } from '../../lib/cn'
import { tr } from '../../lib/i18n'
import { asideOf, asideText, groupCount, inProgress } from '../../lib/portfolioCount'
import { shownLink } from '../../lib/modules'
import { workshopHref, dashboardWorkshop } from '../../lib/decisionContext'

/**
 * Synthèse du portefeuille (#303, #307, décision D-30 C) : ce qu'un directeur lit en trente
 * secondes. Les projets par direction en tuiles colorées, « Où regarder » et la frise des premiers
 * projets par rang, avec la ligne d'aujourd'hui. Depuis la 0.1.18 (revue du design, accueil
 * unique), elle vit dans « Mon portefeuille » du tableau de bord, sans ses quatre chiffres, que la
 * phrase d'état et les compteurs disent déjà ; la Vue d'ensemble garde la carte, le tableau et les
 * sites.
 */

const TILE: Record<Weather | 'masked', string> = {
  calm: 'border-calm/60 bg-calm/12 hover:bg-calm/20',
  swell: 'border-swell/60 bg-swell/16 hover:bg-swell/24',
  rough: 'border-rough/60 bg-rough/16 hover:bg-rough/24',
  masked: 'border-line-strong bg-sunken',
}
const BAR: Record<Weather | 'masked', string> = {
  calm: 'border-calm bg-calm/16',
  swell: 'border-swell bg-swell/20',
  rough: 'border-rough bg-rough/20',
  masked: 'border-line-strong bg-sunken',
}
const FILL: Record<Weather | 'masked', string> = { calm: 'bg-calm', swell: 'bg-swell', rough: 'bg-rough', masked: 'bg-line-strong' }
const TONE = { rough: 'bg-rough', swell: 'bg-swell', calm: 'bg-calm', neutral: 'bg-line-strong' } as const

/** Tuiles affichées par direction avant « Et N autres projets ». */
const PER_ROW = 11
const PER_PHONE = 3

export function OverviewSynthesis({ data, onOpenGroup, hidden = new Set(), canArbitrate = true, figures = true, only }: { data: MapData; onOpenGroup: (key: string) => void; hidden?: Set<string>; canArbitrate?: boolean; /** Les quatre chiffres en tête */ figures?: boolean; /** Une seule partie : les directions avec « Où regarder », ou la frise */ only?: 'groups' | 'timeline' }) {
  // Un module masqué (#327) : le chiffre reste, sans lien vers son écran
  const to = (link: string) => shownLink(link, hidden) ?? undefined
  // Atelier et Arbitrage : pas de lien vers un écran fermé à la personne (audit DGS, C13)
  const toPeak = (link: string) => (canArbitrate ? to(link) : undefined)
  const tree = buildTree(data, 'org')
  // Règle unique (D-22, #302) : les chiffres portent sur les projets en cours, le reste dit à côté
  const current = tree.leaves.filter(inProgress)
  const s = synthesis(current, data.today)
  const ind = consolidate(current)
  // Un seul budget invisible ne masque plus tout : le total des montants vus, dit « sur N projets » (audit pilote)
  const partial = ind.budgetPlanned === null && ind.budgetSeen.projects > 0
  const amount = partial ? ind.budgetSeen.planned : ind.budgetPlanned
  // L'atelier s'ouvre avec son origine et les projets du signal, comme depuis la carte (audit pilote, C21)
  const workshop = workshopHref(dashboardWorkshop(current.filter((p) => p.protected_risk).map((p) => p.id), data.today))
  const groups = tree.children.length ? tree.children : [tree]
  const rows = timeline(tree.leaves, data.today)

  return (
    <div className="flex min-w-0 flex-col gap-6">
      {figures && <section aria-label={tr('Chiffres du portefeuille')} className="grid grid-cols-4 gap-px border-y border-line border-t-2 border-t-ink bg-line max-lg:grid-cols-2">
        <Figure href="#/" value={String(s.count)} label={[tr('projets en cours'), asideText({ ...asideOf(tree.leaves), hidden: data.hidden })].filter(Boolean).join(', ')} />
        <Figure
          href="#/?meteo=rough"
          value={
            <span className="flex items-center gap-4">
              <span className="flex items-center gap-1.5 text-rough"><WeatherIcon weather="rough" size={18} />{s.rough}</span>
              <span className="flex items-center gap-1.5 text-swell"><WeatherIcon weather="swell" size={18} />{s.swell}</span>
            </span>
          }
          label={tr('en grosse mer · en houle')}
        />
        <Figure href={toPeak(workshop)} value={String(s.protectedRisk)} tone={s.protectedRisk ? 'text-rough' : undefined} label={s.protectedRisk === 1 ? tr('date protégée menacée') : tr('dates protégées menacées')} />
        <Figure
          href={to('#/plan')}
          value={amount === null ? '—' : euros(amount)}
          label={
            amount === null
              ? tr('montants réservés aux responsables et pilotes')
              : partial
                ? tr('prévus sur les {n} projets dont vous voyez les montants', { n: ind.budgetSeen.projects })
                : tr('prévus · {committed} % engagés · {progress} % d’avancement', {
                  committed: ind.budgetPlanned ? Math.round(((ind.budgetCommitted ?? 0) / ind.budgetPlanned) * 100) : 0,
                  progress: ind.progress,
                })
          }
        />
      </section>}

      {only !== 'timeline' && <div className="flex flex-wrap items-start gap-7">
        <section aria-labelledby="overview-groups" className="min-w-0 flex-[999_1_560px]">
          <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1 border-b border-line pb-2">
            <h2 id="overview-groups" className="m-0 text-[length:var(--sl-card-title)] font-display-style">{tr('Projets par direction')}</h2>
            <span className="text-[length:var(--sl-text-small)] text-muted">{tr('Largeur : budget · couleur : état de la mer')}</span>
          </div>
          {groups.map((g) => (
            <GroupRow key={g.key} group={g} onOpen={() => onOpenGroup(g.key)} />
          ))}
          <Legend masked={tree.leaves.some((p) => p.masked)} />
        </section>

        {/* Sur téléphone, « Où regarder » passe juste sous les chiffres, en quatre cartes */}
        <aside aria-labelledby="overview-where" className="min-w-0 max-w-[360px] flex-[1_1_280px] max-lg:order-first max-lg:max-w-none">
          <h2 id="overview-where" className="m-0 border-b border-line pb-2 text-[length:var(--sl-card-title)] font-display-style">{tr('Où regarder')}</h2>
          <ul className="m-0 list-none p-0 max-lg:mt-2 max-lg:grid max-lg:grid-cols-2 max-lg:gap-2">
            <Where
              tone={s.protectedRisk ? 'rough' : 'calm'}
              title={tr('Délais')}
              href={toPeak(workshop)}
              link={tr('Atelier')}
              detail={[
                tr('dates protégées menacées : {n}', { n: s.protectedRisk }),
                ind.delayMean !== null ? (s.protectedRisk ? tr('écart moyen au plan validé : {weeks}', { weeks: weeks(Math.round(ind.delayMean)) }) : tr('écart moyen {weeks}', { weeks: weeks(Math.round(ind.delayMean)) })) : null,
              ]}
            />
            <Where
              tone={amount === null ? 'neutral' : s.overBudget ? 'swell' : 'calm'}
              title={tr('Budget')}
              href={s.overBudget ? '#/?budget=depasse' : to('#/plan')}
              link={s.overBudget ? tr('Projets au-delà du prévu') : tr('Plan pluriannuel')}
              detail={
                amount === null
                  ? [tr('montants réservés aux responsables et pilotes')]
                  : [
                      partial ? tr('{amount} prévus sur {n} projets', { amount: euros(amount), n: ind.budgetSeen.projects }) : tr('{amount} prévus', { amount: euros(amount) }),
                      tr('{n} projet{v} au-delà du prévu', { n: s.overBudget, v: s.overBudget > 1 ? 's' : '' }),
                    ]
              }
            />
            <Where
              tone="neutral"
              title={tr('Charge')}
              href={toPeak('#/peak')}
              link={tr('Arbitrage')}
              detail={[tr('{left} jours de travail restants sur {total} prévus au planning', { left: Math.round(ind.effortLeft), total: Math.round(ind.effortTotal) })]}
            />
            <Where
              tone={s.risksHigh ? 'rough' : s.risksModerate ? 'swell' : 'calm'}
              title={tr('Risques')}
              href={to('#/carte?v=carte&c=risk')}
              link={tr('Carte des risques')}
              detail={
                s.risksVisible
                  ? [tr('{n} projet{v} à risque fort ou critique', { n: s.risksHigh, v: s.risksHigh > 1 ? 's' : '' })]
                  : [tr('risques réservés aux responsables et pilotes')]
              }
            />
          </ul>
        </aside>
      </div>}

      {only !== 'groups' && rows.length > 0 && <Timeline rows={rows} today={data.today} />}
    </div>
  )
}

function Figure({ href, value, label, tone }: { href?: string; value: React.ReactNode; label: string; tone?: string }) {
  return (
    <a href={href} className="flex min-w-0 flex-col gap-1 bg-bg px-4 py-3.5 text-ink no-underline hover:bg-sunken max-lg:px-3 max-lg:py-2.5">
      <span className={cn('font-data text-[length:var(--sl-metric-value)] font-semibold leading-tight max-lg:text-[length:var(--sl-page-title)]', tone)}>{value}</span>
      <span className="text-[length:var(--sl-text-small)] leading-snug text-muted">{label}</span>
    </a>
  )
}

function GroupRow({ group, onOpen }: { group: MapNode; onOpen: () => void }) {
  // Même règle que l'en-tête : le compte et le montant portent sur les projets en cours, le reste est dit à côté (N7).
  // Les cartes aussi : un projet en préparation n'y figure plus quand le total l'exclut (contre-vérification 0.2.1)
  const { current, aside } = groupCount(group.leaves)
  const leaves = [...current].sort((a, b) => (b.budget_planned ?? 0) - (a.budget_planned ?? 0) || (a.rank ?? 999) - (b.rank ?? 999))
  const total = leaves.reduce((n, p) => n + (p.budget_planned ?? 0), 0)
  const shown = leaves.length > PER_ROW + 1 ? leaves.slice(0, PER_ROW) : leaves
  const rest = leaves.length - shown.length
  const phoneRest = leaves.length > PER_PHONE + 1 ? leaves.length - PER_PHONE : 0
  const budget = consolidate(current).budgetPlanned
  const asideLabel = asideText(aside)
  return (
    <div className="grid grid-cols-[150px_minmax(0,1fr)] items-start gap-3 border-b border-line py-2.5 max-lg:grid-cols-1">
      <div className="flex min-w-0 flex-col gap-0.5 pt-0.5">
        {/* Le nom ouvre la direction sur la carte (audit pilote, C21 : le scénario suppose ce clic) */}
        <button type="button" onClick={onOpen} className="min-h-[var(--sl-target-min)] text-left font-semibold leading-snug text-ink hover:text-accent hover:underline">{group.name}</button>
        <span className="text-[length:var(--sl-text-small)] leading-snug text-muted">
          {tr('{n} projet{v}', { n: current.length, v: current.length > 1 ? 's' : '' })}
          {budget !== null && ` · ${euros(budget)}`}
          {asideLabel && <span className="block">{asideLabel}</span>}
        </span>
      </div>
      <ul className="m-0 grid list-none grid-cols-6 gap-1 p-0 max-lg:grid-cols-2">
        {shown.map((p, i) => (
          <ProjectTile key={p.id} project={p} hideOnPhone={phoneRest > 0 && i >= PER_PHONE} wide={total > 0 && leaves.length >= 4 && (p.budget_planned ?? 0) / total >= 0.3} />
        ))}
        {/* Sur téléphone, trois tuiles par direction, puis le lien vers la carte */}
        {phoneRest > 0 && <More n={phoneRest} onOpen={onOpen} className="lg:hidden" />}
        {rest > 0 && <More n={rest} onOpen={onOpen} className="max-lg:hidden" />}
      </ul>
    </div>
  )
}

function More({ n, onOpen, className }: { n: number; onOpen: () => void; className: string }) {
  return (
    <li className={cn('min-w-0', className)}>
      <button type="button" onClick={onOpen} className="flex h-full min-h-16 w-full items-center rounded-ui-sm border border-dashed border-line-strong px-2 py-1.5 text-left text-[length:var(--sl-text-small)] text-accent hover:bg-sunken">
        {tr('Et {n} de plus', { n })}
      </button>
    </li>
  )
}

function ProjectTile({ project: p, wide, hideOnPhone }: { project: MapProject; wide: boolean; hideOnPhone: boolean }) {
  const look = p.masked || !p.weather ? 'masked' : p.weather
  // Mot long (« Renouvellement », « Authentification ») : une taille plus petite plutôt qu'un mot
  // coupé au milieu sans trait d'union (étude du design 0.3.0, § 3.5)
  const long = !p.masked && longestWord(p.name) > 12
  const body = (
    <>
      <span className={cn('line-clamp-2 font-semibold leading-tight hyphens-auto [overflow-wrap:anywhere]', long && 'text-[length:var(--sl-text-min)]')}>
        {p.masked && <LockIcon size={12} />} {p.masked ? tr('Projet confidentiel') : p.name}{p.masked && <span className="sr-only">{' '}{tr('(réservé à son équipe)')}</span>}
      </span>
      <span className="flex items-center justify-between gap-1.5 text-[length:var(--sl-text-min)] leading-tight">
        <span className="flex min-w-0 items-center gap-1 truncate font-semibold" style={p.weather ? { color: `var(--sl-${p.weather})` } : undefined}>
          {p.weather && <WeatherIcon weather={p.weather} size={16} />}
          {/* Tuile étroite : le pictogramme seul, le mot reste lu par les lecteurs d'écran */}
          <span className="sr-only @min-[8.5rem]:not-sr-only @min-[8.5rem]:truncate">{p.weather ? weatherLabel[p.weather] : tr('confidentiel')}</span>
        </span>
        {p.budget_planned !== null && <span className="shrink-0 font-data text-muted">{euros(p.budget_planned)}</span>}
      </span>
    </>
  )
  const box = cn('@container flex h-full min-h-16 min-w-0 flex-col justify-between gap-1.5 overflow-hidden rounded-ui-sm border border-l-4 px-2 py-1.5 text-ink no-underline', TILE[look])
  return (
    <li className={cn('min-w-0', wide && 'col-span-2', hideOnPhone && 'max-lg:hidden')}>
      {p.masked ? <div className={box} title={tr('Projet confidentiel, réservé à son équipe')}>{body}</div> : <a href={projectPath(p.id)} className={box} title={p.name}>{body}</a>}
    </li>
  )
}

/** « Confidentiel : montant seul » seulement à qui voit un projet masqué (N13, 0.1.17) */
function Legend({ masked }: { masked: boolean }) {
  return (
    <div className="mt-2.5 flex flex-wrap gap-x-4 gap-y-1.5 text-[length:var(--sl-text-small)] text-muted">
      {(['calm', 'swell', 'rough'] as const).map((w) => (
        <span key={w} className="flex items-center gap-1.5"><WeatherIcon weather={w} size={16} />{weatherLabel[w]}</span>
      ))}
      {masked && <span className="flex items-center gap-1.5"><LockIcon size={12} />{tr('Confidentiel : montant seul')}</span>}
    </div>
  )
}

function Where({ tone, title, href, link, detail }: { tone: keyof typeof TONE; title: string; href?: string; link: string; detail: (string | null)[] }) {
  return (
    <li className="border-b border-line max-lg:border-b-0">
      <a
        href={href}
        className="grid grid-cols-[12px_minmax(0,1fr)] gap-x-3 gap-y-0.5 py-3 text-ink no-underline hover:bg-sunken/60 max-lg:h-full max-lg:gap-x-2 max-lg:rounded-ui-sm max-lg:border max-lg:border-line max-lg:px-2.5 max-lg:py-2"
      >
        <span aria-hidden="true" className={cn('row-span-2 mt-1.5 size-3 rounded-full max-lg:size-2.5', TONE[tone])} />
        <span className="flex items-baseline justify-between gap-2">
          <span className="font-semibold leading-snug">{title}</span>
          {href && (
            <span className="whitespace-nowrap text-[length:var(--sl-text-small)] text-accent">
              <span className="max-lg:sr-only">{link} </span>→
            </span>
          )}
        </span>
        {/* Sur téléphone, le premier repère seul : la carte reste courte */}
        <span className="text-[length:var(--sl-text-small)] leading-snug text-muted">
          {detail.filter(Boolean).map((d, i) => (
            <span key={i} className={cn(i > 0 && 'max-lg:hidden')}>{i > 0 && ' · '}{d}</span>
          ))}
        </span>
      </a>
    </li>
  )
}

function Timeline({ rows, today }: { rows: TimelineRow[]; today: string }) {
  const first = rows[0].window
  const todayAt = `${(first.todayAt * 100).toFixed(2)}%`
  return (
    <section aria-labelledby="overview-timeline">
      <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1 border-b border-line pb-2">
        <h2 id="overview-timeline" className="m-0 text-[length:var(--sl-card-title)] font-display-style">{tr('Frise du portefeuille')}</h2>
        <span className="text-[length:var(--sl-text-small)] text-muted">{tr('Premiers projets par rang · barre remplie selon l’avancement')}</span>
      </div>
      <div className="mt-2.5 overflow-x-auto" role="region" tabIndex={0} aria-label={tr('Frise du portefeuille')}>
        <div className="min-w-[680px] max-lg:min-w-0">
          <div className="grid h-6 grid-cols-[240px_minmax(0,1fr)] max-lg:grid-cols-1">
            <span className="max-lg:hidden" />
            <div className="relative">
              {/* Centrée sur la ligne du jour, sauf près du bord gauche où elle serait coupée */}
              <span
                className={cn(
                  'absolute top-0 whitespace-nowrap rounded-ui-sm bg-accent px-1.5 py-0.5 text-[length:var(--sl-text-min)] font-semibold leading-tight text-accent-ink',
                  first.todayAt > 0.1 && '-translate-x-1/2',
                )}
                style={{ left: todayAt }}
              >
                {tr('Aujourd’hui')}<span className="sr-only"> {today}</span>
              </span>
            </div>
          </div>
          <div className="grid grid-cols-[240px_minmax(0,1fr)] max-lg:grid-cols-1 border-b border-line" aria-hidden="true">
            <span className="max-lg:hidden" />
            <div className="grid text-[length:var(--sl-text-min)] leading-snug text-muted" style={{ gridTemplateColumns: `repeat(${first.months.length}, minmax(0, 1fr))` }}>
              {first.months.map((m, i) => (
                <span key={`${i}-${m}`} className={cn('overflow-hidden whitespace-nowrap border-l border-line pb-1 pl-1', i === 0 && 'font-semibold text-ink', i % 2 === 1 && 'max-lg:invisible')}>{m}</span>
              ))}
            </div>
          </div>
          <ol className="m-0 list-none p-0">
            {rows.map((r) => (
              <li key={r.id} className="grid h-9 max-lg:h-auto max-lg:pt-1.5 grid-cols-[240px_minmax(0,1fr)] max-lg:grid-cols-1 items-center border-b border-sunken">
                <span className="grid grid-cols-[22px_minmax(0,1fr)_14px] items-center gap-2 pr-3 max-lg:pr-0">
                  <span className="text-right font-data text-muted">{r.rank}</span>
                  {r.masked ? (
                    <span className="truncate text-muted">{tr('Projet confidentiel')}</span>
                  ) : (
                    <a href={projectPath(r.id)} className="truncate font-medium text-ink no-underline hover:text-accent hover:underline" title={coded(r)}><CodeMark code={r.code} />{r.name}</a>
                  )}
                  {r.protectedRisk ? <span role="img" aria-label={tr('date protégée menacée')} title={tr('date protégée menacée')} className="size-2.5 rotate-45 bg-rough" /> : <span />}
                </span>
                <div className="relative h-9 bg-no-repeat max-lg:h-6" style={{ backgroundImage: 'linear-gradient(var(--sl-accent), var(--sl-accent))', backgroundSize: '2px 100%', backgroundPosition: `${todayAt} 0` }}>
                  {r.bar ? (
                    <div
                      className={cn('absolute top-3 max-lg:top-1.5 h-3 overflow-hidden rounded-full border', BAR[r.look])}
                      style={{ left: `${r.bar.from * 100}%`, width: `${Math.max(r.bar.to - r.bar.from, 0.004) * 100}%` }}
                      title={r.label}
                    >
                      <div className={cn('h-full', FILL[r.look])} style={{ width: `${r.progress}%` }} />
                    </div>
                  ) : (
                    <span className="absolute left-[4%] top-2.5 max-lg:top-1 text-[length:var(--sl-text-min)] leading-tight text-muted">{r.masked ? tr('Dates non communiquées') : tr('Sans dates')}</span>
                  )}
                </div>
              </li>
            ))}
          </ol>
        </div>
      </div>
      <p className="m-0 mt-2 flex items-center gap-1.5 text-[length:var(--sl-text-small)] text-muted">
        <span aria-hidden="true" className="inline-block size-2.5 rotate-45 bg-rough" />{tr('date protégée menacée')}
      </p>
    </section>
  )
}

/** Longueur du plus long mot d'un nom (tuiles de la carte) */
function longestWord(name: string): number {
  return Math.max(0, ...name.split(/[\s/-]+/).map((w) => w.length))
}
