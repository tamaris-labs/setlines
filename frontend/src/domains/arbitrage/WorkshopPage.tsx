import { useMutation, useQueries, useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useMemo, useState } from 'react'

import { api, type DecisionContextProjects, type PeakView, type SavedScenario } from '../../api'
import { scenariosQuery } from './PeakScenarios'
import { Badge } from '../../components/ui/Badge'
import { Button, linkButton } from '../../components/ui/Button'
import { Card } from '../../components/ui/Card'
import { CodeMark } from '../../components/ui/CodeMark'
import { Combobox } from '../../components/ui/Combobox'
import { Select } from '../../components/ui/Field'
import { ScreenHeader } from '../../components/ui/ScreenHeader'
import { OptionCompare } from './OptionCompare'
import { askConfirm } from '../../components/ui/confirm'
import { toast } from '../../components/ui/toast'
import { replacedBaseline } from '../../lib/coherence'
import { dateLang, day } from '../../lib/format'
import { projectPath } from '../../lib/router'
import { buildTree, walk } from '../../lib/indicators'
import {
  CONFLICT_DEFINITION,
  conflictsTouching,
  contextText,
  decodeContext,
  filterLabel,
  indicatorLabel,
  originHref,
  originLabel,
  peakHref,
  projectsAtRisk,
  scopeSentence,
  teamMonthConflicts,
  type DecisionContext,
} from '../../lib/decisionContext'
import { asArbitrationOption, clause, facts, synthesis, workshopLead, type OptionFacts } from '../../lib/workshop'
import { monthsShort, tr } from '../../lib/i18n'
import { QueryState } from '../../components/ui/QueryState'
import { HelpFold } from '../../components/ui/HelpFold'

const SHORT = monthsShort()
const monthLabel = (iso: string) => `${SHORT[Number(iso.slice(5, 7)) - 1]} ${iso.slice(0, 4)}`

/**
 * Atelier de décision, version pilote (ambition de design, étape 3) : la situation calculée,
 * deux options issues des scénarios enregistrés, la phrase de synthèse par gabarit, puis la
 * décision. Réservé aux pilotes, comme Peak ; aucun calcul nouveau : tout vient de Peak.
 */
export function WorkshopPage() {
  const qc = useQueryClient()
  const base = useQuery({ queryKey: ['peak'], queryFn: api.peak.get, retry: false })
  const saved = useQuery({ ...scenariosQuery, enabled: base.data?.can_simulate === true })
  const [picked, setPicked] = useState<[string, string]>(['', ''])
  const [reason, setReason] = useState('')
  const [edited, setEdited] = useState(false)
  // Contexte d'origine (A02) : relu à chaque ouverture, avec les droits de la personne
  const hash = window.location.hash
  const context = useMemo(() => decodeContext(hash.split('?')[1] ?? ''), [hash])
  const ids = context?.ids ?? []
  const signal = useQuery({
    queryKey: ['peak-context', ids.join(',')],
    queryFn: () => api.peak.context(ids),
    enabled: ids.length > 0,
    retry: false,
  })
  const wantsScope = Boolean(context?.lens && context.path.length)
  const map = useQuery({ queryKey: ['map', null], queryFn: () => api.map(null), enabled: wantsScope, retry: false })
  const scopeNames = useMemo(() => {
    if (!context?.lens || !map.data) return []
    return walk(buildTree(map.data, context.lens, context.then), context.path)
      .slice(1)
      .map((n) => n.name)
  }, [context, map.data])
  const scope = context ? filterLabel(context, scopeNames) : null

  const list = useMemo(() => saved.data ?? [], [saved.data])
  useEffect(() => {
    if (list.length >= 2 && !picked[0] && !picked[1]) setPicked([list[1].id, list[0].id])
  }, [list, picked])
  const chosen = picked.map((id) => list.find((s) => s.id === id)).filter((s): s is SavedScenario => Boolean(s))
  const views = useQueries({
    queries: chosen.map((s) => ({ queryKey: ['peak', 'compare', s.id], queryFn: () => api.peak.simulate(s.scenario), staleTime: 30_000 })),
  })
  const options: OptionFacts[] =
    base.data && views.every((v) => v.data) ? chosen.map((s, i) => facts(s.name, base.data as PeakView, views[i].data as PeakView)) : []
  const sentence = base.data ? synthesis(base.data.summary.conflicts, options) : ''
  const head = base.data ? workshopLead(base.data.summary.conflicts, options) : { lead: '', detail: '' }
  useEffect(() => {
    if (!edited) setReason(sentence)
  }, [sentence, edited])

  const validate = useMutation({
    mutationFn: (s: SavedScenario) =>
      api.peak.validate({
        ...s.scenario,
        reason: reason.trim() || s.name,
        name: s.name,
        // Décision rejouable : les options comparées restent lisibles plus tard
        options: chosen.map((c, i) => ({ name: c.name, text: options[i] ? clause(options[i]) : null, chosen: c.id === s.id })),
      }),
    onSuccess: (next, s) => {
      qc.setQueryData(['peak'], next)
      qc.invalidateQueries({ queryKey: ['projects'] })
      toast.success(tr('« {name} » validé : nouveau plan de référence', { name: s.name }))
    },
    onError: (e: Error) => toast.error(e.message),
  })

  if (!base.data)
    return (
      <QueryState query={base} shape="block" fallback={tr('L’atelier ne s’est pas chargé.')}>
        {() => null}
      </QueryState>
    )
  // Scénarios refusés (403) : l'atelier ne dit pas « aucun scénario », il dit l'accès réservé (QueryState)
  if (!saved.data)
    return (
      <QueryState query={saved} shape="block" fallback={tr('L’atelier ne s’est pas chargé.')}>
        {() => null}
      </QueryState>
    )
  const b = base.data

  return (
    <div className="flex flex-col gap-5">
      {/* Le verdict en phrase de tête, le détail en précision (0.3.1, lots 2 et 3 ; revue des parcours 0.9.2) */}
      <ScreenHeader title={tr('Atelier de décision')} lead={head.lead || undefined} note={head.detail || undefined}>
        {!sentence && (
          <HelpFold id="atelier">{tr('Deux scénarios enregistrés dans l’arbitrage deviennent deux options : l’atelier les compare au plan validé, dit en une phrase ce qui les sépare, puis vous décidez.')}</HelpFold>
        )}
      </ScreenHeader>

      {context && <Origin context={context} scope={scope} signal={signal.data ?? null} signalError={signal.isError} view={b} />}

      {list.length < 2 ? (
        <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
        <Card className="flex flex-col items-start gap-3 p-5">
          <h2 className="m-0 text-[length:var(--sl-panel-title)] font-display-style">{tr('Préparer deux options')}</h2>
          <p className="m-0 max-w-3xl">{tr('{v} Pour décider, il faut deux options. Dans Arbitrage{v2} : préparez une première option (rang, suspension, renfort), « Enregistrer… », puis la seconde. L’atelier les comparera ici au plan validé.', { v: list.length === 0 ? tr('Aucun scénario enregistré pour l’instant.') : tr('Un seul scénario enregistré : il en faut un second.'), v2: context && ids.length ? tr(', les projets du signal sont mis en évidence') : '' })}</p>
          <a className={linkButton('primary')} href={peakHref(context)}>
            {list.length === 0 ? tr('Préparer deux options dans l’arbitrage') : tr('Préparer la seconde option dans l’arbitrage')}
          </a>
        </Card>
        <Situation view={b} signalIds={signalIds(signal.data)} />
        </div>
      ) : (
        <div className="grid gap-4 lg:grid-cols-[minmax(0,0.9fr)_minmax(0,1.6fr)]">
          <Situation view={b} signalIds={signalIds(signal.data)} />
          <OptionCompare
            list={list}
            picked={picked}
            onPick={(slot, id) => setPicked((p) => (slot === 0 ? [id, p[1]] : [p[0], id]))}
            options={options}
            loading={chosen.length > 0 && options.length === 0}
          />
        </div>
      )}

      {options.length === 2 && (
        <Card className="flex flex-col gap-3 p-5">
          <div className="flex flex-col gap-1">
            <h2 className="m-0 text-[length:var(--sl-panel-title)] font-display-style">{tr('Justification')}</h2>
            <span className="text-muted">{tr('Préparée à partir des chiffres ; modifiez-la librement. Elle accompagne la validation au journal et dans le plan de référence.')}</span>
          </div>
          <label className="flex flex-col gap-1">
            <span className="sr-only">{tr('Justification de la décision')}</span>
            <textarea
              className="w-full rounded-ui-sm border border-line-strong bg-surface p-3 leading-relaxed text-ink focus-visible:border-focus"
              rows={3}
              value={reason}
              maxLength={1000}
              onChange={(e) => {
                setEdited(true)
                setReason(e.target.value)
              }}
            />
          </label>
          <div className="flex flex-wrap items-center justify-end gap-2">
            {chosen.map((s) => (
              <Button
                key={s.id}
                variant="secondary"
                // Nom d'option long : il passe à la ligne au lieu de déborder au téléphone (C23)
                className="h-auto! min-h-[var(--sl-target-min)] max-w-full shrink! whitespace-normal! py-1.5 text-left"
                disabled={!b.can_validate || validate.isPending}
                title={b.can_validate ? undefined : tr('Réservé aux pilotes de toute l’organisation')}
                onClick={async () => {
                  // B-39 : la confirmation nomme l'option validée et le plan de référence qu'elle remplace
                  const ok = await askConfirm(
                    tr('Valider « {name} » ?', { name: s.name }),
                    `${tr('L’option « {name} » est appliquée (rangs, suspensions) et devient le nouveau plan de référence.', { name: s.name })} ${replacedBaseline(b.baseline)}`,
                    tr('Valider et figer'),
                  )
                  if (ok) validate.mutate(s)
                }}
              >{tr('Valider « {name} »', { name: s.name })}</Button>
            ))}
            <span className="order-first mr-auto min-w-48 flex-1 text-[length:var(--sl-text-small)] text-muted">
              {b.can_validate ? tr('La validation applique l’option et fige un nouveau plan de référence.') : tr('Seul un pilote de toute l’organisation valide : demandez-lui l’arbitrage ci-dessous.')}
            </span>
          </div>
          <SendArbitration
            view={b}
            options={options}
            reason={edited ? reason : null}
            context={context ? contextText(context, { scope, signal: signal.data?.projects.length ?? ids.length, conflicts: b.summary.conflicts, observedLabel: context.observed ? day(context.observed) : null }) : null}
          />
        </Card>
      )}
    </div>
  )
}

const signalIds = (d: DecisionContextProjects | undefined) => new Set((d?.projects ?? []).map((p) => p.id))

/**
 * « D'où vient cette décision » : origine, date, filtre, indicateur et projets du signal, relus
 * avec les droits du moment ; puis pourquoi l'atelier raisonne sur tout le portefeuille.
 */
function Origin({
  context,
  scope,
  signal,
  signalError,
  view,
}: {
  context: DecisionContext
  scope: string | null
  signal: DecisionContextProjects | null
  signalError: boolean
  view: PeakView
}) {
  const visible = signal?.projects ?? []
  const touching = conflictsTouching(view.conflicts, visible.map((p) => p.id))
  const ind = indicatorLabel(context)
  const rows: [string, string][] = [
    [tr('Origine'), originLabel[context.from]],
    [tr('Observé le'), context.observed ? day(context.observed) : '—'],
    ...(scope ? ([[tr('Filtre'), scope]] as [string, string][]) : []),
    ...(ind ? ([[tr('Indicateur'), context.indicator === 'protected' && signal ? `${ind} : ${projectsAtRisk(visible.length)}` : ind]] as [string, string][]) : []),
  ]
  return (
    <Card aria-labelledby="origine-decision" className="flex flex-col gap-3 p-5">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 id="origine-decision" className="m-0 text-[length:var(--sl-panel-title)] font-display-style">{tr('D’où vient cette décision')}</h2>
        <a className={linkButton('ghost', 'sm')} href={originHref(context)}>{tr('Retour à {originLabel}', { originLabel: originLabel[context.from] })}</a>
      </div>
      <dl className="m-0 grid gap-x-6 gap-y-1 sm:grid-cols-[auto_minmax(0,1fr)]">
        {rows.map(([label, value]) => (
          <div key={label} className="contents">
            <dt className="text-muted">{label}</dt>
            <dd className="m-0">{value}</dd>
          </div>
        ))}
      </dl>
      {context.ids.length > 0 && (
        <div className="flex flex-col gap-1.5 border-t border-line pt-3">
          <span className="text-[length:var(--sl-text-min)] tracking-wide text-muted uppercase">{tr('Projets du signal, relus avec vos droits aujourd’hui')}</span>
          {signalError ? (
            <p className="m-0 text-muted">{tr('Les projets du signal n’ont pas pu être relus.')}</p>
          ) : !signal ? (
            <p className="m-0 text-muted">{tr('Lecture des projets…')}</p>
          ) : (
            <>
              {visible.length > 0 && (
                <ul className="m-0 flex list-none flex-col gap-1 p-0">
                  {visible.map((p) => (
                    <li key={p.id} className="flex flex-wrap items-center gap-2">
                      <a href={projectPath(p.id)}><CodeMark code={view.projects.find((x) => x.id === p.id)?.code} />{p.name}</a>
                      {context.indicator === 'protected' &&
                        (p.protected_risk ? <Badge tone="rough">{tr('toujours menacée')}</Badge> : <Badge tone="calm">{tr('n’est plus menacée')}</Badge>)}
                    </li>
                  ))}
                </ul>
              )}
              {signal.missing > 0 && (
                <p className="m-0 text-[length:var(--sl-text-small)] text-muted">{tr('{v} (ou ont été supprimés) : ils ne sont pas repris.', { v: signal.missing > 1 ? tr('{missing} projets du signal ne vous sont plus visibles', { missing: signal.missing }) : tr('Un projet du signal ne vous est plus visible') })}</p>
              )}
            </>
          )}
        </div>
      )}
      <p className="m-0 rounded-ui-sm bg-sunken px-3 py-2 text-[length:var(--sl-text-small)]">
        {context.indicator === 'protected' && signal ? (
          <>{tr('Deux unités différentes : le signal compte')}{' '}<strong>{projectsAtRisk(visible.length)}</strong>{' '}{tr('; l’atelier compte')}{' '}<strong>{teamMonthConflicts(view.summary.conflicts)}</strong>.{' '}
          </>
        ) : null}
        {scopeSentence(scope, view.summary.conflicts, touching)}
      </p>
    </Card>
  )
}

function Situation({ view, signalIds: lit }: { view: PeakView; signalIds: Set<string> }) {
  const conflicts = view.conflicts.slice(0, 6)
  const n = view.summary.conflicts
  return (
    <Card className="flex w-full flex-col gap-3 p-5">
      <span className="text-[length:var(--sl-text-min)] tracking-wide text-muted uppercase">{tr('Situation · plan validé · portefeuille entier')}</span>
      <h2 className="m-0 text-[length:var(--sl-panel-title)] font-display-style">{n ? tr('{teamMonthConflicts} sur dates protégées', { teamMonthConflicts: teamMonthConflicts(n) }) : tr('Aucun mois d’équipe en surcharge sur dates protégées')}</h2>
      <p className="m-0 text-[length:var(--sl-text-small)] text-muted">{CONFLICT_DEFINITION}</p>
      {/* Conflits repliés (0.3.1, lot 3) : la phrase de tête les compte, le détail s'ouvre à la demande */}
      {conflicts.length > 0 && (
        <details className="[&[open]>summary]:mb-1">
          <summary className="cursor-pointer font-semibold text-accent">{tr('Voir les conflits')}</summary>
        <ul className="m-0 flex list-none flex-col p-0">
          {conflicts.map((c, i) => {
            const touched = (c.project_ids ?? []).some((id) => id !== null && lit.has(id))
            return (
              <li key={i} className="flex flex-col border-t border-line py-2 first:border-t-0">
                <span className="flex flex-wrap items-center gap-x-2">
                  <span>
                    <span className="font-semibold">{c.team}</span>, {monthLabel(c.month)} : <span className="font-data text-rough">{tr('+{n} jours', { n: Math.round(c.overflow) })}</span>
                  </span>
                  {touched && <Badge tone="swell">{tr('signal')}</Badge>}
                </span>
                <span className="text-[length:var(--sl-text-small)] text-muted">
                  {c.projects.map((name, k) => {
                    const id = c.project_ids?.[k]
                    return (
                      <span key={k}>
                        {k > 0 && ', '}
                        <span className={id && lit.has(id) ? 'font-semibold text-ink' : undefined}><CodeMark code={id ? view.projects.find((x) => x.id === id)?.code : null} />{name}</span>
                      </span>
                    )
                  })}
                </span>
              </li>
            )
          })}
        </ul>
        </details>
      )}
      {view.hypotheses && view.hypotheses.length > 0 && (
        <div className="flex flex-col gap-1.5 border-t border-line pt-3">
          <span className="text-[length:var(--sl-text-min)] tracking-wide text-muted uppercase">{tr('Hypothèses du calcul')}</span>
          <ul className="m-0 flex list-none flex-col gap-1 p-0 text-[length:var(--sl-text-small)]">
            {view.hypotheses.map((h) => (
              <li key={h.key} className={h.warn ? 'text-ink' : 'text-muted'}>
                {h.warn && <Badge tone="swell" className="mr-1.5">{tr('à vérifier')}</Badge>}
                {h.text}
              </li>
            ))}
          </ul>
        </div>
      )}
    </Card>
  )
}

const inDays = (n: number) => {
  const d = new Date()
  d.setDate(d.getDate() + n)
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
}

/**
 * La justification part en demande d'arbitrage (V1) : rattachée à un projet que vous pilotez,
 * adressée à une personne qui peut le lire, les deux options et leurs conséquences en clair.
 */
function SendArbitration({ view, options, reason, context }: { view: PeakView; options: OptionFacts[]; reason: string | null; context: string | null }) {
  const projects = view.projects.filter((p) => !p.masked)
  // Par défaut : le projet le plus touché par les options, sinon un projet à date protégée
  const touched = [...options.map((o) => o.worst?.id), ...options.flatMap((o) => o.changed.map((c) => c.id))].filter(Boolean)
  const guess = projects.find((p) => p.id === touched[0]) ?? projects.find((p) => p.protected) ?? projects[0]
  const [open, setOpen] = useState(false)
  const [projectId, setProjectId] = useState(guess?.id ?? '')
  const [recipient, setRecipient] = useState('')
  const [due, setDue] = useState(inDays(7))
  const [recommended, setRecommended] = useState<number | null>(null)
  const [sent, setSent] = useState<string | null>(null)
  const recipients = useQuery({
    queryKey: ['arbitration-recipients', projectId],
    queryFn: () => api.arbitrations.recipients(projectId),
    enabled: open && Boolean(projectId),
    retry: false,
  })
  const send = useMutation({
    mutationFn: () =>
      api.arbitrations.add(projectId, {
        recipient_id: recipient,
        // Le destinataire relit avec ses propres droits : le texte préparé ne porte aucun montant
        // (le coût d'un renfort suit dans l'option, filtré selon ses droits) et le contexte aucun nom
        question: [
          tr('Atelier de décision : quelle option retenir ?'),
          context,
          synthesis(view.summary.conflicts, options, { amounts: false }),
        ]
          .filter(Boolean)
          .join(' ')
          .slice(0, 2000),
        options: options.map(asArbitrationOption),
        recommended,
        rationale: (reason ?? synthesis(view.summary.conflicts, options, { amounts: false })).trim() || null,
        due_date: due,
      }),
    onSuccess: () => {
      setSent(projectId)
      setOpen(false)
      // Le retour nomme la personne prévenue (0.7.2)
      const to = recipients.data?.find((r) => r.id === recipient)?.name
      toast.success(to ? tr('Demande d’arbitrage envoyée à {name}', { name: to }) : tr('Demande d’arbitrage envoyée'))
    },
    onError: (e: Error) => toast.error(e.message),
  })
  if (sent)
    return (
      <p className="m-0 border-t border-line pt-3">{tr('Demande envoyée : elle se suit dans le panneau Arbitrages de')}{' '}<a href={`${projectPath(sent)}?onglet=gouvernance`}>{projects.find((p) => p.id === sent)?.name}</a>.
      </p>
    )
  if (!open)
    return (
      <div className="border-t border-line pt-3">
        <Button variant="secondary" onClick={() => setOpen(true)}>{tr('Demander l’arbitrage…')}</Button>
      </div>
    )
  return (
    <form
      className="flex flex-col gap-3 border-t border-line pt-3"
      onSubmit={(e) => {
        e.preventDefault()
        if (projectId && recipient && due) send.mutate()
      }}
    >
      <span className="font-semibold">{tr('Demander l’arbitrage')}</span>
      <div className="grid gap-3 sm:grid-cols-2">
        <label className="flex flex-col gap-1 text-[length:var(--sl-text-small)] text-muted">{tr('Projet de rattachement (vous en êtes responsable ou pilote)')}<Select
            value={projectId}
            onChange={(e) => {
              setProjectId(e.target.value)
              setRecipient('')
            }}
          >
            {projects.map((p) => (
              <option key={p.id} value={p.id}>
                {p.name}
              </option>
            ))}
          </Select>
        </label>
        <div className="flex flex-col gap-1 text-[length:var(--sl-text-small)] text-muted">{tr('Destinataire')}
          <Combobox aria-label={tr('Destinataire')} value={recipient} onChange={setRecipient} disabled={!recipients.data} placeholder={recipients.isError ? tr('Vous ne pilotez pas ce projet') : recipients.isPending ? tr('Chargement…') : tr('Choisir une personne')} options={(recipients.data ?? []).map((r) => ({ id: r.id, label: r.name, hint: r.title ?? undefined }))} recentKey="person" />
        </div>
        <label className="flex flex-col gap-1 text-[length:var(--sl-text-small)] text-muted">{tr('Réponse attendue le')}<input type="date" lang={dateLang()} value={due} min={inDays(0)} onChange={(e) => setDue(e.target.value)} className="h-control rounded-ui-sm border border-line-strong bg-surface px-3 text-ink" />
        </label>
        <fieldset className="m-0 flex flex-col gap-1 border-0 p-0 text-[length:var(--sl-text-small)] text-muted">
          <legend className="mb-1 p-0">{tr('Votre recommandation')}</legend>
          <div className="flex flex-wrap gap-3 text-ink">
            {[null, ...options.map((_, i) => i)].map((i) => (
              <label key={String(i)} className="flex items-center gap-1.5">
                <input type="radio" name="recommended" checked={recommended === i} onChange={() => setRecommended(i)} />
                {i === null ? tr('Aucune') : options[i].name}
              </label>
            ))}
          </div>
        </fieldset>
      </div>
      <p className="m-0 text-[length:var(--sl-text-small)] text-muted">{tr('{v}Le texte préparé ne porte aucun montant : le destinataire relit les options avec ses propres droits.', { v: context ? `${context} ` : '' })}</p>
      <div className="flex gap-2">
        <Button type="submit" variant="primary" disabled={!recipient || send.isPending}>{tr('Envoyer la demande')}</Button>
        <Button variant="ghost" onClick={() => setOpen(false)}>{tr('Annuler')}</Button>
      </div>
    </form>
  )
}
