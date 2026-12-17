import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { useLayoutEffect, useMemo, useRef, useState, type CSSProperties } from 'react'

import { api, type PlanConfidence, type Weather } from '../../api'
import { WeatherIcon, weatherLabel } from '../../components/WeatherIcon'
import { Badge } from '../../components/ui/Badge'
import { ToggleButton } from '../../components/ui/Button'
import { HelpHint } from '../../components/ui/Card'
import { Card } from '../../components/ui/Card'
import { CodeMark } from '../../components/ui/CodeMark'
import { coded } from '../../lib/codes'
import { Segmented } from '../../components/ui/Tabs'
import { toast } from '../../components/ui/toast'
import { cn } from '../../lib/cn'
import { day } from '../../lib/format'
import { Select } from '../../components/ui/Field'
import {
  approxDate,
  columns,
  rollingColumns,
  datePosition,
  cycleReviewLabel,
  cycleStart,
  review,
  confidenceDefinition,
  confidenceLabel,
  planCoverage,
  planTotals,
  sectionLabel,
  sectionMeaning,
  sections,
  shortAmount,
  span,
  yearSpans,
  type Column,
  type GroupBy,
  type PlanRow,
  type Section,
} from '../../lib/plan'
import { PlanYears } from './PlanYears'
import { QueryState } from '../../components/ui/QueryState'
import { ScreenHeader } from '../../components/ui/ScreenHeader'
import { placeLabels } from '../../lib/milestoneLabels'
import { tr } from '../../lib/i18n'
import { pptxShown } from '../../lib/extensions'
import { useHidden } from '../../lib/modules'
import { useMe } from '../../lib/session'

/** Largeur de la colonne des noms : un jeton, plus large sur grand écran (revue du design, 0.1.18) */
const NAME_W = 'var(--sl-plan-name-w)'

interface PlacedMilestone {
  date: string
  label: string
  computed?: boolean
  at: number
}

/** Hauteur d'un rang d'étiquettes de jalons, en em de la ligne. */
const MILESTONE_ROW_EM = 1.6

/**
 * Étiquettes des jalons du plan (#149) : réparties sur plusieurs rangs quand elles se
 * chevaucheraient. La largeur de la frise et la taille du texte sont mesurées, la largeur de
 * chaque étiquette estimée (lib/milestoneLabels).
 */
/** Jalon calculé par le serveur (mi-mandat, mi-parcours) : nommé dans la langue de l'écran (0.1.13) */
const milestoneLabel = (m: { label: string; computed?: boolean }) =>
  !m.computed ? m.label : m.label === 'Mi-mandat' ? tr('Mi-mandat') : m.label === 'Mi-parcours' ? tr('Mi-parcours') : m.label

function MilestoneLabels({ milestones }: { milestones: PlacedMilestone[] }) {
  const ref = useRef<HTMLDivElement>(null)
  const [box, setBox] = useState({ width: 700, font: 12 })
  useLayoutEffect(() => {
    const el = ref.current
    if (!el) return
    const measure = () => setBox({ width: el.clientWidth || 700, font: parseFloat(getComputedStyle(el).fontSize) || 12 })
    measure()
    const observer = new ResizeObserver(measure)
    observer.observe(el)
    return () => observer.disconnect()
  }, [])
  // Inter : un caractère fait en moyenne un peu plus de la moitié de la taille du texte
  const layout = placeLabels(
    milestones.map((m) => ({ key: m.date, at: m.at, text: milestoneLabel(m) })),
    box.width,
    { charPx: box.font * 0.6, markPx: box.font * 1.3 },
  )
  const byKey = new Map(layout.labels.map((l) => [l.key, l]))
  return (
    <div ref={ref} className="relative" style={{ height: `${layout.rows * MILESTONE_ROW_EM}em` }}>
      {milestones.map((m) => {
        const placed = byKey.get(m.date)
        return (
          <span
            key={m.date}
            title={`${milestoneLabel(m)} · ${day(m.date)}${m.computed ? tr(' (calculé)') : ''}`}
            className={cn('absolute flex items-center gap-1 whitespace-nowrap text-accent', placed?.anchor === 'end' ? '-translate-x-full flex-row-reverse' : '-translate-x-1')}
            style={{ left: `${m.at * 100}%`, top: `${(placed?.row ?? 0) * MILESTONE_ROW_EM}em`, lineHeight: `${MILESTONE_ROW_EM}em` }}
          >
            <span aria-hidden="true">◆</span>
            {milestoneLabel(m)}
          </span>
        )
      })}
    </div>
  )
}

/** Style d'une barre : pleine si actée, bords estompés si planifiée, hachurée si envisagée. */
function barStyle(confidence: PlanConfidence, weather: Weather | null): CSSProperties {
  const color = weather ? `var(--sl-${weather})` : 'var(--sl-accent)'
  if (confidence === 'envisaged')
    return {
      background: tr('repeating-linear-gradient(135deg, {color} 0 4px, transparent 4px 8px)', { color }),
      border: tr('1px dashed {color}', { color }),
    }
  if (confidence === 'planned')
    return {
      background: color,
      opacity: 0.8,
      maskImage: tr('linear-gradient(90deg, transparent 0, #000 12px, #000 calc(100% - 12px), transparent 100%)'),
      WebkitMaskImage: tr('linear-gradient(90deg, transparent 0, #000 12px, #000 calc(100% - 12px), transparent 100%)'),
    }
  return { background: color }
}

function Track({ cols, children, tall }: { cols: Column[]; children?: React.ReactNode; tall?: boolean }) {
  return (
    <div className={cn('relative', tall ? 'h-9' : 'h-7')}>
      {cols.map((c, i) => (
        <span
          key={c.key}
          aria-hidden="true"
          className={cn('absolute inset-y-0 border-l border-line', c.far && 'bg-sunken/50', c.past && 'bg-sunken/30')}
          style={{ left: `${(i / cols.length) * 100}%`, width: `${100 / cols.length}%` }}
        />
      ))}
      {children}
    </div>
  )
}

function Amounts({ cols, budget }: { cols: Column[]; budget: Record<number, number> | null }) {
  if (!budget || !Object.keys(budget).length) return null
  return (
    <div className="relative h-4 text-[length:var(--sl-text-min)] text-muted font-data">
      {yearSpans(cols).map(
        (y) =>
          budget[y.year] !== undefined && (
            <span key={y.year} className="absolute truncate text-center" style={{ left: `${(y.from / cols.length) * 100}%`, width: `${((y.to - y.from) / cols.length) * 100}%` }}>
              {shortAmount(budget[y.year])}
            </span>
          ),
      )}
    </div>
  )
}

function Row({ row, cols, today, depth = 0 }: { row: PlanRow; cols: Column[]; today: string; depth?: number }) {
  const [open, setOpen] = useState(false)
  const bar = row.start && row.end ? span(row.start, row.end, cols) : null
  const then = row.then?.start_date && row.then.end_date ? span(row.then.start_date, row.then.end_date, cols) : null
  const slip = row.then?.end_date && row.end ? Math.round((Date.parse(row.end) - Date.parse(row.then.end_date)) / (7 * 864e5)) : 0
  const when = row.start && row.end ? `${approxDate(row.start, today)} → ${approxDate(row.end, today)}` : tr('dates à fixer')
  const title = [coded(row), when, confidenceLabel[row.confidence], row.weather ? weatherLabel[row.weather] : null, row.manager].filter(Boolean).join(' · ')
  return (
    <>
      <div className="grid items-center border-t border-line py-1" data-plan-row="">
        <div className="flex min-w-0 items-center gap-1.5 pr-3" style={{ paddingLeft: depth * 16 }}>
          {row.children.length > 0 ? (
            <button type="button" aria-expanded={open} aria-label={`${open ? tr('Replier') : tr('Déplier')} ${row.name}`} className="shrink-0 bg-transparent px-0.5 text-muted" onClick={() => setOpen(!open)}>
              {open ? '▾' : '▸'}
            </button>
          ) : (
            <span className="w-3 shrink-0" />
          )}
          {row.weather && <WeatherIcon weather={row.weather} size={16} />}
          <span className="flex min-w-0 flex-col">
            {row.href ? (
              <a href={row.href} className="truncate text-ink no-underline hover:text-accent" title={title}>
                <CodeMark code={row.code} />{row.name}
              </a>
            ) : (
              <span className="truncate text-muted" title={title}>
                {row.name}
              </span>
            )}
            <span className="truncate text-[length:var(--sl-text-min)] text-muted">
              {row.then !== undefined && row.kind === 'project' && (
                <span className={cn('mr-1 font-semibold', row.then === null ? 'text-accent' : slip > 0 ? 'text-swell' : 'text-calm')}>
                  {row.then === null ? tr('nouveau ·') : slip > 0 ? tr('+{slip} sem. ·', { slip }) : slip < 0 ? tr('{slip} sem. ·', { slip }) : ''}
                </span>
              )}
              {when}
              {row.total !== null && row.total !== undefined && row.total > 0
                ? row.budget && row.kind === 'project' && Object.values(row.budget).reduce((a, b) => a + b, 0) < row.total - 1
                  ? Object.values(row.budget).reduce((a, b) => a + b, 0) === 0
                    ? tr(' · {shortAmount}, non ventilé', { shortAmount: shortAmount(row.total) })
                    : tr(' · {shortAmount}, {shortAmount2} ventilés', { shortAmount: shortAmount(row.total), shortAmount2: shortAmount(Object.values(row.budget).reduce((a, b) => a + b, 0)) })
                  : ` · ${shortAmount(row.total)}`
                : ''}
            </span>
          </span>
        </div>
        <div className="min-w-0">
          <Track cols={cols}>
            {then && (
              // Bilan : où était le projet à la date de comparaison (contour pointillé)
              <span
                aria-hidden="true"
                className="absolute top-1 h-5 rounded-full border border-dashed border-muted/70"
                style={{ left: `${(then.from / cols.length) * 100}%`, width: `${(then.width / cols.length) * 100}%` }}
              />
            )}
            {bar && (
              <a
                href={row.href ?? undefined}
                title={title}
                aria-label={title}
                className="absolute top-2 h-3 rounded-full hover:brightness-110"
                style={{ left: `${(bar.from / cols.length) * 100}%`, width: `${(bar.width / cols.length) * 100}%`, ...barStyle(row.confidence, row.weather) }}
              />
            )}
            {row.atRisk && bar && (
              <span
                aria-label={tr('Date protégée menacée')}
                className="absolute top-1.5 h-3 w-3 -translate-x-1/2 rotate-45 border-2 border-surface bg-rough"
                style={{ left: `${((bar.from + bar.width) / cols.length) * 100}%` }}
              />
            )}
          </Track>
          <Amounts cols={cols} budget={row.budget} />
        </div>
      </div>
      {open && row.children.map((c) => <Row key={c.id} row={c} cols={cols} today={today} depth={depth + 1} />)}
    </>
  )
}

function SectionBlock({ section, cols, today, sector }: { section: Section; cols: Column[]; today: string; sector: 'public' | 'private' }) {
  return (
    <section aria-labelledby={`plan-${section.key}`} className="flex flex-col">
      <div className="grid items-end gap-0 border-t-2 border-line-strong pt-3 pb-1" data-plan-row="">
        <div className="flex flex-col pr-3">
          <h2 id={`plan-${section.key}`} className="m-0 text-[length:var(--sl-panel-title)] font-display-style">
            {sectionLabel(section.key, sector)}
          </h2>
          <span className="text-[length:var(--sl-text-min)] text-muted">{sectionMeaning(section.key, sector)}</span>
        </div>
        <Amounts cols={cols} budget={section.totals} />
      </div>
      {section.groups.map((g) => (
        <div key={g.name} className="flex flex-col">
          <p className="m-0 pt-2 text-[length:var(--sl-text-min)] font-semibold tracking-wide text-muted uppercase"><CodeMark code={g.code} />{g.name}</p>
          {g.rows.map((r) => (
            <Row key={r.id} row={r} cols={cols} today={today} />
          ))}
        </div>
      ))}
    </section>
  )
}

export function PlanPage() {
  // Bilan (lot CN) : comparer le plan à un lundi passé, d'après les photos hebdomadaires
  const [compare, setCompare] = useState('')
  const query = useQuery({ queryKey: ['roadmap', compare], queryFn: () => api.roadmap.get(compare || null), placeholderData: keepPreviousData })
  const [groupBy, setGroupBy] = useState<GroupBy>('theme')
  // Feuille de route glissante (E5, 0.3.0) : 12 ou 18 mois depuis le trimestre en cours
  const [horizon, setHorizon] = useState<'plan' | '12' | '18'>('plan')
  const [outside, setOutside] = useState(false)
  const [preprojects, setPreprojects] = useState(true)
  const [busy, setBusy] = useState(false)
  const hidden = useHidden(useMe().data)
  const view = query.data
  const cols = useMemo(() => (!view ? [] : horizon === 'plan' ? columns(view.plan.start, view.plan.end, view.today) : rollingColumns(view.today, horizon === '12' ? 12 : 18)), [view, horizon])
  const list = useMemo(() => (view ? sections(view, { groupBy, outside, preprojects }) : []), [view, groupBy, outside, preprojects])
  if (!view)
    return (
      <QueryState query={query} shape="block" fallback={tr('Le plan n’a pas pu être chargé.')}>
        {() => null}
      </QueryState>
    )
  const totals = planTotals(list, view.confidential)
  const coverage = planCoverage(list, view.confidential)
  const sector = view.plan.sector
  const placed = list.some((s) => s.key === 'flagship' || s.key === 'structural')
  const bilan = view.compare_at ? review(list) : null
  const milestones = (view.plan.milestones ?? []).map((m) => ({ ...m, at: datePosition(m.date, cols) })).filter((m) => m.at !== null)
  const pastDates = (view.compare_dates ?? []).filter((d) => d < view.today)
  // Revue de fin de cycle (entreprise) ou bilan de mi-mandat (public), 0.8.2 : comparer au début du plan
  const cycle = cycleStart(view.compare_dates ?? [], view.plan.start, view.today)
  const cycleLabel = cycleReviewLabel(sector)

  const exportAs = async (format: 'pdf' | 'pptx') => {
    setBusy(true)
    try {
      const { exportPlan } = await import('../../lib/planExport')
      await exportPlan(format, { view, cols, list, totals })
      toast.success(format === 'pdf' ? tr('PDF prêt') : tr('PowerPoint prêt'))
    } catch (e) {
      toast.error((e as Error).message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="flex flex-col gap-5">
      <ScreenHeader
        title={tr('Plan pluriannuel')}
        secondary={[
          { label: busy ? tr('Export…') : tr('Exporter en PDF'), disabled: busy, onSelect: () => void exportAs('pdf'), group: 'export' as const },
          ...(pptxShown(hidden) ? [{ label: tr('Exporter en PowerPoint · Pro'), disabled: busy, onSelect: () => void exportAs('pptx'), group: 'export' as const }] : []),
        ]}
      >
        <p className="m-0 flex max-w-3xl flex-wrap items-center gap-x-2 text-muted max-lg:hidden">
          {view.plan.name}
          <HelpHint label={tr('Échelle du plan')}>
            {tr('Plus on s’éloigne, plus l’échelle s’élargit : trimestres jusqu’à {v}, puis semestres, puis années (≈ : planification indicative).', { v: Number(view.today.slice(0, 4)) + 1 })}
            {view.can_configure && view.plan.default && tr(' Nom et période se règlent dans Réglages.')}
          </HelpHint>
        </p>
      </ScreenHeader>

      <div className="flex flex-wrap items-center gap-2">
        <Segmented label={tr('Regrouper par')} value={groupBy} options={[['theme', tr('Axes')], ['portfolio', tr('Portefeuilles')]] as const} onChange={setGroupBy} />
        <Segmented label={tr('Période')} value={horizon} options={[['plan', tr('Tout le plan')], ['12', tr('12 mois')], ['18', tr('18 mois')]] as const} onChange={setHorizon} />
        <ToggleButton pressed={preprojects} onClick={() => setPreprojects(!preprojects)}>{tr('Préprojets')}</ToggleButton>
        <ToggleButton pressed={outside} onClick={() => setOutside(!outside)}>{tr('Hors plan')}</ToggleButton>
        {cycle && (
          <ToggleButton pressed={compare === cycle} onClick={() => setCompare(compare === cycle ? '' : cycle)}>{cycleLabel}</ToggleButton>
        )}
        {pastDates.length > 0 && (
          <label className="flex items-center gap-2 text-[length:var(--sl-text-small)] text-muted">{tr('Comparer au')}<Select value={compare} onChange={(e) => setCompare(e.target.value)} className="w-auto">
              <option value="">{tr('— (aucune comparaison)')}</option>
              {[...pastDates].reverse().map((d) => (
                <option key={d} value={d}>
                  {day(d)}
                </option>
              ))}
            </Select>
          </label>
        )}
        <span
          className="ml-auto flex flex-wrap items-center gap-3 text-[length:var(--sl-text-min)] text-muted"
          title={tr('Confiance de planification : la sûreté des dates de chaque ligne, calculée. Rien à voir avec l’engagé financier (commandes).')}
        >
          <span>{tr('Confiance de planification :')}</span>
          {(['committed', 'planned', 'envisaged'] as const).map((c) => (
            <span key={c} className="flex items-center gap-1.5" title={`${confidenceLabel[c]} : ${confidenceDefinition[c]}`}>
              <span className="inline-block h-2.5 w-8 rounded-full" style={barStyle(c, null)} />
              {confidenceLabel[c]}
            </span>
          ))}
        </span>
      </div>

      {bilan && view.compare_at && (
        <Card className="flex flex-col gap-2 px-5 py-4">
          <p className="m-0 font-semibold">{view.compare_at === cycle ? tr('{label} : depuis le {day}, début du cycle', { label: cycleLabel, day: day(view.compare_at) }) : tr('Bilan depuis le {day}', { day: day(view.compare_at) })}</p>
          <ul className="m-0 flex list-none flex-wrap gap-x-6 gap-y-1 p-0 text-[length:var(--sl-text-small)]">
            <li>
              <span className="font-data font-semibold">{bilan.compared}</span>{' '}{tr('projets suivis')}{bilan.added > 0 && (
                <>
                  , <span className="font-data font-semibold">{bilan.added}</span>{' '}{tr('arrivé{v} depuis', { v: bilan.added > 1 ? 's' : '' })}</>
              )}
            </li>
            <li>{tr('Avancement moyen')}{' '}<span className="font-data font-semibold text-calm">{tr('{v}{progressGain} pts', { v: bilan.progressGain >= 0 ? '+' : '', progressGain: bilan.progressGain })}</span>
            </li>
            <li className={bilan.slipped.length ? 'text-swell' : undefined}>
              {bilan.slipped.length ? (
                <>
                  <span className="font-data font-semibold">{bilan.slipped.length}</span>{' '}{bilan.slipped.length > 1 ? tr('fins repoussées (en moyenne +{meanSlip} sem.)', { meanSlip: bilan.meanSlip }) : tr('fin repoussée (en moyenne +{meanSlip} sem.)', { meanSlip: bilan.meanSlip })}</>
              ) : (
                tr('Aucune fin repoussée')
              )}
            </li>
            {bilan.budgetDelta !== null && (
              <li>
                {Math.abs(bilan.budgetDelta) < 1 ? (
                  tr('Budget prévu inchangé')
                ) : (
                  <>{tr('Budget prévu')}{' '}<span className="font-data font-semibold">{bilan.budgetDelta > 0 ? '+' : '−'}{shortAmount(Math.abs(bilan.budgetDelta))}</span>
                  </>
                )}
              </li>
            )}
          </ul>
          {bilan.slipped.length > 0 && <p className="m-0 text-[length:var(--sl-text-small)] text-muted">{tr('Plus forts glissements : {join}. Sur la frise, le contour pointillé montre la position à cette date.', { join: bilan.slipped.slice(0, 3).map((x) => tr('{name} (+{weeks} sem.)', { name: x.name, weeks: x.weeks })).join(', ') })}</p>}
        </Card>
      )}

      {!placed && (
        <Card className="px-5 py-4 text-muted">{tr('Aucun projet n\'est encore placé dans le plan. Depuis la fiche d\'un projet, choisissez « Projet phare » ou « Structurant » ; en attendant, « Hors plan » montre tout.')}</Card>
      )}

      {/* Téléphone (0.3.1, lot 3) : un bloc par exercice, une ligne par projet ; la frise reste à l'ordinateur */}
      <PlanYears list={list} today={view.today} sector={sector} />
      <Card className="overflow-hidden max-sm:hidden">
        <div role="region" tabIndex={0} aria-label={tr('Plan, frise défilante')} className="overflow-x-auto px-5 py-4">
          <div className="relative sm:min-w-[960px]">
            {milestones.map((m) => (
              <span
                key={`line-${m.date}`}
                aria-hidden="true"
                className="pointer-events-none absolute top-0 bottom-0 z-[5] border-l border-dashed border-accent/50 max-sm:hidden"
                style={{ left: `calc(${NAME_W} + ${m.at} * (100% - ${NAME_W}))` }}
              />
            ))}
            <div className="sticky top-0 z-10 bg-surface">
              <div className="grid" data-plan-row="">
                <span className="text-[length:var(--sl-text-min)] text-muted">{totals ? <span title={tr('Montants saisis exercice par exercice sur chaque projet ; l’Arbitrage, lui, calcule le besoin à partir de la charge restante')}>{tr('Crédits ventilés par exercice')}</span> : ''}</span>
                <div className="relative h-6">
                  {yearSpans(cols).map((y) => (
                    <span
                      key={y.year}
                      className={cn('absolute border-l border-line-strong pl-1 font-semibold', y.year === Number(view.today.slice(0, 4)) && 'text-accent')}
                      style={{ left: `${(y.from / cols.length) * 100}%`, width: `${((y.to - y.from) / cols.length) * 100}%` }}
                    >
                      {/* Années lointaines : « ≈ » plutôt qu'un mot qui déborde sur la colonne voisine (UI-005) */}
                      {y.far && (
                        <span className="font-normal text-muted max-sm:hidden" aria-hidden="true">
                          ≈{' '}
                        </span>
                      )}
                      {/* Au téléphone, une année lointaine tient sur deux chiffres : « 29 » */}
                      {y.far ? (
                        <>
                          <span className="max-sm:hidden">{y.year}</span>
                          <span className="sm:hidden" aria-hidden="true">{String(y.year).slice(2)}</span>
                        </>
                      ) : (
                        y.year
                      )}
                      {y.far && <span className="sr-only">{tr('(indicatif)')}</span>}
                    </span>
                  ))}
                </div>
              </div>
              <div className="grid pb-1 text-[length:var(--sl-text-min)] text-muted" data-plan-row="">
                <span />
                <div className="relative h-5">
                  {cols.map((c, i) => (
                    <span key={c.key} className="absolute border-l border-line pl-1" style={{ left: `${(i / cols.length) * 100}%` }}>
                      {c.grain === 'year' ? '' : c.label.split(' ')[0]}
                    </span>
                  ))}
                </div>
              </div>
              {milestones.length > 0 && (
                <div className="grid border-t border-line py-1 text-[length:var(--sl-text-min)]" data-plan-row="">
                  <span className="text-muted">{sector === 'private' ? tr('Jalons du plan') : tr('Jalons du mandat')}</span>
                  <MilestoneLabels milestones={milestones as PlacedMilestone[]} />
                </div>
              )}
              {totals && (
                <div className="grid border-t border-line py-1 font-semibold" data-plan-row="">
                  <span className="flex flex-col">{tr('Total du plan')}{view.confidential && (
                      <span className="text-[length:var(--sl-text-min)] font-normal text-muted">{tr('dont {v}', { v: view.confidential.count > 1 ? tr('{count} projets confidentiels', { count: view.confidential.count }) : tr('un projet confidentiel') })}</span>
                    )}
                  </span>
                  <Amounts cols={cols} budget={totals} />
                </div>
              )}
              {coverage && coverage.envelope > 0 && (
                <div className="border-t border-line py-1.5 text-[length:var(--sl-text-min)]">
                  <span className={cn(coverage.missing.length ? 'text-swell' : 'text-muted')}>{tr('Ventilé par exercice : {shortAmount} sur {shortAmount2} d\'enveloppes ({round} %)', { shortAmount: shortAmount(coverage.ventilated), shortAmount2: shortAmount(coverage.envelope), round: Math.round((100 * coverage.ventilated) / coverage.envelope) })}</span>
                  {coverage.missing.length > 0 && (
                    <details className="inline">
                      <summary className="ml-2 inline cursor-pointer text-accent">{tr('{length} projet{v} à ventiler', { length: coverage.missing.length, v: coverage.missing.length > 1 ? 's' : '' })}</summary>
                      <ul className="m-0 mt-1 list-none p-0 text-muted">
                        {coverage.missing.map((m) => (
                          <li key={m.id}>
                            <a href={`#/projets/${m.id}`} className="text-ink no-underline hover:text-accent">
                              <CodeMark code={m.code} />{m.name}
                            </a>{' '}
                            : {m.ventilated ? tr('{shortAmount} ventilés sur {shortAmount2}', { shortAmount: shortAmount(m.ventilated), shortAmount2: shortAmount(m.envelope) }) : tr('{shortAmount}, rien de ventilé', { shortAmount: shortAmount(m.envelope) })}
                          </li>
                        ))}
                      </ul>
                    </details>
                  )}
                </div>
              )}
            </div>
            <div className="flex flex-col gap-4">
              {list.map((s) => (
                <SectionBlock key={s.key} section={s} cols={cols} today={view.today} sector={sector} />
              ))}
            </div>
            {preprojects && view.preprojects.some((r) => !r.start) && (
              <p className="m-0 mt-3 text-[length:var(--sl-text-min)] text-muted">{(() => { const length = view.preprojects.filter((r) => !r.start).length; return tr(length > 1 ? '{length} préprojets sans date souhaitée ne figurent pas sur la frise : à compléter dans Demandes.' : '{length} préprojet sans date souhaitée ne figure pas sur la frise : à compléter dans Demandes.', { length }) })()}</p>
            )}
          </div>
        </div>
      </Card>
      <p className="m-0 flex flex-wrap items-center gap-2 text-[length:var(--sl-text-min)] text-muted">
        <Badge tone="rough">◆</Badge>{' '}{tr('date protégée menacée · Montants affichés selon vos droits · Le budget se lit par exercice, comme il se saisit.')}</p>
    </div>
  )
}
