/**
 * Onglet « Incréments » d'un programme Agile à l'échelle (0.6.6, maquette validée « Programme
 * Agile à l'échelle, incréments ») : l'incrément affiché, sa ligne de synthèse, puis une ligne par
 * équipe et une colonne par itération. Chaque cellule est le sprint de l'équipe aux dates de
 * l'itération, dans son propre projet ; les points restent par équipe, jamais additionnés.
 * Au téléphone, une carte par équipe (itération précédente, en cours, suivante).
 * Seconde vue (0.6.7) : « Features et objectifs » (`IncrementContent`) ; troisième (0.6.8) :
 * « Dépendances et risques » (`IncrementSteering`), puis « Bilan » une fois l'incrément clos
 * (`IncrementReview`, imprimable).
 */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'

import type { ProjectDetail } from '../../api'
import { agileApi, type IterationOut, type ScaleOut, type TeamOut } from '../../api/agile'
import { Button } from '../../components/ui/Button'
import { CodeMark } from '../../components/ui/CodeMark'
import { Loading } from '../../components/ui/Skeleton'
import { Tab, TabContent, TabList, Tabs } from '../../components/ui/Tabs'
import { toast } from '../../components/ui/toast'
import { usePhone } from '../../lib/breakpoint'
import { cn } from '../../lib/cn'
import { day, localToday } from '../../lib/format'
import { tr } from '../../lib/i18n'
import { projectPath } from '../../lib/router'
import { cellAt, cellState, iterationName, misalignedLabel, phoneIterations, spanLabel, summaryParts, teamMethod } from '../../lib/scale'
import { IncrementContent } from './IncrementContent'
import { IncrementReview } from './IncrementReview'
import { IncrementSteering } from './IncrementSteering'
import { ScaleSettings, scaleKey } from './ScaleSettings'
import { ScaleTeamPanel } from './ScaleTeamPanel'

type View = 'teams' | 'content' | 'steering' | 'review'

export function IncrementsTab({ project: p }: { project: ProjectDetail }) {
  const qc = useQueryClient()
  const mobile = usePhone()
  const [incrementId, setIncrementId] = useState<string | null>(null)
  const [team, setTeam] = useState<TeamOut | null>(null)
  const [settings, setSettings] = useState(false)
  const [view, setView] = useState<View>('teams')
  const q = useQuery({ queryKey: scaleKey(p.id, incrementId), queryFn: () => agileApi.scale.get(p.id, incrementId) })
  const plan = useMutation({
    mutationFn: () => agileApi.scale.planIncrement(p.id),
    onSuccess: (out) => {
      const id = out.increment?.id ?? null
      qc.setQueryData(scaleKey(p.id, id), out)
      qc.invalidateQueries({ queryKey: ['scale', p.id] })
      setIncrementId(id)
      toast.success(tr('Incrément {name} planifié', { name: out.increment?.name ?? '' }))
    },
    onError: (e: Error) => toast.error(e.message),
  })
  if (q.isPending) return <Loading text={tr('Chargement des incréments…')} />
  if (q.isError) return <p role="alert" className="m-0 text-danger">{q.error.message}</p>
  const s = q.data
  if (!s.enabled || !s.increment) {
    return (
      <div className="flex flex-col items-start gap-3">
        <p className="m-0 text-muted">{s.reason ? tr(s.reason) : tr('Agile à l’échelle n’est pas actif sur ce programme.')}</p>
        {s.can_edit && <Button onClick={() => setSettings(true)}>{tr('Régler la cadence')}</Button>}
        {settings && <ScaleSettings project={p} open={settings} onOpenChange={setSettings} />}
      </div>
    )
  }
  const inc = s.increment
  const at = s.increments.findIndex((i) => i.id === inc.id)
  const prev = at > 0 ? s.increments[at - 1] : null
  const next = at >= 0 && at < s.increments.length - 1 ? s.increments[at + 1] : null
  const teams = s.teams ?? []
  // Le bilan n'existe qu'une fois l'incrément clos ; un autre incrément revient aux équipes
  const closed = Boolean(inc.closed_at)
  const shown: View = view === 'review' && !closed ? 'teams' : view
  const nav = (
    <div className={cn('flex items-center gap-2', mobile && 'justify-between')}>
      <Button size="icon" aria-label={tr('Incrément précédent')} disabled={!prev} onClick={() => prev && setIncrementId(prev.id)}>‹</Button>
      <div aria-live="polite" className={cn(mobile ? 'text-center' : 'flex flex-wrap items-baseline gap-x-3')}>
        <h2 className="m-0 text-[length:var(--sl-panel-title)] font-semibold"><CodeMark code={inc.code} />{tr('Incrément {name}', { name: inc.name })}</h2>
        <span className="text-[length:var(--sl-text-small)] text-muted">{tr('{start} → {end}', { start: day(inc.start_date, false), end: day(inc.end_date, false) })}</span>
      </div>
      <Button size="icon" aria-label={tr('Incrément suivant')} disabled={!next} onClick={() => next && setIncrementId(next.id)}>›</Button>
    </div>
  )
  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-3 print:hidden">
        {nav}
        {s.can_edit && (
          <div className="flex flex-wrap gap-2">
            <Button onClick={() => setSettings(true)}>{tr('Régler la cadence')}</Button>
            <Button variant="primary" disabled={plan.isPending} onClick={() => plan.mutate()}>{tr('Planifier un incrément')}</Button>
          </div>
        )}
      </div>
      <Tabs value={shown} onValueChange={(v) => setView(v as View)}>
        <div className="print:hidden">
          <TabList label={tr('Vue de l’incrément')}>
            <Tab value="teams">{mobile ? tr('Équipes') : tr('Équipes et itérations')}</Tab>
            <Tab value="content">{mobile ? tr('Features') : tr('Features et objectifs')}</Tab>
            <Tab value="steering">{mobile ? tr('Risques') : tr('Dépendances et risques')}</Tab>
            {closed && <Tab value="review">{tr('Bilan')}</Tab>}
          </TabList>
        </div>
        <TabContent value="content" className="mt-4">
          <IncrementContent key={inc.id} project={p} incrementId={inc.id} mobile={mobile} />
        </TabContent>
        <TabContent value="steering" className="mt-4">
          <IncrementSteering key={inc.id} project={p} incrementId={inc.id} mobile={mobile} />
        </TabContent>
        {closed && (
          <TabContent value="review" className="mt-4">
            <IncrementReview key={inc.id} project={p} incrementId={inc.id} mobile={mobile} />
          </TabContent>
        )}
        <TabContent value="teams" className="mt-4 flex flex-col gap-4">
      <Summary s={s} />
      {mobile ? <PhoneCards s={s} onPick={setTeam} /> : <IncrementTable s={s} programmeName={p.name} onPick={setTeam} />}
      {(s.off_cadence ?? []).length > 0 && (
        <section className="flex flex-col gap-1.5 border-t border-line pt-2">
          <h3 id="scale-off-cadence" tabIndex={-1} className="m-0 text-[length:var(--sl-text-small)] font-semibold">{tr('Hors cadence')}</h3>
          {(s.off_cadence ?? []).map((t) => (
            <span key={t.id}>
              <a href={projectPath(t.id)} className="sl-link inline-flex min-h-[var(--sl-target-min)] items-center"><CodeMark code={t.code} />{t.name}</a>{' '}
              <span className="text-muted">
                · {teamMethod(t.method)}
                {` · ${t.method === 'scrum' || t.method === 'kanban' ? tr('retiré de la cadence') : tr('avance par ses jalons')}`}
                {t.milestone && t.milestone_date ? ` · ${tr('jalon « {name} » le {date}', { name: t.milestone, date: day(t.milestone_date, false) })}` : ''}
              </span>
            </span>
          ))}
        </section>
      )}
      {teams.length === 0 && <p className="m-0 text-muted">{tr('Aucun projet Scrum ou Kanban de ce programme ne suit la cadence.')}</p>}
      <p className="m-0 text-[length:var(--sl-text-small)] text-muted">
        {tr('Chaque cellule est le sprint de l’équipe aux dates de l’itération, dans son propre projet.')} {tr('Les points restent par équipe : ils ne s’additionnent pas.')}
      </p>
        </TabContent>
      </Tabs>
      {team && <ScaleTeamPanel programme={p} team={team} incrementId={inc.id} canEditProgramme={s.can_edit} onClose={() => setTeam(null)} />}
      {settings && <ScaleSettings project={p} open={settings} onOpenChange={setSettings} />}
    </div>
  )
}

function Summary({ s }: { s: ScaleOut }) {
  const sum = s.summary
  if (!sum) return null
  const its = s.iterations ?? []
  const ip = its.find((it) => it.ip && it.current)
  const first = its[0]
  const head = sum.current_iteration
    ? tr('Itération {n} sur {count}', { n: sum.current_iteration, count: sum.iteration_count })
    : ip
      ? tr('Innovation et planification')
      : first && localToday() < first.start
        ? tr('Commence le {date}', { date: day(first.start, false) })
        : tr('Incrément terminé')
  const kanban = (s.teams ?? []).some((t) => t.method === 'kanban')
  const warn = misalignedLabel(sum.misaligned)
  return (
    <p className="m-0">
      <strong className="font-semibold">{head}</strong>
      {summaryParts(sum, kanban).map((part) => ` · ${part}`)}
      {warn && (
        <>
          {' · '}
          <span className="font-semibold text-ink"><span aria-hidden="true">▲ </span>{warn}</span>
        </>
      )}
    </p>
  )
}

function TeamName({ t, onPick }: { t: TeamOut; onPick: (t: TeamOut) => void }) {
  return (
    <>
      <button type="button" onClick={() => onPick(t)} className="min-h-[var(--sl-target-min)] bg-transparent p-0 text-left font-semibold text-accent hover:underline">
        {t.name}
      </button>
      <span className="block text-[length:var(--sl-text-min)] text-muted">{[teamMethod(t.method), t.manager].filter(Boolean).join(' · ')}</span>
    </>
  )
}

function IncrementTable({ s, programmeName, onPick }: { s: ScaleOut; programmeName: string; onPick: (t: TeamOut) => void }) {
  const its = s.iterations ?? []
  const regular = its.filter((it) => !it.ip)
  const ip = its.find((it) => it.ip)
  const teams = s.teams ?? []
  const nextName = (() => {
    const at = s.increments.findIndex((i) => i.id === s.increment?.id)
    return s.increments[at + 1]?.name
  })()
  const head = (it: IterationOut) => (
    <th key={it.number} scope="col" className={cn('px-2 py-2.5 text-left align-bottom font-semibold', it.current && 'bg-accent-soft')}>
      <span className="block">{iterationName(it)}</span>
      <span className="block text-[length:var(--sl-text-min)] font-normal text-muted">{spanLabel(it.start, it.end)}</span>
      {it.current && <span className="block text-[length:var(--sl-text-min)] font-normal text-accent">{tr('aujourd’hui')}</span>}
    </th>
  )
  return (
    <div role="region" tabIndex={0} aria-label={tr('Équipes et itérations de {name}, tableau défilant', { name: programmeName })} className="overflow-x-auto">
      <table className="w-full border-collapse">
        <caption className="sr-only">{tr('Équipes et itérations de {name}', { name: programmeName })}</caption>
        <thead>
          <tr className="border-b border-line-strong">
            <th scope="col" className="sticky left-0 z-10 min-w-48 bg-bg py-2.5 pr-3 text-left font-semibold">{tr('Équipe')}</th>
            {regular.map(head)}
            {ip && (
              <th scope="col" className={cn('border-l border-line-strong px-2 py-2.5 text-left align-bottom font-semibold text-muted', ip.current && 'bg-accent-soft')}>
                <span className="block">{iterationName(ip)}</span>
                <span className="block text-[length:var(--sl-text-min)] font-normal">{spanLabel(ip.start, ip.end)}</span>
                {ip.current && <span className="block text-[length:var(--sl-text-min)] font-normal text-accent">{tr('aujourd’hui')}</span>}
              </th>
            )}
          </tr>
        </thead>
        <tbody>
          {teams.map((t, row) => (
            <tr key={t.id} className="border-b border-line">
              <th scope="row" className="sticky left-0 z-10 bg-bg py-2 pr-3 text-left font-normal">
                <TeamName t={t} onPick={onPick} />
              </th>
              {t.method === 'kanban' ? (
                <td colSpan={regular.length} className="p-2">
                  <span className="block border-t-2 border-line-strong px-2 py-1.5">{tr('Flux continu, sans sprint')}</span>
                  <span className="block px-2 text-[length:var(--sl-text-min)] text-muted">
                    {tr('{done} éléments terminés depuis le {date} · {doing} en cours', { done: t.flow_done ?? 0, date: day(s.increment?.start_date ?? '', false), doing: t.flow_doing ?? 0 })}
                  </span>
                </td>
              ) : (
                regular.map((it) => {
                  const c = cellAt(t, it.number)
                  const state = c ? cellState(c) : null
                  const past = !it.current && localToday() > it.end
                  return (
                    <td key={it.number} className={cn('p-2 align-top', it.current && 'bg-accent-soft')}>
                      {c && state ? (
                        <>
                          <span className={cn('block', past ? 'text-muted' : 'text-ink')}>{c.name}</span>
                          <span className={cn('block text-[length:var(--sl-text-min)]', state.warn ? 'font-semibold text-ink' : 'text-muted')}>{state.warn && <span aria-hidden="true">▲ </span>}{state.text}</span>
                        </>
                      ) : (
                        <span className="text-muted">{tr('aucun sprint')}</span>
                      )}
                    </td>
                  )
                })
              )}
              {ip && row === 0 && (
                <td rowSpan={teams.length} className={cn('border-l border-line-strong p-2 align-middle text-[length:var(--sl-text-small)] text-muted', ip.current && 'bg-accent-soft')}>
                  {nextName
                    ? tr('Commune à toutes les équipes : démonstration, rétrospective du programme, préparation de l’incrément {name}.', { name: nextName })
                    : tr('Commune à toutes les équipes : démonstration, rétrospective du programme, préparation de l’incrément suivant.')}
                </td>
              )}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function PhoneCards({ s, onPick }: { s: ScaleOut; onPick: (t: TeamOut) => void }) {
  const its = s.iterations ?? []
  const today = localToday()
  return (
    <div className="flex flex-col">
      {(s.teams ?? []).map((t) => {
        const rows =
          t.method === 'kanban'
            ? [
                { key: 'flow', name: tr('Flux continu'), text: tr('{n} en cours', { n: t.flow_doing ?? 0 }), current: true, warn: false },
                { key: 'done', name: tr('Depuis le {date}', { date: day(s.increment?.start_date ?? '', false) }), text: tr('{n} terminés', { n: t.flow_done ?? 0 }), current: false, warn: false },
              ]
            : phoneIterations(its, t, today).map((n) => {
                const it = its.find((x) => x.number === n)!
                const c = cellAt(t, n)
                const state = c ? cellState(c) : { text: tr('aucun sprint'), warn: false }
                return { key: String(n), name: iterationName(it), text: state.text, current: it.current, warn: state.warn }
              })
        return (
          <section key={t.id} className="flex flex-col gap-1.5 border-b border-line py-3">
            <button type="button" onClick={() => onPick(t)} className="flex min-h-[var(--sl-target-min)] items-center justify-between bg-transparent p-0 text-left font-semibold text-accent">
              <span>{t.name}</span>
              <span aria-hidden="true">›</span>
            </button>
            <span className="text-[length:var(--sl-text-small)] text-muted">{[teamMethod(t.method), t.manager].filter(Boolean).join(' · ')}</span>
            {rows.map((r) => (
              <div key={r.key} className={cn('flex justify-between gap-2 rounded-ui-sm px-2 py-1.5', r.current && 'bg-accent-soft')}>
                <span>{r.name}</span>
                <span className={r.warn ? 'font-semibold text-ink' : 'text-muted'}>{r.warn && <span aria-hidden="true">▲ </span>}{r.text}</span>
              </div>
            ))}
          </section>
        )
      })}
    </div>
  )
}
