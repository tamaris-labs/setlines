/**
 * Charge par personne, tous projets confondus, semaine par semaine (0.4.2) : l'onglet « Par
 * personne » d'Équipes. Le serveur décide de qui est montré (la personne, ses équipes pour un
 * responsable, tout le monde pour le PMO, les personnes de ses projets pour un chef de projet) et
 * de ce qui est nommé : un projet que le lecteur ne voit pas est compté dans « Autres
 * engagements », sans nom. Les surcharges d'abord ; au téléphone, quatre semaines, une liste avec
 * pourcentage et barre, et l'appui donne le détail par projet.
 */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'

import { api, type PersonDetail, type PersonWeeks } from '../../api'
import { Card, CardHeader, itemBox } from '../../components/ui/Card'
import { Combobox } from '../../components/ui/Combobox'
import { EmptyState } from '../../components/ui/EmptyState'
import { Loading } from '../../components/ui/Skeleton'
import { Button } from '../../components/ui/Button'
import { toast } from '../../components/ui/toast'
import { useMobile } from '../../lib/breakpoint'
import { cn } from '../../lib/cn'
import { tr } from '../../lib/i18n'
import { DEFAULT_WEEKS, HORIZONS, PHONE_WEEKS, WEEKDAY_NAMES, averagePct, days, overloadLead, weekDetail, weekLabel, weekPct, weekTone, workDaysLabel, type Tone } from '../../lib/weekLoad'
import { pct as pctLabel } from '../../lib/format'
import { useMe } from '../../lib/session'
import { CodeMark } from '../../components/ui/CodeMark'

const text = { empty: 'text-muted', calm: 'text-calm', swell: 'text-swell', rough: 'text-rough' } as const
const fill = { empty: 'bg-sunken', calm: 'bg-calm/15', swell: 'bg-swell/20', rough: 'bg-rough/15' } as const
const bar = { empty: 'bg-line-strong', calm: 'bg-calm', swell: 'bg-swell', rough: 'bg-rough' } as const
const field = 'min-h-[var(--sl-control-h)] rounded-ui-sm border border-line bg-surface px-2 text-ink'

/** Ton de la personne : sa pire semaine */
function personTone(p: PersonWeeks, threshold: number): Tone {
  const tones = p.weeks.map((w) => weekTone(w, threshold))
  return tones.includes('rough') ? 'rough' : tones.includes('swell') ? 'swell' : tones.every((t) => t === 'empty') ? 'empty' : 'calm'
}

export function PeopleWeeks() {
  const meId = useMe().data?.user.id
  const mobile = useMobile()
  const [chosen, setWeeks] = useState<number>(DEFAULT_WEEKS)
  const weeks = mobile ? PHONE_WEEKS : chosen
  const [team, setTeam] = useState<string>('')
  const [open, setOpen] = useState<string | null>(null)
  const load = useQuery({ queryKey: ['load-people', weeks, team], queryFn: () => api.load.people(weeks, team || null) })
  if (load.isLoading) return <Loading text={tr('Chargement de la charge par personne…')} />
  const data = load.data
  if (!data) return <p className="m-0 text-muted">{tr('Charge par personne indisponible.')}</p>
  const lead = overloadLead(data.people, data.threshold, weeks, data.people.length === 1 && data.people[0].user_id === meId)
  const teamOptions = [{ id: '', label: tr('Toutes les équipes') }, ...data.teams.map((t) => ({ id: t.id, label: t.name }))]
  return (
    <div className="flex flex-col gap-gutter">
      <p className={cn('sl-lead', lead.tone === 'rough' && 'text-rough')}>{lead.text}</p>
      <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
        {!mobile && (
          <label className="flex items-center gap-2 text-muted">
            {tr('Horizon')}
            <select className={field} value={chosen} onChange={(e) => setWeeks(Number(e.target.value))}>
              {HORIZONS.map((h) => (
                <option key={h} value={h}>
                  {tr('{n} semaines', { n: h })}
                </option>
              ))}
            </select>
          </label>
        )}
        {data.teams.length > 1 && (
          <label className="flex items-center gap-2 text-muted">
            {tr('Équipe')}
            <Combobox aria-label={tr('Filtrer par équipe')} value={team} onChange={setTeam} options={teamOptions} className="w-auto min-w-48" />
          </label>
        )}
      </div>
      {data.people.length === 0 ? (
        <EmptyState>{tr('Aucune personne à montrer dans cette équipe.')}</EmptyState>
      ) : (
        <Card>
          <CardHeader
            title={tr('Charge par personne')}
            count={data.people.length}
            subtitle={tr('Tâches affectées à chacun, tous projets confondus, au prorata de son affectation, face à sa capacité : jours travaillés × quotité, absences et réserve déduites. Seuil d’alerte : {pct} %.', { pct: data.threshold })}
            mobileSubtitle
          />
          <ul className="m-0 list-none p-0">
            {data.people.map((p) => (
              <PersonRow key={p.user_id} person={p} threshold={data.threshold} weeks={weeks} mobile={mobile} open={open === p.user_id} onToggle={() => setOpen(open === p.user_id ? null : p.user_id)} />
            ))}
          </ul>
        </Card>
      )}
    </div>
  )
}

function PersonRow({ person: p, threshold, weeks, mobile, open, onToggle }: { person: PersonWeeks; threshold: number; weeks: number; mobile: boolean; open: boolean; onToggle: () => void }) {
  const tone = personTone(p, threshold)
  const avg = averagePct(p.weeks)
  const peak = p.peak_pct
  const summary =
    p.over_weeks > 0
      ? p.over_weeks > 1
        ? tr('{n} semaines au-delà du seuil', { n: p.over_weeks })
        : tr('une semaine au-delà du seuil')
      : tr('dans sa capacité')
  const panel = `charge-${p.user_id}`
  // La grille des semaines reste hors du bouton (relecture ergonome 0.4.2) : chaque case garde
  // son nom pour un lecteur d'écran, et le bouton ne porte que la personne et son pic.
  // Au téléphone, une marge à droite laisse la place du bouton « + » flottant.
  return (
    <li className="flex flex-col gap-2 border-t border-line px-5 py-3 first:border-t-0 max-lg:pr-16">
      <div className="grid w-full items-center gap-x-6 gap-y-1.5 lg:grid-cols-[minmax(0,14rem)_minmax(10rem,16rem)_minmax(0,1fr)]">
      <button type="button" aria-expanded={open} aria-controls={panel} onClick={onToggle} className="grid cursor-pointer items-center gap-x-6 gap-y-1.5 text-left text-ink lg:col-span-2 lg:grid-cols-subgrid">
        <span className="flex min-w-0 flex-col">
          <span className="font-semibold">{p.name}</span>
          <span className="text-[length:var(--sl-text-small)] text-muted">
            {summary}
            {p.work_pct < 100 && ` · ${tr('quotité {n} %', { n: p.work_pct })}`}
            {p.work_days && ` · ${workDaysLabel(p.work_days)}`}
          </span>
        </span>
        {/* La barre s'arrête à 150 % ; le trait marque la capacité (100 %) */}
        <span className="flex items-center gap-3">
          <span aria-hidden="true" className="relative h-2 min-w-0 flex-1 rounded-full bg-sunken">
            <span className={cn('absolute inset-y-0 left-0 rounded-full', bar[tone])} style={{ width: `${Math.min(100, ((peak ?? 0) / 150) * 100)}%` }} />
            <span className="absolute -inset-y-1 left-2/3 w-px bg-ink" />
          </span>
          <span className="w-[8.5rem] shrink-0 whitespace-nowrap">
            <strong className={cn('font-data', text[tone])}>{peak === null ? '—' : pctLabel(peak)}</strong> <span className="text-muted">{tr('en pointe')}</span>
          </span>
        </span>
      </button>
        {!mobile && (
          <span className="flex min-w-0 items-center gap-2">
            <WeekCells person={p} threshold={threshold} />
            {avg !== null && weeks > 1 && <span className="shrink-0 text-[length:var(--sl-text-small)] whitespace-nowrap text-muted">{tr('moyenne {n} %', { n: avg })}</span>}
          </span>
        )}
      </div>
      {open && (
        <div id={panel}>
          <PersonPanel userId={p.user_id} weeks={weeks} threshold={threshold} mobile={mobile} />
        </div>
      )}
    </li>
  )
}

/** Une case par semaine : la charge en part de la capacité, au ton du seuil */
function WeekCells({ person, threshold }: { person: PersonWeeks; threshold: number }) {
  const label = tr('Charge de {name} semaine par semaine', { name: person.name })
  // Une région défilante nommée, atteignable au clavier (B-21) ; chaque case dit sa semaine en
  // clair pour un lecteur d'écran ; une semaine sans charge se lit « · », pas « 0 % »
  return (
    <div role="region" tabIndex={0} aria-label={label} className="min-w-0 flex-1 overflow-x-auto">
      <ul className="m-0 flex list-none gap-0.5 p-0">
        {person.weeks.map((w) => {
          const t = weekTone(w, threshold)
          const pct = weekPct(w)
          const detail = weekDetail(w)
          return (
            <li key={w.week} title={detail} className={cn('flex min-w-[2.75rem] flex-1 flex-col items-center rounded-ui-sm px-0.5 py-0.5', fill[t])}>
              <span className="sr-only">{detail}</span>
              <span aria-hidden="true" className="text-[length:var(--sl-text-min)] text-muted">{weekLabel(w.week)}</span>
              <span aria-hidden="true" className={cn('font-data text-[length:var(--sl-text-small)] font-semibold whitespace-nowrap', text[t])}>
                {pct === null ? (w.load > 0 ? tr('absent') : '—') : t === 'empty' ? '·' : pctLabel(pct)}
              </span>
            </li>
          )
        })}
      </ul>
    </div>
  )
}

/** Le détail d'une personne : projet par projet, « Autres engagements » sans nom, son calendrier */
function PersonPanel({ userId, weeks, threshold, mobile }: { userId: string; weeks: number; threshold: number; mobile: boolean }) {
  const detail = useQuery({ queryKey: ['load-person', userId, weeks], queryFn: () => api.load.person(userId, weeks) })
  if (detail.isLoading) return <Loading text={tr('Chargement du détail…')} />
  const d = detail.data
  if (!d) return null
  const others = d.projects.some((p) => p.project_id === null)
  // Interventions exceptionnelles (1.1.8) : hors capacité, à part, jamais dans la surcharge
  const rare = d.weeks.map((w) => w.exceptional ?? 0)
  const hasRare = rare.some((v) => v > 0)
  return (
    <div className={`flex flex-col gap-3 ${itemBox} px-3 py-2`}>
      {mobile && <WeekCells person={d} threshold={threshold} />}
      {d.projects.length === 0 && !hasRare ? (
        <p className="m-0 text-muted">{tr('Aucune tâche affectée sur cette période.')}</p>
      ) : (
        <div role="region" tabIndex={0} aria-label={tr('Charge de {name} par projet, en jours', { name: d.name })} className="min-w-0 overflow-x-auto">
        <table className="w-full border-collapse text-left">
          <caption className="sr-only">{tr('Charge de {name} par projet, en jours', { name: d.name })}</caption>
          <thead>
            <tr className="text-[length:var(--sl-text-small)] text-muted">
              <th scope="col" className="py-1 pr-3 font-normal">{tr('Projet')}</th>
              {mobile ? (
                <th scope="col" className="py-1 text-right font-normal">{tr('{n} semaines', { n: weeks })}</th>
              ) : (
                d.weeks.map((w) => (
                  <th key={w.week} scope="col" className="px-1 py-1 text-right font-normal whitespace-nowrap">
                    {weekLabel(w.week)}
                  </th>
                ))
              )}
            </tr>
          </thead>
          <tbody>
            {d.projects.map((p) => (
              <tr key={p.project_id ?? 'autres'} className="border-t border-line">
                <th scope="row" className={cn('py-1 pr-3 font-normal', p.project_id === null && 'text-muted italic')}>
                  {p.project_id ? <a href={`#/projets/${p.project_id}/planning`}><CodeMark code={p.code} />{p.name}</a> : tr('Autres engagements')}
                </th>
                {mobile ? (
                  <td className="py-1 text-right font-data">{tr('{n} j', { n: days(p.weeks.reduce((s, v) => s + v, 0)) })}</td>
                ) : (
                  p.weeks.map((v, k) => (
                    <td key={k} className="px-1 py-1 text-right font-data">
                      {v > 0 ? days(v) : ''}
                    </td>
                  ))
                )}
              </tr>
            ))}
            {hasRare && (
              <tr className="border-t border-dashed border-line-strong text-muted">
                <th scope="row" className="py-1 pr-3 font-normal italic">{tr('Exceptionnel (hors capacité)')}</th>
                {mobile ? (
                  <td className="py-1 text-right font-data">{tr('{n} j', { n: days(rare.reduce((s, v) => s + v, 0)) })}</td>
                ) : (
                  rare.map((v, k) => (
                    <td key={k} className="px-1 py-1 text-right font-data">
                      {v > 0 ? days(v) : ''}
                    </td>
                  ))
                )}
              </tr>
            )}
          </tbody>
        </table>
        </div>
      )}
      {hasRare && <p className="m-0 text-[length:var(--sl-text-small)] text-muted">{tr('Interventions exceptionnelles : datées un jour non travaillé, elles s’ajoutent à la capacité sans la réduire ni compter dans la surcharge.')}</p>}
      {others && <p className="m-0 text-[length:var(--sl-text-small)] text-muted">{tr('Autres engagements : ses autres projets, ceux que vous ne lisez pas, comptés sans nom pour que la charge reste juste.')}</p>}
      {d.can_set_calendar && <CalendarForm person={d} />}
    </div>
  )
}

const QUOTAS = Array.from({ length: 20 }, (_, i) => 100 - i * 5)

/** Quotité et jours travaillés de la personne (facultatifs) : responsable, PMO, administration */
function CalendarForm({ person }: { person: PersonDetail }) {
  const qc = useQueryClient()
  const [pct, setPct] = useState<number | null>(null)
  const [picked, setPicked] = useState<string | null>(null)
  const current = picked ?? person.work_days ?? '12345'
  const quota = pct ?? person.work_pct
  const save = useMutation({
    mutationFn: () => api.load.setCalendar(person.user_id, { work_pct: pct !== null ? pct : (person.own_pct ?? null), work_days: current === '12345' ? null : current }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['load-people'] })
      qc.invalidateQueries({ queryKey: ['load-person', person.user_id] })
      qc.invalidateQueries({ queryKey: ['my-load'] })
      setPct(null)
      setPicked(null)
      toast.success(tr('Calendrier enregistré'))
    },
    onError: (e: Error) => toast.error(e.message),
  })
  const toggle = (d: number) => {
    const set = new Set([...current].map(Number))
    if (set.has(d)) set.delete(d)
    else set.add(d)
    if (set.size) setPicked([...set].sort().join(''))
  }
  const dirty = pct !== null || picked !== null
  return (
    <fieldset className="m-0 flex flex-wrap items-center gap-x-4 gap-y-2 border-t border-line p-0 pt-2">
      <legend className="sr-only">{tr('Calendrier de {name}', { name: person.name })}</legend>
      <label className="flex items-center gap-2 text-muted">
        {tr('Quotité')}
        <select className={field} value={quota} onChange={(e) => setPct(Number(e.target.value))}>
          {[...new Set([...QUOTAS, quota])].sort((a, b) => b - a).map((v) => (
            <option key={v} value={v}>
              {v} %
            </option>
          ))}
        </select>
      </label>
      <span className="flex flex-wrap items-center gap-2 text-muted" role="group" aria-label={tr('Jours travaillés')}>
        {tr('Jours travaillés')}
        {WEEKDAY_NAMES().map((name, i) => (
          <label key={name} className="flex items-center gap-1 text-ink">
            <input type="checkbox" checked={current.includes(String(i + 1))} onChange={() => toggle(i + 1)} />
            {name}
          </label>
        ))}
      </span>
      <Button size="sm" variant="secondary" className="ml-auto" disabled={!dirty || save.isPending} onClick={() => save.mutate()}>
        {tr('Enregistrer')}
      </Button>
    </fieldset>
  )
}
