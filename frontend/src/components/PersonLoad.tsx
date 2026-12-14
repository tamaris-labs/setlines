/**
 * Plan de charge par personne (0.1.9, docs/etudes/equipes.md) : la charge de chacun face à sa
 * capacité, sur six mois. Le serveur décide de qui est montré : toute l'équipe pour son
 * responsable, sa seule ligne pour un membre, personne pour un pilote.
 */
import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'

import { api, type MonthLoad } from '../api'
import { itemBox } from './ui/Card'
import { cn } from '../lib/cn'
import { pct as pctLabel } from '../lib/format'
import { locale, tr } from '../lib/i18n'
import { loadTone } from '../lib/peak'
import { PHONE_WEEKS } from '../lib/weekLoad'

const tone = { empty: 'text-muted', calm: 'text-calm', swell: 'text-swell', rough: 'text-rough' } as const
const fill = { empty: 'bg-sunken', calm: 'bg-calm/15', swell: 'bg-swell/20', rough: 'bg-rough/15' } as const

const monthLabel = (iso: string) => new Date(`${iso}T12:00:00`).toLocaleDateString(locale(), { month: 'short' })
/** « 2,3 » en français partout, libellé accessible compris (rejeu du 18/11 : « 2.3 jours ») */
const n = (v: number) => v.toLocaleString(locale())

/** Le détail d'un mois, en une phrase : le même à l'écran et dans le libellé accessible. */
export const monthDetail = (m: MonthLoad, days: boolean) =>
  days ? tr('{month} : {load} jours à répartir', { month: monthLabel(m.month), load: n(m.load) }) : tr('{month} : {load} jours prévus pour {cap} jours disponibles', { month: monthLabel(m.month), load: n(m.load), cap: n(m.capacity) })

/** Six cases, une par mois : la charge en part de la capacité ; au clic, les tâches du mois (E10). */
export function LoadCells({ months, label, days = false }: { months: MonthLoad[]; label: string; days?: boolean }) {
  const [open, setOpen] = useState<string | null>(null)
  const shown = months.find((m) => m.month === open)
  return (
    <div className="flex flex-col gap-1">
      <ul className="m-0 grid list-none grid-cols-6 gap-1 p-0" aria-label={label}>
        {months.map((m) => {
          // En jours (D5) : le travail à répartir n'a pas de capacité en face
          const t = days ? (m.load > 0 ? 'swell' : 'empty') : loadTone(m.load, m.capacity)
          const pct = days ? (m.load > 0 ? tr('{n} jours', { n: m.load.toLocaleString(locale()) }) : '—') : m.capacity > 0 ? `${Math.round((m.load / m.capacity) * 100)} %` : m.load > 0 ? tr('absent') : '—'
          const detail = monthDetail(m, days)
          const cell = cn('flex w-full min-w-0 flex-col items-center rounded-ui-sm px-1 py-1', fill[t])
          const body = (
            <>
              <span className="text-[length:var(--sl-text-min)] text-muted">{monthLabel(m.month)}</span>
              <span className={cn('whitespace-nowrap font-data text-[length:var(--sl-text-small)] font-semibold', tone[t])}>{pct}</span>
            </>
          )
          return (
            <li key={m.month} className="min-w-0">
              {m.items?.length ? (
                <button type="button" title={detail} aria-label={detail} aria-expanded={open === m.month} onClick={() => setOpen(open === m.month ? null : m.month)} className={cn(cell, 'min-h-[var(--sl-target-min)] cursor-pointer hover:ring-1 hover:ring-line-strong', open === m.month && 'ring-2 ring-accent')}>
                  {body}
                </button>
              ) : (
                <span title={detail} aria-label={detail} className={cell}>
                  {body}
                </span>
              )}
            </li>
          )
        })}
      </ul>
      {shown?.items?.length ? (
        <div className={`${itemBox} px-3 py-2`}>
          <p className="m-0 mb-1 font-medium">{monthDetail(shown, days)}</p>
          <ul className="m-0 flex list-none flex-col gap-0.5 p-0">
            {shown.items.map((it, i) => (
              // Au téléphone, le libellé passe à la ligne au lieu d'être tronqué : on lit le projet (N23)
              <li key={i} className="flex items-baseline justify-between gap-3">
                <span className="min-w-0 break-words">{it.label}</span>
                <span className="shrink-0 font-data text-muted">{tr('{n} jours', { n: it.days.toLocaleString(locale()) })}</span>
              </li>
            ))}
          </ul>
        </div>
      ) : null}
    </div>
  )
}

/**
 * Mon travail : sa propre charge sur six mois, sous la liste. En taille Équipe (module Équipes
 * masqué, 0.4.2), un seul chiffre : « Ma charge », sur les quatre semaines qui viennent.
 */
export function MyLoadStrip({ compact = false }: { compact?: boolean }) {
  if (compact) return <MyLoadFigure />
  return <MyLoadMonths />
}

function MyLoadFigure() {
  const load = useQuery({ queryKey: ['my-load', 'weeks', PHONE_WEEKS], queryFn: () => api.load.me(PHONE_WEEKS) })
  const data = load.data
  if (!data || data.weeks.every((w) => w.load < 0.05)) return null
  // Le pic, jugé au seuil de l'organisation, comme la charge par personne (relecture ergonome 0.4.2)
  const pct = data.peak_pct
  const tone = data.over_weeks > 0 || pct === null ? 'rough' : pct >= 85 ? 'swell' : 'calm'
  return (
    <p className="m-0 flex flex-wrap items-baseline gap-x-2 border-t border-line-strong px-5 py-3">
      <span className="font-semibold text-ink">{tr('Ma charge')}</span>
      <strong className={cn('font-data', tone === 'rough' ? 'text-rough' : tone === 'swell' ? 'text-swell' : 'text-calm')}>{pct === null ? tr('absent') : pctLabel(pct)}</strong>
      <span className="text-muted">{tr('de ma capacité en pointe, sur les quatre semaines qui viennent')}</span>
    </p>
  )
}

function MyLoadMonths() {
  const load = useQuery({ queryKey: ['my-load'], queryFn: api.work.load })
  const data = load.data
  if (!data || data.tasks === 0) return null
  return (
    <section aria-labelledby="ma-charge" className="flex flex-col gap-2 border-t border-line-strong px-5 py-3">
      <p id="ma-charge" className="m-0 font-semibold text-ink">
        {tr('Ma charge sur six mois')}
        <span className="font-normal text-muted">
          {' · '}
          {data.allocation_pct < 100 ? tr('quotité {n} %, absences déduites', { n: data.allocation_pct }) : tr('absences déduites')}
        </span>
      </p>
      <LoadCells months={data.months} label={tr('Ma charge sur six mois')} />
    </section>
  )
}
