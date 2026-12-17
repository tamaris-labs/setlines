/**
 * Qui sollicite les équipes (0.1.8) : un même calcul, le plan d'arbitrage des 6 prochains mois
 * ventilé par direction qui porte le projet, lu de trois côtés.
 *
 * - `DemandMatrix` : tableau croisé équipes × directions, « mes équipes » d'abord, avec leur total ;
 * - `UnitBars` : la lecture « Par direction » du graphique de la fiche Équipe ;
 * - `ProjectTeamsPanel` : sur la fiche projet, les équipes qu'il mobilise, toutes directions.
 *
 * Le serveur ne compte que les projets lisibles et ne donne le coût interne (jours × taux
 * journalier de l'équipe) qu'à qui voit les montants : un coût absent s'affiche « — ».
 */
import { useQuery } from '@tanstack/react-query'
import { useState, type ReactNode } from 'react'

import { api, type TeamDemand } from '../api'
import { Card, CardHeader } from './ui/Card'
import { cn } from '../lib/cn'
import { euros } from '../lib/format'
import { tr } from '../lib/i18n'
import { projectPath, teamPath } from '../lib/router'
import { useMe } from '../lib/session'
import { Segmented } from './ui/Tabs'
import { ToggleButton } from './ui/ToggleButton'
import { useHidden } from '../lib/modules'
import { CodeMark } from './ui/CodeMark'

type Team = TeamDemand['teams'][number]
type Mode = 'days' | 'cost'

export function Chip({ on, onClick, children }: { on: boolean; onClick: () => void; children: ReactNode }) {
  return (
    <ToggleButton pressed={on} onPressedChange={() => onClick()}>
      {children}
    </ToggleButton>
  )
}

const days = (n: number) => tr('{n} jours', { n: Math.round(n) })
/** Le coût seulement s'il est lisible : jamais un tiret, qui se lirait « aucune demande » */
const withCost = (cost: number | null) => (cost === null ? '' : ` · ${euros(cost)}`)
/** Même phrase sur les vues : d'où vient le chiffre, et pourquoi il dépend de la personne */
const SOURCE = () => tr('Jours/homme prévus sur les 6 prochains mois (plan d’arbitrage), par direction qui porte le projet ; projets que vous pouvez lire.')

/** Valeur d'une case selon la lecture choisie ; « — » veut dire « aucune demande », rien d'autre. */
function value(mode: Mode, d: { days: number; cost: number | null } | undefined) {
  if (!d || d.days <= 0) return '—'
  if (mode === 'cost') return d.cost === null ? tr('non visible') : euros(d.cost)
  return String(Math.round(d.days))
}

function sum(rows: { days: number; cost: number | null }[]) {
  const costs = rows.map((r) => r.cost)
  return { days: rows.reduce((s, r) => s + r.days, 0), cost: costs.length && costs.every((c) => c !== null) ? costs.reduce((s, c) => s + (c ?? 0), 0) : null }
}

function ModeSwitch({ mode, setMode }: { mode: Mode; setMode: (m: Mode) => void }) {
  return (
    // Revue du design (0.1.18) : une bascule a la forme des bascules, soulignée, pas de pastilles pleines
    <Segmented label={tr('Unité')} value={mode} options={[['days', tr('Jours')], ['cost', tr('Coût interne')]] as const} onChange={setMode} />
  )
}

/** Tableau croisé : ce que chaque direction demande à chaque équipe ; un clic détaille les projets. */
export function DemandMatrix() {
  const query = useQuery({ queryKey: ['team-demand'], queryFn: api.teams.demand })
  const pilot = Boolean(useMe().data?.can_arbitrate)
  const [mode, setMode] = useState<Mode>('days')
  const [open, setOpen] = useState<{ team: string; unit: string | null } | null>(null)
  const d = query.data
  if (!d || !d.units.length || !d.teams.some((t) => t.days > 0)) return null
  // Une équipe que personne ne sollicite sur les projets lisibles n'a rien à dire ici
  const shown = d.teams.filter((t) => t.days > 0)
  const mine = shown.filter((t) => t.mine)
  const others = shown.filter((t) => !t.mine)
  const cell = (t: Team, unit: string | null) => t.cells.find((c) => c.unit_id === unit)
  const column = (teams: Team[], unit: string | null) => sum(teams.map((t) => cell(t, unit) ?? { days: 0, cost: null as number | null }).filter((c) => c.days > 0))
  const chosen = open && d.teams.find((t) => t.id === open.team)
  const chosenCell = chosen && open ? cell(chosen, open.unit) : undefined
  const unitName = (id: string | null) => d.units.find((u) => u.id === id)?.name ?? ''
  const th = 'px-3 py-2 text-right font-medium'
  // Colonne des équipes figée : au téléphone, on fait défiler les directions sans perdre la ligne
  const sticky = 'sticky left-0 z-10 bg-surface px-3 py-2 text-left font-medium shadow-[1px_0_0_var(--sl-line)]'

  const row = (t: Team) => (
    <tr key={t.id} className="border-t border-line">
      <th scope="row" className={sticky}>
        {t.mine || pilot ? (
          <a href={teamPath(t.id)} className="text-ink">
            {t.name}
          </a>
        ) : (
          t.name
        )}
        {t.org_unit && <span className="hidden text-muted font-normal sm:block">{t.org_unit}</span>}
      </th>
      {d.units.map((u) => {
        const c = cell(t, u.id)
        const share = c && t.days ? c.days / t.days : 0
        const on = open?.team === t.id && open.unit === u.id
        return (
          <td key={u.id ?? 'none'} className="p-1 text-right">
            {c && c.days > 0 ? (
              <button
                type="button"
                aria-expanded={on}
                aria-label={tr('{team} pour {unit} : voir les projets', { team: t.name, unit: u.name })}
                onClick={() => setOpen(on ? null : { team: t.id, unit: u.id })}
                className={cn('sl-hit w-full rounded-ui-sm px-2 py-1.5 text-right font-data text-ink', on && 'outline outline-2 outline-offset-1 outline-ink')}
                style={{ background: `color-mix(in srgb, var(--sl-accent) ${Math.round(8 + share * 32)}%, transparent)` }}
              >
                {value(mode, c)}
              </button>
            ) : (
              <span className="px-2 text-muted">—</span>
            )}
          </td>
        )
      })}
      <td className="px-3 py-2 text-right font-data font-semibold">{value(mode, t)}</td>
    </tr>
  )

  const total = (label: string, teams: Team[]) => (
    <tr className="border-t-2 border-line-strong">
      <th scope="row" className={cn(sticky, 'font-semibold')}>
        {label}
      </th>
      {d.units.map((u) => (
        <td key={u.id ?? 'none'} className="px-3 py-2 text-right font-data font-semibold">
          {value(mode, column(teams, u.id))}
        </td>
      ))}
      <td className="px-3 py-2 text-right font-data font-semibold">{value(mode, sum(teams))}</td>
    </tr>
  )

  return (
    <Card>
      <CardHeader
        title={tr('Qui sollicite les équipes')}
        subtitle={SOURCE()}
        mobileSubtitle
        actions={d.show_amounts ? <ModeSwitch mode={mode} setMode={setMode} /> : undefined}
      />
      <div role="region" tabIndex={0} aria-label={tr('Sollicitation des équipes par direction, tableau défilant')} className="overflow-x-auto px-2 py-3">
        <table className="sl-table w-full border-collapse">
          <caption className="sr-only">{tr('Sollicitation des équipes par direction')}</caption>
          <thead>
            <tr className="text-muted">
              <th className={sticky}>{tr('Équipe')}</th>
              {d.units.map((u) => (
                <th key={u.id ?? 'none'} className={cn(th, 'min-w-[7rem]')}>
                  {u.name}
                </th>
              ))}
              <th className={th}>{tr('Total')}</th>
            </tr>
          </thead>
          <tbody>
            {mine.length > 0 && others.length > 0 && (
              <tr>
                <th colSpan={d.units.length + 2} className="px-3 pt-3 pb-1 text-left text-muted font-medium">
                  {tr('Mes équipes')}
                </th>
              </tr>
            )}
            {mine.map(row)}
            {mine.length > 1 && others.length > 0 && total(tr('Total de mes équipes'), mine)}
            {mine.length > 0 && others.length > 0 && (
              <tr>
                <th colSpan={d.units.length + 2} className="px-3 pt-4 pb-1 text-left text-muted font-medium">
                  {tr('Autres équipes')}
                </th>
              </tr>
            )}
            {others.map(row)}
            {shown.length > 1 && total(tr('Total'), shown)}
          </tbody>
        </table>
      </div>
      {chosen && chosenCell && (
        <div className="border-t border-line px-5 py-3">
          <div className="mb-2 flex items-baseline justify-between gap-3">
            <p className="m-0 font-semibold">
              {tr('{team}, sollicitée par {unit}', { team: chosen.name, unit: unitName(open!.unit) })}
              <span className="font-data font-normal text-muted">{` · ${days(chosenCell.days)}${withCost(chosenCell.cost)}`}</span>
            </p>
            <button type="button" className="sl-hit shrink-0 text-muted underline" onClick={() => setOpen(null)}>
              {tr('Fermer')}
            </button>
          </div>
          <ul className="m-0 list-none p-0">
            {chosenCell.projects.map((p) => (
              <li key={p.id} className="flex items-baseline justify-between gap-3 py-1">
                <a href={projectPath(p.id)}><CodeMark code={p.code} />{p.name}</a>
                <span className="shrink-0 font-data text-muted">
                  {days(p.days)}
                  {withCost(p.cost)}
                </span>
              </li>
            ))}
          </ul>
        </div>
      )}
    </Card>
  )
}

/** Lecture « Par direction » de la fiche Équipe : une barre par direction qui la sollicite. */
export function UnitBars({ teamId }: { teamId: string }) {
  const query = useQuery({ queryKey: ['team-demand'], queryFn: api.teams.demand })
  const d = query.data
  const team = d?.teams.find((t) => t.id === teamId)
  if (!d || !team) return <li className="text-muted">{tr('Chargement…')}</li>
  if (!team.cells.length) return <li className="text-muted">{tr('Aucune charge planifiée sur les projets que vous pouvez lire.')}</li>
  const cells = [...team.cells].sort((a, b) => b.days - a.days)
  const max = Math.max(1, ...cells.map((c) => c.days))
  const name = (id: string | null) => d.units.find((u) => u.id === id)?.name ?? ''
  return (
    <>
      {cells.map((c) => (
        <li key={c.unit_id ?? 'none'} className="flex flex-col gap-1">
          <span className="flex items-baseline justify-between gap-3">
            <span>{name(c.unit_id)}</span>
            <span className="font-data text-muted">
              {days(c.days)} · {tr('{n} % de la demande', { n: Math.round((c.days / (team.days || 1)) * 100) })}
              {withCost(c.cost)}
            </span>
          </span>
          <span className="relative h-3 rounded-full bg-sunken">
            <span className="absolute inset-y-0 left-0 rounded-full bg-accent" style={{ width: `${(c.days / max) * 100}%` }} />
          </span>
        </li>
      ))}
    </>
  )
}

/** Fiche projet : les équipes mobilisées, quelle que soit leur direction, et le coût interne. */
export function ProjectTeamsPanel({ projectId }: { projectId: string }) {
  const query = useQuery({ queryKey: ['project-team-demand', projectId], queryFn: () => api.teams.forProject(projectId) })
  const me = useMe().data
  const hidden = useHidden(me)
  const teamsShown = Boolean(me?.can_arbitrate) && !hidden.has('teams')
  const d = query.data
  if (!d || !d.teams.length) return null
  const max = Math.max(1, ...d.teams.map((t) => t.days))
  return (
    <Card className="flex flex-col">
      <CardHeader title={tr('Équipes sollicitées')} subtitle={tr('sur les six prochains mois')} help={tr('Jours/homme prévus sur les 6 prochains mois (plan d’arbitrage), équipes de toutes les directions.')} />
      <ul className="m-0 flex list-none flex-col gap-3 px-5 py-4">
        {d.teams.map((t) => (
          <li key={t.team_id} className="flex flex-col gap-1">
            <span className="flex items-baseline justify-between gap-3">
              <span>
                {teamsShown ? (
                  <a href={`${teamPath(t.team_id)}?projet=${projectId}`} className="text-ink">
                    {t.name}
                  </a>
                ) : (
                  t.name
                )}
                {t.org_unit && <span className="text-muted">{` · ${t.org_unit}`}</span>}
              </span>
              <span className="shrink-0 font-data text-muted">
                {days(t.days)}
                {withCost(t.cost)}
              </span>
            </span>
            <span className="relative h-2 rounded-full bg-sunken">
              <span className="absolute inset-y-0 left-0 rounded-full bg-accent" style={{ width: `${(t.days / max) * 100}%` }} />
            </span>
          </li>
        ))}
      </ul>
      <div className="flex flex-col gap-1 border-t border-line px-5 py-3">
        <p className="m-0 flex items-baseline justify-between gap-3 font-semibold">
          <span>{tr('Total')}</span>
          <span className="font-data">
            {days(d.days)}
            {withCost(d.cost)}
          </span>
        </p>
        {d.spent !== null && (
          <p className="m-0 flex items-baseline justify-between gap-3 text-muted">
            <span>{tr('Coût interne réalisé (temps saisis)')}</span>
            <span className="font-data">{euros(d.spent)}</span>
          </p>
        )}
      </div>
    </Card>
  )
}
