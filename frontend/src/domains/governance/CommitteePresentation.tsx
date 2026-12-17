import * as RadixDialog from '@radix-ui/react-dialog'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { type ReactNode, useEffect, useId, useRef, useState } from 'react'

import { api, type CommitteeLine, type CommitteeOut } from '../../api'
import { Button } from '../../components/ui/Button'
import { CodedName, CodeMark } from '../../components/ui/CodeMark'
import { cn } from '../../lib/cn'
import { opening, presentable } from '../../lib/committeeOpening'
import { AnswerInSession } from './AnswerInSession'
import { CompliancePoints, complianceSummary } from './CommitteeCompliance'
import { reasonLabel } from '../../lib/committeeLines'
import { day, euros, localToday, otherYear, pct as percent } from '../../lib/format'
import { tr } from '../../lib/i18n'
import type { LifeEvent } from '../../lib/lifeline'
import { leadText, projectLead } from '../../lib/projectLead'
import { pendingTitle } from '../../lib/arbitrations'
import { ProjectLifeline } from '../../components/ProjectLifeline'
import { WeatherIcon } from '../../components/WeatherIcon'

export { presentable }

const toneText = { calm: 'text-calm', swell: 'text-swell', rough: 'text-rough' } as const
const toneDot = { calm: 'bg-calm', swell: 'bg-swell', rough: 'bg-rough' } as const
const weatherName = { calm: tr('Calme'), swell: tr('Houle'), rough: tr('Grosse mer') } as const

/** Adresse du comité à suivre au téléphone, ouverte avec les droits de qui la suit (0.5.2). */
const followUrl = (id: string) => `${window.location.origin}${window.location.pathname}#/comites/${id}?presentation=1`

/**
 * Mode présentation d'un comité (revue du design, 0.1.18 ; comité en séance, 0.5.2) : une
 * diapositive d'ouverture, puis un projet par page, texte agrandi. ← et → changent de page, Échap
 * quitte. Il ne montre que les lignes du dossier, déjà calculées par le serveur dans les droits de
 * la personne : un projet confidentiel ou masqué n'y figure pas. Qui tient le comité et fait
 * avancer un projet y note une décision, aussitôt au registre ; le dossier se relit à chaque page,
 * ce qu'un autre pilote a inscrit apparaît donc au changement d'écran.
 */
export function CommitteePresentation({ committee: c, open, onClose }: { committee: CommitteeOut; open: boolean; onClose: () => void }) {
  const qc = useQueryClient()
  const lines = presentable(c)
  const [at, setAt] = useState(0)
  const [follow, setFollow] = useState(false)
  // Saisie d'une décision en séance : ouverte, texte, confirmation d'abandon
  const [noting, setNoting] = useState(false)
  const [draft, setDraft] = useState('')
  const [dropping, setDropping] = useState(false)
  const [said, setSaid] = useState('')
  const noteButton = useRef<HTMLButtonElement>(null)
  const field = useId()
  useEffect(() => {
    if (open) {
      setAt(0)
      setFollow(false)
    }
  }, [open])
  // Pages : 0 = ouverture, puis un projet par page
  const pages = lines.length + 1
  const page = Math.min(at, pages - 1)
  const l: CommitteeLine | undefined = page > 0 ? lines[page - 1] : undefined
  const closeNote = () => {
    setNoting(false)
    setDraft('')
    setDropping(false)
  }
  const go = (step: number) => {
    const next = Math.min(Math.max(page + step, 0), pages - 1)
    if (next === page) return
    closeNote()
    setSaid('')
    setFollow(false)
    setAt(next)
    // Le dossier se relit à chaque changement d'écran (décisions d'un autre pilote, météo)
    void qc.invalidateQueries({ queryKey: ['committee', c.id] })
  }
  const decide = useMutation({
    mutationFn: (body: { project_id: string; text: string }) => api.committees.decide(c.id, body),
    onSuccess: (out) => {
      qc.setQueryData(['committee', c.id], out)
      void qc.invalidateQueries({ queryKey: ['committees'] })
      closeNote()
      setSaid(tr('Décision inscrite au registre du projet.'))
      requestAnimationFrame(() => noteButton.current?.focus())
    },
  })
  const cancelNote = () => {
    closeNote()
    decide.reset()
    requestAnimationFrame(() => noteButton.current?.focus())
  }
  const today = localToday()

  const late = l ? l.pending.filter((p) => p.due_date < today).length : 0
  const lead = l
    ? projectLead({ weather: l.weather, progress: l.progress ?? 0, expected: null, end: l.end_date, forecastEnd: l.forecast_end, slipDays: l.forecast_slip_days, toHandle: l.pending.length, late })
    : []
  const events: LifeEvent[] = l
    ? l.pending.map((p) => ({
        key: p.id,
        kind: 'decision',
        label: p.due_date < today ? tr('Arbitrage en retard') : tr('Arbitrage'),
        date: p.due_date,
        tone: p.due_date < today ? 'rough' : 'swell',
        title: pendingTitle(p),
      }))
    : []
  const decided = l ? (c.decisions ?? []).filter((d) => d.project_id === l.id) : []
  const o = opening(c, today)
  const nameOf = (i: number) => (i === 0 ? tr('Ouverture') : lines[i - 1]?.name)

  return (
    <RadixDialog.Root open={open} onOpenChange={(v) => !v && onClose()}>
      <RadixDialog.Portal>
        <RadixDialog.Content
          aria-describedby={undefined}
          className="sl-presentation fixed inset-0 z-70 overflow-y-auto bg-bg text-ink outline-none"
          onEscapeKeyDown={(e) => {
            // Dans la saisie, Échap annule la saisie (confirmation s'il y a du texte), sans quitter
            if (!noting) return
            e.preventDefault()
            if (dropping) setDropping(false)
            else if (draft.trim()) setDropping(true)
            else cancelNote()
          }}
          onKeyDown={(e) => {
            // ← et → ne changent pas d'écran quand le focus est dans un champ
            if ((e.target as HTMLElement).closest('textarea, input, select')) return
            if (e.key === 'ArrowRight' || e.key === 'PageDown') {
              e.preventDefault()
              go(1)
            } else if (e.key === 'ArrowLeft' || e.key === 'PageUp') {
              e.preventDefault()
              go(-1)
            }
          }}
        >
          <div className="mx-auto flex min-h-full w-full max-w-[100rem] flex-col gap-8 px-[4vw] py-8 max-sm:gap-4 max-sm:px-4 max-sm:py-3">
            <header className="flex flex-wrap items-baseline justify-between gap-3 border-b border-line pb-3 text-muted max-sm:items-center">
              <RadixDialog.Title className="m-0 text-[1em] font-normal">
                <span className="max-sm:hidden"><CodeMark code={c.code} />{c.title} · </span>
                {day(c.held_on)}
                <span className="sm:hidden"> · {page === 0 ? tr('Ouverture') : tr('Projet {n} sur {total}', { n: page, total: lines.length })}</span>
              </RadixDialog.Title>
              <span className="flex flex-wrap items-baseline gap-x-4 gap-y-1 max-sm:items-center">
                <span className="max-sm:hidden">{page === 0 ? tr('Ouverture') : tr('Projet {n} sur {total}', { n: page, total: lines.length })}</span>
                {page === 0 && (
                  <button type="button" aria-expanded={follow} onClick={() => setFollow((f) => !f)} className="sl-link bg-transparent p-0 max-sm:hidden">
                    {tr('Suivre au téléphone')}
                  </button>
                )}
                <RadixDialog.Close className="sl-link bg-transparent p-0 max-sm:min-h-11">
                  <span className="max-sm:hidden">{tr('Quitter la présentation')}</span>
                  <span className="sm:hidden">{tr('Quitter')}</span>
                </RadixDialog.Close>
              </span>
            </header>

            {follow && page === 0 && (
              <section aria-label={tr('Suivre au téléphone')} className="flex flex-col gap-2 border-l-[3px] border-accent bg-accent-soft px-4 py-3">
                <p className="m-0">{tr('Chacun ouvre cette adresse avec son propre compte et suit à son rythme, avec ses droits :')}</p>
                <p className="m-0 font-data text-[1.6em] font-semibold break-all">{followUrl(c.id)}</p>
              </section>
            )}

            {page === 0 ? (
              <main className="flex flex-1 flex-col gap-8 max-sm:gap-4">
                <h1 className="m-0 text-[2.4em] leading-tight font-display-style max-sm:text-[length:var(--sl-mobile-title)]"><CodedName code={c.code} name={c.title} lines={2} /></h1>
                <dl className="sl-presentation-figures m-0 flex flex-wrap gap-x-[6vw] gap-y-4">
                  <Figure value={String(o.presented)} label={o.presented > 1 ? tr('projets présentés') : tr('projet présenté')} />
                  {c.totals.budget_planned !== null && c.totals.budget_committed !== null && <Figure value={euros(c.totals.budget_committed)} label={tr('engagés sur {planned} prévus', { planned: euros(c.totals.budget_planned) })} />}
                  <Figure
                    value={String(o.pending)}
                    label={
                      <>
                        {o.pending > 1 ? tr('décisions attendues') : tr('décision attendue')}
                        {o.late > 0 && <span className="text-rough">{tr(', dont {n} en retard', { n: o.late })}</span>}
                      </>
                    }
                  />
                </dl>
                {complianceSummary(c) && <p className="m-0 text-[1.1em]">{complianceSummary(c)}</p>}
                {o.presented > 0 && (
                  <section aria-label={tr('Météo des projets')} className="flex flex-col gap-2">
                    <h2 className="m-0 border-b border-line pb-2 text-[1.1em] font-display-style">{tr('Météo des projets')}</h2>
                    <ul className="m-0 flex list-none flex-col gap-1.5 p-0">
                      {(['calm', 'swell', 'rough'] as const).map((w) => (
                        <li key={w} className="flex justify-between gap-4">
                          <span className="inline-flex items-center gap-2">
                            <span aria-hidden="true" className={cn('inline-block size-[0.7em] rounded-full', toneDot[w])} />
                            {weatherName[w]}
                          </span>
                          <span className="font-data">{o.weather[w]}</span>
                        </li>
                      ))}
                    </ul>
                  </section>
                )}
                {o.presented > 0 && (
                  <section aria-label={tr('Ordre du jour')} className="flex flex-col gap-2 max-sm:hidden">
                    <h2 className="m-0 border-b border-line pb-2 text-[1.1em] font-display-style">{tr('Ordre du jour')}</h2>
                    <ol className="m-0 flex list-none flex-col gap-1.5 p-0">
                      {o.agenda.map((x, i) => (
                        <li key={x.id} className="flex flex-wrap justify-between gap-x-4">
                          <strong className="font-semibold">
                            {i + 1}. <CodeMark code={x.code} />{x.name}
                          </strong>
                          <span className={x.weather ? toneText[x.weather] : 'text-muted'}>{agendaNote(x)}</span>
                        </li>
                      ))}
                      {o.more > 0 && <li className="text-muted">{o.more > 1 ? tr('… et {n} autres projets', { n: o.more }) : tr('… et 1 autre projet')}</li>}
                    </ol>
                  </section>
                )}
                {o.presented === 0 && <p className="m-0 text-muted">{tr('Aucun projet à présenter dans ce dossier.')}</p>}
                {o.confidential > 0 && <p className="m-0 text-muted">{o.confidential > 1 ? tr('{n} projets confidentiels comptés, non présentés.', { n: o.confidential }) : tr('1 projet confidentiel compté, non présenté.')}</p>}
              </main>
            ) : l ? (
              <main className="flex flex-1 flex-col gap-8 max-sm:gap-4">
                <div className="flex flex-col gap-3">
                  <h1 className="m-0 text-[2.4em] leading-tight font-display-style max-sm:text-[length:var(--sl-mobile-title)]"><CodedName code={l.code} name={l.name} lines={2} /></h1>
                  <p className="sl-lead max-w-none text-[1.5em]! max-sm:text-[1em]!">
                    {/* Le libellé n'est pas lu sur un paragraphe (aria-prohibited-attr) : texte réservé aux lecteurs d'écran, le reste est visuel */}
                    <span className="sr-only">{leadText(lead)}</span>
                    {lead.map((part, i) => (
                      <span key={i} aria-hidden="true" className={part.tone ? toneText[part.tone] : undefined}>
                        {part.weather && (
                          <span className="mr-2 inline-block align-[-0.1em]">
                            <WeatherIcon weather={part.weather} size={30} />
                          </span>
                        )}
                        {part.text.startsWith(',') ? part.text : `${i ? ' ' : ''}${part.text}`}
                      </span>
                    ))}
                  </p>
                  {l.reasons && l.reasons.length > 0 && <p className="m-0 text-muted">{tr('À l’ordre du jour : {why}', { why: l.reasons.map(reasonLabel).join(' · ') })}</p>}
                </div>

                <dl className="sl-presentation-figures m-0 flex flex-wrap gap-x-[6vw] gap-y-4">
                  {l.progress !== null && <Figure value={percent(l.progress)} label={tr('avancement')} />}
                  {l.budget_planned !== null && <Figure value={euros(l.budget_committed)} label={tr('engagés sur {planned}', { planned: euros(l.budget_planned) })} />}
                  {l.end_date && <Figure value={day(l.end_date, otherYear(l.end_date, today))} label={l.forecast_end && (l.forecast_slip_days ?? 0) > 0 ? tr('fin prévue · projetée au {date}', { date: day(l.forecast_end, otherYear(l.forecast_end, today)) }) : tr('fin prévue')} />}
                  {l.delta_weeks ? <Figure value={l.delta_weeks > 0 ? tr('+{n} sem.', { n: l.delta_weeks }) : tr('−{n} sem.', { n: Math.abs(l.delta_weeks) })} label={tr('fin déclarée face au plan validé')} /> : null}
                  {l.worst_risk && <Figure value={l.worst_risk} label={tr('pire risque ouvert')} small />}
                </dl>

                <div className="max-sm:hidden">
                  <ProjectLifeline start={l.start_date} end={l.end_date} today={today} progress={l.progress ?? 0} forecastEnd={(l.forecast_slip_days ?? 0) > 0 ? l.forecast_end : null} slipDays={l.forecast_slip_days} events={events} />
                </div>

                {(l.compliance ?? []).length > 0 && (
                  <section aria-label={tr('Conformité')} className="flex flex-col gap-2">
                    <h2 className="m-0 border-b border-line pb-2 text-[1.1em] font-display-style">{tr('Conformité')}</h2>
                    <CompliancePoints line={l} large />
                  </section>
                )}

                {l.pending.length > 0 && (
                  <section aria-label={tr('À décider en séance')} className="flex flex-col gap-2">
                    <h2 className="m-0 border-b border-line pb-2 text-[1.1em] font-display-style">{tr('À décider en séance')}</h2>
                    {l.pending.map((p) => (
                      <div key={p.id} className="flex flex-wrap items-baseline justify-between gap-x-6 gap-y-2">
                        <strong className="font-semibold">{pendingTitle(p)}</strong>
                        <span className={cn('whitespace-nowrap', p.due_date < today ? 'font-semibold text-rough' : 'text-muted')}>
                          {p.due_date < today ? tr('attendu depuis le {date}', { date: day(p.due_date, false) }) : tr('pour le {date}', { date: day(p.due_date, false) })} · {p.recipient}
                        </span>
                        <AnswerInSession committeeId={c.id} pending={p} />
                      </div>
                    ))}
                  </section>
                )}

                {(decided.length > 0 || said) && (
                  <section aria-label={tr('Décisions de la séance')} className="flex flex-col gap-2">
                    <h2 className="m-0 border-b border-line pb-2 text-[1.1em] font-display-style">{tr('Décisions de la séance')}</h2>
                    {decided.map((d) => (
                      <p key={d.id} className="m-0 border-l-[3px] border-accent bg-accent-soft px-3 py-1.5">
                        <CodeMark code={d.code} />
                        {d.text} <span className="text-muted">{d.author ? tr('Au registre · {who}', { who: d.author }) : tr('Au registre')}</span>
                      </p>
                    ))}
                  </section>
                )}
                {/* Résultat annoncé (lecteur d'écran) : toujours présent, rempli après l'inscription */}
                <p role="status" className={said ? 'm-0 text-[length:var(--sl-text-small)] text-calm' : 'sr-only'}>
                  {said}
                </p>

                {l.can_decide && !c.closed && (
                  <section
                    aria-label={tr('Noter une décision')}
                    className={cn('flex flex-col gap-2', noting && 'max-sm:fixed max-sm:inset-0 max-sm:z-10 max-sm:overflow-y-auto max-sm:bg-bg max-sm:p-4')}
                  >
                    {!noting ? (
                      <div>
                        <Button ref={noteButton} variant="secondary" onClick={() => { setSaid(''); setNoting(true) }}>
                          {tr('Noter une décision')}
                        </Button>
                      </div>
                    ) : (
                      <form
                        className="flex flex-col gap-2 max-sm:flex-1"
                        onSubmit={(e) => {
                          e.preventDefault()
                          if (draft.trim()) decide.mutate({ project_id: l.id, text: draft.trim() })
                        }}
                      >
                        <h2 className="m-0 border-b border-line pb-2 text-[1.1em] font-display-style max-sm:hidden">{tr('Noter une décision')}</h2>
                        <p className="m-0 font-semibold sm:hidden"><CodeMark code={l.code} />{l.name}</p>
                        <label htmlFor={field}>{tr('Décision du comité, datée du jour, inscrite au registre du projet')}</label>
                        <textarea
                          id={field}
                          autoFocus
                          maxLength={2000}
                          value={draft}
                          onChange={(e) => setDraft(e.target.value)}
                          className="min-h-[4.5em] w-full rounded-ui-sm border border-line-strong bg-surface px-3 py-2 text-[1.2em] text-ink max-sm:min-h-36 max-sm:text-[1em]"
                        />
                        {decide.isError && (
                          <p role="alert" className="m-0 text-danger">
                            {(decide.error as Error).message}
                          </p>
                        )}
                        {dropping ? (
                          <div role="group" aria-label={tr('Abandonner la saisie ?')} className="flex flex-wrap items-center gap-2">
                            <span>{tr('Abandonner la saisie ?')}</span>
                            <Button type="button" variant="secondary" autoFocus onClick={() => setDropping(false)}>
                              {tr('Continuer la saisie')}
                            </Button>
                            <Button type="button" variant="ghost" onClick={cancelNote}>
                              {tr('Abandonner')}
                            </Button>
                          </div>
                        ) : (
                          <div className="flex flex-wrap gap-2 max-sm:mt-auto max-sm:[&>*]:flex-1">
                            <Button type="submit" variant="primary" disabled={!draft.trim() || decide.isPending}>
                              {tr('Inscrire au registre')}
                            </Button>
                            <Button type="button" variant="ghost" onClick={() => (draft.trim() ? setDropping(true) : cancelNote())}>
                              {tr('Annuler')}
                            </Button>
                          </div>
                        )}
                        <p className="m-0 text-[0.9em] text-hint">{tr('Une décision inscrite ne se modifie pas : elle se remplace, depuis le registre du projet. Dans ce champ, ← → et Échap ne changent pas d’écran ; Échap annule la saisie.')}</p>
                      </form>
                    )}
                  </section>
                )}
              </main>
            ) : null}

            {pages > 1 && (
              <>
                <footer className="flex items-center justify-between gap-4 border-t border-line pt-3 text-muted max-sm:hidden">
                  <button type="button" disabled={page === 0} onClick={() => go(-1)} className="max-w-[40%] truncate bg-transparent p-0 text-left text-accent hover:underline disabled:invisible">
                    ‹ {nameOf(page - 1)}
                  </button>
                  <span aria-hidden="true" className="flex gap-1.5">
                    {Array.from({ length: pages }, (_, i) => (
                      <span key={i} className={cn('size-2.5 rounded-full', i === page ? 'bg-ink' : 'bg-line')} />
                    ))}
                  </span>
                  <button type="button" disabled={page === pages - 1} onClick={() => go(1)} className="max-w-[40%] truncate bg-transparent p-0 text-right text-accent hover:underline disabled:invisible">
                    {nameOf(page + 1)} ›
                  </button>
                </footer>
                {/* Téléphone : Précédent et Suivant en bas, 44 px au moins */}
                <footer className="sticky bottom-0 -mx-4 flex gap-2 border-t border-line bg-bg px-4 py-2 sm:hidden [&>*]:flex-1">
                  <Button type="button" variant="secondary" disabled={page === 0} onClick={() => go(-1)}>
                    {tr('Projet précédent')}
                  </Button>
                  <Button type="button" variant="secondary" disabled={page === pages - 1} onClick={() => go(1)}>
                    {tr('Projet suivant')}
                  </Button>
                </footer>
              </>
            )}
          </div>
        </RadixDialog.Content>
      </RadixDialog.Portal>
    </RadixDialog.Root>
  )
}

/** Ce que l'ordre du jour dit d'un projet : sa météo, puis la décision attendue ou le recul de sa fin. */
function agendaNote(l: CommitteeLine): string {
  const parts = [l.weather ? weatherName[l.weather].toLocaleLowerCase('fr') : null]
  if (l.pending.length > 0) parts.push(tr('décision attendue'))
  else if ((l.forecast_slip_days ?? 0) > 0) parts.push(tr('fin projetée +{n} sem.', { n: Math.max(1, Math.round((l.forecast_slip_days ?? 0) / 7)) }))
  return parts.filter(Boolean).join(' · ')
}

function Figure({ value, label, small }: { value: string; label: ReactNode; small?: boolean }) {
  return (
    <div className="flex min-w-0 flex-col">
      <dd className={cn('m-0 font-data font-semibold', small ? 'max-w-[28rem] text-[1.1em] leading-snug' : 'text-[2.2em] leading-tight max-sm:text-[1.5em]')}>{value}</dd>
      <dt className="text-[0.85em] text-muted">{label}</dt>
    </div>
  )
}
