import { useQuery } from '@tanstack/react-query'
import { useEffect, useId, useMemo, useRef, useState, type KeyboardEvent, type ReactNode } from 'react'

import { Related } from './Related'
import { CodeMark } from './ui/CodeMark'
import { isBlockText, RichLine, RichText } from './ui/RichText'
import { RichTextEditor } from './ui/RichTextEditor'
import { target } from '../lib/hashTarget'
import { api, type ProjectDetail, type Risk, type RiskCategory, type RiskInput, type RiskState, type RiskStrategy, type RiskZone } from '../api'
import { cn } from '../lib/cn'
import { day, localToday } from '../lib/format'
import { planPath, projectPath } from '../lib/router'
import {
  actionOverdue,
  categoryLabel,
  countsByCell,
  countsByZone,
  criticality,
  filtered,
  grid,
  hasResidual,
  impactLabel,
  LEVELS,
  moved,
  NO_FILTER,
  place,
  placeSentence,
  probabilityLabel,
  sameCell,
  stateLabel,
  strategyLabel,
  zoneLabel,
  zoneOf,
  zoneRange,
  ZONES,
  type Cell,
  type RiskFilter,
  riskGaps,
} from '../lib/risks'
import { ToComplete } from './ToComplete'
import { Detail } from './ui/Detail'
import type { useProject } from '../domains/projects/useProject'
import { Button, SectionAction } from './ui/Button'
import { Card } from './ui/Card'
import { ToggleButton } from './ui/ToggleButton'
import { ActionsButton, type Action } from './ui/ContextMenu'
import { EmptyState } from './ui/EmptyState'
import { Field, Input, RadioGroup, Select } from './ui/Field'
import { FormShell, mustSucceed } from './ui/FormShell'
import type { Issue } from '../lib/apiError'
import { Combobox } from './ui/Combobox'
import { tr } from '../lib/i18n'
import { shownLink, useHidden } from '../lib/modules'
import { useMe } from '../lib/session'

/**
 * Risques (rc.7, lot R1) : Projet › Gouvernance. La matrice probabilité × impact à
 * gauche, la liste filtrée à droite ; sur téléphone (sous lg), la liste d'abord et la matrice
 * résumée en compteurs par zone. Placer un risque : le glisser vers une case, les flèches du
 * clavier sur sa pastille, ou le menu « … » (Probabilité… / Impact…).
 */

// --- Teintes des zones : jetons de l'état de la mer, toujours avec le mot ---

export const zoneFill: Record<RiskZone, string> = {
  low: 'bg-calm/10',
  moderate: 'bg-swell/12',
  high: 'bg-rough/12',
  critical: 'bg-rough/25',
}
export const zoneText: Record<RiskZone, string> = {
  low: 'text-calm',
  moderate: 'text-swell',
  high: 'text-rough',
  critical: 'text-ink font-semibold',
}

export function ZoneBadge({ zone, value, className }: { zone: RiskZone; value?: number; className?: string }) {
  return (
    <span
      className={cn(
        // Du texte en couleur, comme les états des autres listes (rc.17)
        'inline-flex shrink-0 items-center gap-1 text-[length:var(--sl-text-min)] font-semibold leading-relaxed',
        zoneText[zone],
        zone === 'critical' && zoneFill.critical,
        className,
      )}
    >
      {zoneLabel[zone]}
      {value !== undefined && <span className="font-data">{value}</span>}
    </span>
  )
}

/** Cadre commun des matrices (projet et portefeuille) : axes nommés, seize cases. */
export function MatrixFrame({ label, children, overlay }: { label: string; children: (cell: Cell) => ReactNode; overlay?: ReactNode }) {
  return (
    <figure className="m-0 flex flex-col gap-2" aria-label={label}>
      <div className="grid grid-cols-[auto_minmax(0,1fr)] gap-2">
        <div className="flex items-center">
          <span className="text-[length:var(--sl-text-min)] text-muted [writing-mode:vertical-rl] rotate-180">{tr('Probabilité ↑')}</span>
        </div>
        <div className="grid grid-cols-[auto_minmax(0,1fr)] gap-x-2">
          <div className="grid grid-rows-4 gap-1">
            {[4, 3, 2, 1].map((p) => (
              <span key={p} className="flex items-center justify-end text-right text-[length:var(--sl-text-min)] leading-tight text-muted" title={probabilityLabel[p]}>
                {p}
                <span className="sr-only"> · {probabilityLabel[p]}</span>
              </span>
            ))}
          </div>
          <div className="relative grid aspect-square grid-cols-4 grid-rows-4 gap-1">
            {grid().map((cell) => (
              <div key={place(cell.probability, cell.impact)} className="min-h-0 min-w-0">
                {children(cell)}
              </div>
            ))}
            {overlay}
          </div>
          <span />
          <div className="grid grid-cols-4 gap-1 pt-1">
            {LEVELS.map((i) => (
              <span key={i} className="text-center text-[length:var(--sl-text-min)] text-muted" title={impactLabel[i]}>
                {i}
                <span className="sr-only"> · {impactLabel[i]}</span>
              </span>
            ))}
          </div>
        </div>
      </div>
      <figcaption className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1 pl-6 text-[length:var(--sl-text-min)] text-muted">
        <span>{tr('Impact →')}</span>
        <span className="flex flex-wrap gap-x-3 gap-y-1">
          {ZONES.map((z) => (
            <span key={z} className="flex items-center gap-1">
              <span aria-hidden="true" className={cn('inline-block size-[0.9em] rounded-ui-sm border border-line', zoneFill[z])} />
              {zoneLabel[z]} ({zoneRange[z]})
            </span>
          ))}
        </span>
      </figcaption>
    </figure>
  )
}

/** Flèche brut → résiduel, de centre de case à centre de case (grille carrée, 4 × 4). */
function ResidualArrows({ risks, focus }: { risks: Risk[]; focus: string | null }) {
  const marker = useId().replace(/:/g, '')
  const center = (p: number, i: number) => ({ x: i - 0.5, y: 4 - p + 0.5 })
  const arrows = risks.filter((r) => !r.closed && hasResidual(r) && !(r.residual_probability === r.probability && r.residual_impact === r.impact))
  if (!arrows.length) return null
  return (
    <svg aria-hidden="true" viewBox="0 0 4 4" className="pointer-events-none absolute inset-0 size-full text-ink">
      <defs>
        <marker id={marker} viewBox="0 0 10 10" refX="8" refY="5" markerWidth="5" markerHeight="5" orient="auto-start-reverse">
          <path d="M0 0L10 5L0 10z" fill="currentColor" />
        </marker>
      </defs>
      {arrows.map((r) => {
        const a = center(r.probability, r.impact)
        const b = center(r.residual_probability as number, r.residual_impact as number)
        const on = focus === r.id
        return (
          <g key={r.id} opacity={focus && !on ? 0.25 : 0.8}>
            <line x1={a.x} y1={a.y} x2={b.x} y2={b.y} stroke="currentColor" strokeWidth={on ? 0.05 : 0.03} strokeDasharray="0.08 0.06" markerEnd={`url(#${marker})`} />
            <circle cx={b.x} cy={b.y} r={0.14} fill="none" stroke="currentColor" strokeWidth={0.025} strokeDasharray="0.05 0.04" />
          </g>
        )
      })}
    </svg>
  )
}

type Actions = ReturnType<typeof useProject>

export function RisksPanel({ project: p, actions, edit }: { project: ProjectDetail; actions: Actions; edit: boolean }) {
  const [filter, setFilter] = useState<RiskFilter>(NO_FILTER)
  const [form, setForm] = useState<Risk | 'new' | null>(null)
  const [scale, setScale] = useState<{ risk: Risk; axis: 'probability' | 'impact' } | null>(null)
  const [focus, setFocus] = useState<string | null>(null)
  const [dragging, setDragging] = useState<string | null>(null)
  const [announce, setAnnounce] = useState('')
  // Après un déplacement au clavier : rendre le focus à la pastille, une fois dans sa nouvelle case
  const refocus = useRef<({ id: string } & Cell) | null>(null)
  const today = p.attention?.today ?? localToday()

  const open = p.risks.filter((r) => !r.closed)
  const list = filtered(p.risks, filter)
  // Numéro de pastille : le rang du risque ouvert par criticité, le même dans la matrice et la liste
  const number = useMemo(() => new Map(filtered(p.risks, NO_FILTER).map((r, n) => [r.id, n + 1])), [p.risks])
  const byCell = countsByCell(p.risks, filter.category)
  const zones = countsByZone(open.filter((r) => !filter.category || r.category === filter.category))
  const critical = open.filter((r) => r.zone === 'critical').length

  useEffect(() => {
    const want = refocus.current
    if (!want) return
    const r = p.risks.find((x) => x.id === want.id)
    if (!r || !sameCell(want, r)) return
    document.querySelector<HTMLElement>(`[data-risk-chip="${want.id}"]`)?.focus()
    refocus.current = null
  })

  const moveTo = async (r: Risk, cell: Cell): Promise<boolean> => {
    if (sameCell(cell, r)) return true
    const before = { probability: r.probability, impact: r.impact }
    setAnnounce(`${r.label} : ${placeSentence(cell.probability, cell.impact)}`)
    return actions.run(
      () => api.risk.patch(r.id, { probability: cell.probability, impact: cell.impact }),
      tr('Risque déplacé : {place} → {place2}', { place: place(before.probability, before.impact), place2: place(cell.probability, cell.impact) }),
      () => api.risk.patch(r.id, before),
    )
  }

  const onChipKey = (r: Risk, e: KeyboardEvent) => {
    const next = moved(r, e.key)
    if (!e.key.startsWith('Arrow')) return
    e.preventDefault()
    if (!edit || !next) return
    refocus.current = { id: r.id, ...next }
    moveTo(r, next)
  }

  const menu = (r: Risk): Action[] =>
    edit
      ? [
          { label: tr('Modifier…'), onSelect: () => setForm(r) },
          { label: tr('Probabilité…'), onSelect: () => setScale({ risk: r, axis: 'probability' }) },
          { label: tr('Impact…'), onSelect: () => setScale({ risk: r, axis: 'impact' }) },
          'separator',
          {
            label: r.closed ? tr('Rouvrir') : tr('Clore'),
            onSelect: () =>
              actions.run(() => api.risk.patch(r.id, { closed: !r.closed }), r.closed ? tr('Risque rouvert') : tr('Risque clos'), () => api.risk.patch(r.id, { closed: r.closed })),
          },
          {
            label: tr('Supprimer'),
            danger: true,
            onSelect: () =>
              actions.run(() => api.risk.remove(r.id), tr('Risque supprimé'), () =>
                api.project.addRisk(p.id, {
                  label: r.label,
                  probability: r.probability,
                  impact: r.impact,
                  residual_probability: r.residual_probability,
                  residual_impact: r.residual_impact,
                  owner_id: r.owner?.id ?? null,
                  category: r.category,
                  strategy: r.strategy,
                  state: r.state,
                  action: r.action,
                  due_date: r.due_date,
                  task_id: r.task?.id ?? null,
                }),
              ),
          },
        ]
      : []

  const chip = (r: Risk) => (
    <button
      key={r.id}
      type="button"
      data-risk-chip={r.id}
      draggable={edit}
      onDragStart={(e) => {
        e.dataTransfer.setData('text/plain', r.id)
        e.dataTransfer.effectAllowed = 'move'
        setDragging(r.id)
      }}
      onDragEnd={() => setDragging(null)}
      onKeyDown={(e) => onChipKey(r, e)}
      onFocus={() => setFocus(r.id)}
      onBlur={() => setFocus(null)}
      onMouseEnter={() => setFocus(r.id)}
      onMouseLeave={() => setFocus(null)}
      onClick={() => setFilter({ ...filter, cell: { probability: r.probability, impact: r.impact }, zone: null })}
      aria-label={`${r.code ? `${r.code} ` : ''}${r.label}, ${placeSentence(r.probability, r.impact)}${edit ? tr('. Flèches : déplacer dans la matrice') : ''}`}
      title={r.code ? `${r.code} ${r.label}` : r.label}
      className={cn(
        'relative z-10 inline-flex min-h-[var(--sl-target-min)] min-w-[var(--sl-target-min)] items-center justify-center rounded-full border border-line-strong bg-surface px-1 font-data text-[length:var(--sl-text-min)] text-ink',
        edit && 'cursor-grab active:cursor-grabbing',
        focus === r.id && 'border-ink',
        dragging === r.id && 'opacity-50',
      )}
    >
      {number.get(r.id)}
    </button>
  )

  const cellView = (cell: Cell) => {
    const here = byCell.get(place(cell.probability, cell.impact)) ?? []
    const zone = zoneOf(criticality(cell.probability, cell.impact))
    const active = sameCell(filter.cell, cell)
    return (
      <div
        onDragOver={(e) => {
          if (!edit || !dragging) return
          e.preventDefault()
          e.dataTransfer.dropEffect = 'move'
        }}
        onDrop={(e) => {
          e.preventDefault()
          const id = e.dataTransfer.getData('text/plain')
          const r = p.risks.find((x) => x.id === id)
          setDragging(null)
          if (r && edit) moveTo(r, cell)
        }}
        className={cn('relative flex size-full flex-col rounded-ui-sm border p-1', zoneFill[zone], active ? 'border-ink' : 'border-transparent', dragging && 'border-dashed border-line-strong')}
      >
        <ToggleButton
          variant="tile"
          pressed={active}
          onPressedChange={() => setFilter({ ...filter, cell: active ? null : cell, zone: null })}
          label={tr('{placeSentence} : {length} risque{v} ouvert{v2}. {v3}', { placeSentence: placeSentence(cell.probability, cell.impact), length: here.length, v: here.length > 1 ? 's' : '', v2: here.length > 1 ? 's' : '', v3: active ? tr('Retirer le filtre') : tr('Filtrer la liste') })}
          className={cn('flex w-full items-start justify-between gap-1 rounded-ui-sm text-left text-[length:var(--sl-text-min)] leading-tight hover:underline', zoneText[zone])}
        >
          {/* Le niveau se lit dans la teinte et la légende ; la case garde sa criticité */}
          <span className="sr-only">{zoneLabel[zone]}</span>
          <span className="ml-auto font-data">{criticality(cell.probability, cell.impact)}</span>
        </ToggleButton>
        <div className="flex flex-1 flex-wrap content-center items-center justify-center gap-0.5">{here.map(chip)}</div>
      </div>
    )
  }

  return (
    <Card className="flex flex-col">
      <div className="flex items-center justify-between gap-3 border-b border-line px-5 py-3">
        <div className="flex min-w-0 flex-col">
          <h2 className="m-0 text-[length:var(--sl-panel-title)] font-display-style">{tr('Risques')}</h2>
          <span className="text-[length:var(--sl-text-small)] text-muted">{tr('{length} ouvert{v}{v2} · matrice probabilité × impact', { length: open.length, v: open.length > 1 ? 's' : '', v2: critical ? tr(' · {critical} critique{v}', { critical, v: critical > 1 ? 's' : '' }) : '' })}</span>
        </div>
        {edit && <SectionAction word={tr('Risque')} full={tr('Ajouter un risque')} onClick={() => setForm('new')} />}
      </div>
      <p className="sr-only" aria-live="polite">
        {announce}
      </p>
      {p.risks.length === 0 ? (
        // Sans risque, une ligne plutôt qu'une matrice vide (revue UI/UX, 2.8)
        <EmptyState className="px-5 py-4" action={edit ? <Button size="sm" variant="secondary" onClick={() => setForm('new')}>{tr('Ajouter un risque')}</Button> : undefined}>
          {tr('Aucun risque ni point d\'attention identifié.')}
        </EmptyState>
      ) : (
        <div className="grid grid-cols-1 gap-x-8 gap-y-5 p-5 lg:grid-cols-[minmax(0,24rem)_minmax(0,1fr)] [&>*]:min-w-0">
          {/* Revue du design (0.1.18) : matrice réduite, la liste prend la place */}
          {/* Matrice : à gauche sur grand écran ; résumée en compteurs dans la liste au téléphone */}
          <div className="hidden flex-col gap-3 lg:flex">
            <MatrixFrame label={tr('Matrice des risques ouverts du projet')} overlay={<ResidualArrows risks={list} focus={focus} />}>
              {cellView}
            </MatrixFrame>
            {edit && <p className="m-0 text-[length:var(--sl-text-min)] text-hint">{tr('Glissez une pastille vers une case, ou sélectionnez-la et utilisez les flèches. Une case filtre la liste.')}</p>}
          </div>

          <div className="flex flex-col gap-3">
            <div className="flex flex-wrap items-center gap-2">
              {/* Téléphone : la matrice résumée, une zone filtre la liste */}
              <div className="flex flex-wrap gap-1.5 lg:hidden" role="group" aria-label={tr('Risques ouverts par zone')}>
                {ZONES.map((z) => (
                  <ToggleButton
                    key={z}
                    variant="tile"
                    pressed={filter.zone === z}
                    onPressedChange={() => setFilter({ ...filter, zone: filter.zone === z ? null : z, cell: null })}
                    className={cn(
                      'inline-flex items-center gap-1 rounded-full border px-2.5',
                      zoneFill[z],
                      zoneText[z],
                      filter.zone === z ? 'border-ink' : 'border-line',
                    )}
                  >
                    {zoneLabel[z]} <span className="font-data">{zones[z]}</span>
                  </ToggleButton>
                ))}
              </div>
              <Select
                aria-label={tr('Catégorie')}
                value={filter.category ?? ''}
                onChange={(e) => setFilter({ ...filter, category: (e.target.value || null) as RiskCategory | null })}
                className="w-auto"
              >
                <option value="">{tr('Toutes catégories')}</option>
                {(Object.keys(categoryLabel) as RiskCategory[]).map((c) => (
                  <option key={c} value={c}>
                    {categoryLabel[c]}
                  </option>
                ))}
              </Select>
              <label className="flex min-h-[var(--sl-target-min)] items-center gap-1.5 text-muted">
                <input type="checkbox" checked={filter.closed} onChange={(e) => setFilter({ ...filter, closed: e.target.checked })} />{tr('Afficher les clos')}</label>
              {(filter.cell || filter.zone) && (
                <Button size="sm" variant="ghost" onClick={() => setFilter({ ...filter, cell: null, zone: null })}>
                  {filter.cell ? placeSentence(filter.cell.probability, filter.cell.impact) : tr('Zone {toLowerCase}', { toLowerCase: zoneLabel[filter.zone as RiskZone].toLowerCase() })} ×
                </Button>
              )}
            </div>
            {list.length === 0 && <p className="m-0 text-muted">{tr('Aucun risque pour ce filtre.')}</p>}
            <ul className="m-0 flex list-none flex-col p-0">
              {list.map((r) => (
                <RiskRow
                  key={r.id}
                  projectId={p.id}
                  r={r}
                  n={number.get(r.id)}
                  today={today}
                  menu={menu(r)}
                  edit={edit}
                  focused={focus === r.id}
                  onFocus={setFocus}
                  onDrag={setDragging}
                />
              ))}
            </ul>
          </div>
        </div>
      )}
      {form && <RiskForm project={p} risk={form === 'new' ? null : form} actions={actions} onClose={() => setForm(null)} />}
      {scale && <ScaleDialog risk={scale.risk} axis={scale.axis} onClose={() => setScale(null)} onSave={(cell) => moveTo(scale.risk, cell)} />}
    </Card>
  )
}

function RiskRow({
  projectId,
  r,
  n,
  today,
  menu,
  edit,
  focused,
  onFocus,
  onDrag,
}: {
  projectId: string
  r: Risk
  n?: number
  today: string
  menu: Action[]
  edit: boolean
  focused: boolean
  onFocus: (id: string | null) => void
  onDrag: (id: string | null) => void
}) {
  const hidden = useHidden(useMe().data)
  const late = actionOverdue(r, today)
  const meta = [r.category && categoryLabel[r.category], r.owner?.name ?? tr('Sans porteur'), stateLabel[r.state], r.strategy && strategyLabel[r.strategy]].filter(Boolean)
  return (
    <li
      draggable={edit && !r.closed}
      onDragStart={(e) => {
        e.dataTransfer.setData('text/plain', r.id)
        onDrag(r.id)
      }}
      onDragEnd={() => onDrag(null)}
      onMouseEnter={() => onFocus(r.id)}
      onMouseLeave={() => onFocus(null)}
      {...target('risque', r.id)}
      className={cn('flex gap-3 border-t border-line py-3 first:border-t-0', r.closed && 'opacity-60', focused && 'bg-sunken/60')}
    >
      <span aria-hidden="true" className="mt-0.5 inline-flex self-start min-h-[var(--sl-target-min)] min-w-[var(--sl-target-min)] shrink-0 items-center justify-center rounded-full border border-line-strong font-data text-[length:var(--sl-text-min)] text-muted">
        {r.closed ? '—' : n}
      </span>
      <div className="flex min-w-0 flex-1 flex-col gap-1">
        <div className="flex flex-wrap items-center gap-2">
          <ZoneBadge zone={r.zone} value={r.criticality} />
          <CodeMark code={r.code} fixed />
          <span className={cn('min-w-0 font-medium', r.closed && 'line-through')}>{r.label}</span>
          {r.closed && <span className="text-muted">{tr('(clos)')}</span>}
          <ToComplete missing={riskGaps(r)} />
        </div>
        <span className="text-[length:var(--sl-text-small)] text-muted">{meta.join(' · ')}</span>
        <span className="flex flex-wrap items-center gap-x-2 gap-y-1 text-[length:var(--sl-text-small)]">
          <span className="font-data" title={placeSentence(r.probability, r.impact)}>
            {/* Revue du design (0.1.18, règle 10) : des mots plutôt que « P2 × I3 » */}
            {tr('Probabilité {p} · impact {i}', { p: r.probability, i: r.impact })}
          </span>
          {hasResidual(r) && r.residual_zone && (
            <>
              <span aria-hidden="true">→</span>
              <span className="sr-only">{tr('résiduel après action :')}</span>
              <span className="font-data" title={placeSentence(r.residual_probability as number, r.residual_impact as number)}>
                {tr('Probabilité {p} · impact {i}', { p: r.residual_probability as number, i: r.residual_impact as number })}
              </span>
              <ZoneBadge zone={r.residual_zone} value={r.residual_criticality ?? undefined} />
            </>
          )}
        </span>
        {(r.action || r.due_date) && (
          <div className="text-[length:var(--sl-text-small)] text-muted">
            {isBlockText(r.action) ? tr('Action :') : <>{tr('Action :')} {r.action ? <RichLine text={r.action} /> : tr('à préciser')}</>}
            {r.due_date && <span className={cn(late && 'font-semibold text-rough')}>{` · ${late ? tr('échue le') : tr('échéance')} ${day(r.due_date, false)}`}</span>}
            {isBlockText(r.action) && <RichText text={r.action ?? ''} className="mt-0.5" />}
          </div>
        )}
        {r.task && (
          <span className="text-[length:var(--sl-text-small)] text-muted">
            {r.task.kind === 'milestone' ? tr('Jalon menacé') : tr('Tâche menacée')} :{' '}
            <a href={shownLink(`${planPath(projectId)}?tache=${r.task.id}`, hidden) ?? undefined} className="sl-link">
              <CodeMark code={r.task.code} />
              {r.task.name}
            </a>
          </span>
        )}
        {r.problem && (
          <span className="text-[length:var(--sl-text-small)]">
            <a href={`${projectPath(projectId)}?onglet=instances`} className="sl-link">
              {r.problem.done ? tr('Problème traité (action faite)') : tr('Problème suivi dans les actions')}
            </a>
          </span>
        )}
      </div>
      <ActionsButton actions={menu} label={tr('Actions sur le risque {label}', { label: r.label })} className="self-start" />
    </li>
  )
}

/** « Probabilité… » ou « Impact… » : choisir le niveau, voir la criticité qui en résulte. */
function ScaleDialog({ risk, axis, onClose, onSave }: { risk: Risk; axis: 'probability' | 'impact'; onClose: () => void; onSave: (cell: Cell) => Promise<boolean> }) {
  const [value, setValue] = useState(axis === 'probability' ? risk.probability : risk.impact)
  const labels = axis === 'probability' ? probabilityLabel : impactLabel
  const cell = axis === 'probability' ? { probability: value, impact: risk.impact } : { probability: risk.probability, impact: value }
  return (
    <FormShell
      variant="center"
      onClose={onClose}
      title={axis === 'probability' ? tr('Probabilité') : tr('Impact')}
      description={risk.label}
      onSubmit={() => mustSucceed(onSave(cell))}
      submitLabel={tr('Placer le risque')}
      dirty={value !== (axis === 'probability' ? risk.probability : risk.impact)}
    >
      <RadioGroup
        label={axis === 'probability' ? tr('Probabilité') : tr('Impact')}
        name={axis}
        value={String(value)}
        onChange={(v) => setValue(Number(v))}
        options={LEVELS.map((v) => ({ value: String(v), label: <><span className="font-data">{v}</span> {labels[v]}</> }))}
      />
      <p className="m-0 text-muted">{placeSentence(cell.probability, cell.impact)}</p>
    </FormShell>
  )
}

const num = (v: string) => (v ? Number(v) : null)

/** Formulaire d'un risque : tous les champs de Risques. */
function RiskForm({ project, risk, actions, onClose }: { project: ProjectDetail; risk: Risk | null; actions: Actions; onClose: () => void }) {
  const owners = useQuery({ queryKey: ['risk-owners', project.id], queryFn: () => api.project.riskOwners(project.id) })
  // Jalons et tâches du projet que le risque peut menacer (pas les phases)
  const plan = useQuery({ queryKey: ['plan', project.id], queryFn: () => api.plan.get(project.id) })
  const threatened = (plan.data?.tasks ?? []).filter((t) => t.kind !== 'phase')
  const [v, setV] = useState({
    label: risk?.label ?? '',
    probability: String(risk?.probability ?? 2),
    impact: String(risk?.impact ?? 2),
    residual_probability: risk?.residual_probability ? String(risk.residual_probability) : '',
    residual_impact: risk?.residual_impact ? String(risk.residual_impact) : '',
    owner_id: risk?.owner?.id ?? '',
    category: risk?.category ?? '',
    strategy: risk?.strategy ?? '',
    state: risk?.state ?? 'identified',
    action: risk?.action ?? '',
    due_date: risk?.due_date ?? '',
    task_id: risk?.task?.id ?? '',
  })
  const set = (k: keyof typeof v) => (e: { target: { value: string } }) => setV({ ...v, [k]: e.target.value })
  const brut = criticality(Number(v.probability), Number(v.impact))
  const partial = Boolean(v.residual_probability) !== Boolean(v.residual_impact)
  const residual = v.residual_probability && v.residual_impact ? criticality(Number(v.residual_probability), Number(v.residual_impact)) : null

  const validate = (): Issue[] => [
    ...(v.label.trim().length < 2 ? [{ field: 'label', text: tr('Le libellé est à renseigner (deux caractères au moins)') }] : []),
    ...(partial ? [{ field: v.residual_probability ? 'residual_impact' : 'residual_probability', text: tr('Probabilité et impact résiduels vont ensemble') }] : []),
  ]

  const submit = () => {
    const body: RiskInput = {
      label: v.label.trim(),
      probability: Number(v.probability),
      impact: Number(v.impact),
      residual_probability: num(v.residual_probability),
      residual_impact: num(v.residual_impact),
      owner_id: v.owner_id || null,
      category: (v.category || null) as RiskCategory | null,
      strategy: (v.strategy || null) as RiskStrategy | null,
      state: v.state as RiskState,
      action: v.action.trim() || null,
      due_date: v.due_date || null,
      task_id: v.task_id || null,
    }
    return risk
      ? actions.submit(() => api.risk.patch(risk.id, body), tr('Risque enregistré'))
      : actions.submit(() => api.project.addRisk(project.id, { ...body, label: body.label as string }), tr('Risque créé'))
  }

  return (
    <FormShell
      variant="side"
      onClose={onClose}
      title={risk ? risk.label : tr('Nouveau risque')}
      code={risk?.code}
      description={tr('Risques : probabilité × impact, de 1 à 4.')}
      validate={validate}
      onSubmit={submit}
      submitLabel={risk ? tr('Enregistrer le risque') : tr('Créer le risque')}
    >
      <Field name="label" label={tr('Risque ou point d\'attention')} required>
        {(id, hint, invalid) => <Input id={id} name="label" aria-describedby={hint} aria-invalid={invalid} value={v.label} onChange={set('label')} maxLength={300} aria-required />}
      </Field>
      <RiskLevelFields v={v} set={set} />
      <p className="m-0 flex flex-wrap items-center gap-2 text-muted">{tr('Criticité')}{' '}<ZoneBadge zone={zoneOf(brut)} value={brut} />
        {residual !== null && (
          <>
            <span aria-hidden="true">→</span>{' '}{tr('résiduelle')}{' '}<ZoneBadge zone={zoneOf(residual)} value={residual} />
          </>
        )}
      </p>
      <Field name="action" label={tr('Action prévue')}>{(id) => <RichTextEditor id={id} rows={2} value={v.action} onChange={(action) => setV((cur) => ({ ...cur, action }))} placeholder={tr('Préciser l\'action')} images={risk ? { kind: 'risk', id: risk.id } : undefined} />}</Field>
      <RiskOwnerField v={v} set={set} owners={owners} current={risk?.owner} />
      {/* Règle des panneaux (0.6.5) : le reste sous « Détailler », ouvert par défaut */}
      <Detail>
        <RiskClassFields v={v} set={set} owners={owners} current={risk?.owner} owner={false} />
        {v.state === 'occurred' && !risk?.problem && (
          <p className="m-0 text-muted">{tr('Survenu : le problème sera suivi dans les actions du projet, sans ressaisie.')}</p>
        )}
        <Field name="due_date" label={tr('Échéance de l\'action')}>{(id, hint, invalid) => <Input id={id} type="date" aria-describedby={hint} aria-invalid={invalid} value={v.due_date} onChange={set('due_date')} className="w-auto" />}</Field>
        <RiskResidualFields v={v} set={set} partial={false} />
        {(threatened.length > 0 || risk?.task) && (
          <Field name="task_id" label={tr('Jalon ou tâche menacé')} hint={tr('Facultatif')}>
            {(id, hint, invalid) => (
              <Select id={id} aria-describedby={hint} aria-invalid={invalid} value={v.task_id} onChange={set('task_id')}>
                <option value="">{tr('Aucun')}</option>
                {risk?.task && !threatened.some((t) => t.id === risk.task?.id) && <option value={risk.task.id}>{risk.task.name}</option>}
                {threatened.map((t) => (
                  <option key={t.id} value={t.id}>
                    {t.kind === 'milestone' ? '◆ ' : ''}
                    {t.name}
                  </option>
                ))}
              </Select>
            )}
          </Field>
        )}
      </Detail>
      {risk && <Related kind="risk" id={risk.id} className="flex flex-col gap-2 border-t border-line pt-4" />}
    </FormShell>
  )
}

/** Champs communs aux formulaires de risque, projet (ci-dessus) et transverse (PortfolioRisks). */
export type RiskFields = {
  probability: string
  impact: string
  category: string
  owner_id: string
  strategy: string
  state: string
  residual_probability: string
  residual_impact: string
}
type SetField = (k: keyof RiskFields) => (e: { target: { value: string } }) => void
type Person = { id: string; name: string }

const levelOptions = (labels: Record<number, string>, empty?: string) => (
  <>
    {empty && <option value="">{empty}</option>}
    {LEVELS.map((n) => (
      <option key={n} value={n}>
        {n} · {labels[n]}
      </option>
    ))}
  </>
)

/** Probabilité et impact. */
export function RiskLevelFields({ v, set }: { v: RiskFields; set: SetField }) {
  return (
    <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
      <Field name="probability" label={tr('Probabilité')}>
        {(id, hint, invalid) => (
          <Select id={id} aria-describedby={hint} aria-invalid={invalid} value={v.probability} onChange={set('probability')}>
            {levelOptions(probabilityLabel)}
          </Select>
        )}
      </Field>
      <Field name="impact" label={tr('Impact')}>
        {(id, hint, invalid) => (
          <Select id={id} aria-describedby={hint} aria-invalid={invalid} value={v.impact} onChange={set('impact')}>
            {levelOptions(impactLabel)}
          </Select>
        )}
      </Field>
    </div>
  )
}

/** Catégorie, porteur, stratégie et état ; `current` : porteur enregistré, gardé s'il a quitté la liste. */
export function RiskClassFields({ v, set, owners, current, owner = true }: { v: RiskFields; set: SetField; owners: { isError: boolean; data?: Person[] }; current?: Person | null; owner?: boolean }) {
  return (
    <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
      <Field name="category" label={tr('Catégorie')}>
        {(id, hint, invalid) => (
          <Select id={id} aria-describedby={hint} aria-invalid={invalid} value={v.category} onChange={set('category')}>
            <option value="">{tr('Sans catégorie')}</option>
            {(Object.keys(categoryLabel) as RiskCategory[]).map((c) => (
              <option key={c} value={c}>
                {categoryLabel[c]}
              </option>
            ))}
          </Select>
        )}
      </Field>
      {owner && <RiskOwnerField v={v} set={set} owners={owners} current={current} />}
      <Field name="strategy" label={tr('Stratégie')}>
        {(id, hint, invalid) => (
          <Select id={id} aria-describedby={hint} aria-invalid={invalid} value={v.strategy} onChange={set('strategy')}>
            <option value="">{tr('À décider')}</option>
            {(Object.keys(strategyLabel) as RiskStrategy[]).map((s) => (
              <option key={s} value={s}>
                {strategyLabel[s]}
              </option>
            ))}
          </Select>
        )}
      </Field>
      <Field name="state" label={tr('État')}>
        {(id, hint, invalid) => (
          <Select id={id} aria-describedby={hint} aria-invalid={invalid} value={v.state} onChange={set('state')}>
            {(Object.keys(stateLabel) as RiskState[]).map((s) => (
              <option key={s} value={s}>
                {stateLabel[s]}
              </option>
            ))}
          </Select>
        )}
      </Field>
    </div>
  )
}

/** Porteur du risque ; `current` : porteur enregistré, gardé s'il a quitté la liste. */
function RiskOwnerField({ v, set, owners, current }: { v: RiskFields; set: SetField; owners: { isError: boolean; data?: Person[] }; current?: Person | null }) {
  return (
    <Field name="owner_id" label={tr('Porteur')} hint={owners.isError ? tr('Liste indisponible') : undefined}>
      {() => (
        <Combobox
          aria-label={tr('Porteur')}
          value={v.owner_id}
          onChange={(id) => set('owner_id')({ target: { value: id } })}
          options={[
            { id: '', label: tr('Sans porteur') },
            ...(current && !owners.data?.some((o) => o.id === current.id) ? [{ id: current.id, label: current.name }] : []),
            ...(owners.data ?? []).map((o) => ({ id: o.id, label: o.name })),
          ]}
          recentKey="person"
        />
      )}
    </Field>
  )
}

/** Probabilité et impact résiduels, après l'action ; `partial` : un seul des deux saisi. */
export function RiskResidualFields({ v, set, partial }: { v: RiskFields; set: SetField; partial: boolean }) {
  return (
    <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
      <Field name="residual_probability" label={tr('Probabilité résiduelle')} hint={tr('Après l\'action, facultatif')}>
        {(id, hint, invalid) => (
          <Select id={id} aria-describedby={hint} aria-invalid={invalid} value={v.residual_probability} onChange={set('residual_probability')}>
            {levelOptions(probabilityLabel, tr('Non évaluée'))}
          </Select>
        )}
      </Field>
      <Field name="residual_impact" label={tr('Impact résiduel')} error={partial ? tr('Probabilité et impact résiduels vont ensemble') : undefined}>
        {(id, hint, invalid) => (
          <Select id={id} aria-describedby={hint} aria-invalid={invalid} value={v.residual_impact} onChange={set('residual_impact')}>
            {levelOptions(impactLabel, tr('Non évalué'))}
          </Select>
        )}
      </Field>
    </div>
  )
}
