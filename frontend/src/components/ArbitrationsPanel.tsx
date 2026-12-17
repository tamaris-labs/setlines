import { eurosExact, localToday } from '../lib/format'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { target } from '../lib/hashTarget'
import { useEffect, useRef, useState } from 'react'

import { api, type ArbitrationDraft, type ArbitrationItem, type ProjectDetail } from '../api'
import { asInvestment, cleanDraft, optionLabel, draftProblem, impactLine, statusLabel, statusTone } from '../lib/arbitrations'
import { cn } from '../lib/cn'
import { frDate } from '../lib/instances'
import { hashParam } from '../lib/router'
import { ReassignDialog } from './ArbitrationReassign'
import { Badge } from './ui/Badge'
import { Button, SectionAction } from './ui/Button'
import { Card } from './ui/Card'
import { CodeMark } from './ui/CodeMark'
import { FormShell } from './ui/FormShell'
import { notifyError, type Issue } from '../lib/apiError'
import { plainText } from '../lib/richText'
import { Combobox } from './ui/Combobox'
import { Field, Input, RadioGroup, Textarea } from './ui/Field'
import { isBlockText, RichLine, RichText } from './ui/RichText'
import { RichTextEditor } from './ui/RichTextEditor'
import { toast } from './ui/toast'
import { tr } from '../lib/i18n'
import { scrollBehavior } from '../lib/motion'
import { coded } from '../lib/codes'

const today = () => localToday()

/** Fiche projet : demandes d'arbitrage hiérarchique, en attente puis tranchées. */
export function ArbitrationsPanel({ project }: { project: ProjectDetail }) {
  const edit = project.access.can_edit
  const list = useQuery({ queryKey: ['arbitrations', project.id], queryFn: () => api.arbitrations.list(project.id) })
  const [asking, setAsking] = useState(false)
  const [answering, setAnswering] = useState<ArbitrationItem | null>(null)
  const [reassigning, setReassigning] = useState<ArbitrationItem | null>(null)
  const ref = useRef<HTMLDivElement>(null)
  const qc = useQueryClient()

  // Arrivée depuis une notification (« #/projets/…?onglet=arbitrages »)
  useEffect(() => {
    if (hashParam('onglet') === 'arbitrages') ref.current?.scrollIntoView({ behavior: scrollBehavior(), block: 'start' })
  }, [])

  const withdraw = useMutation({
    mutationFn: (r: ArbitrationItem) => api.arbitrations.withdraw(r.id),
    onSuccess: () => {
      toast.success(tr('Demande retirée'))
      qc.invalidateQueries({ queryKey: ['arbitrations'] })
      qc.invalidateQueries({ queryKey: ['project', project.id], exact: true })
    },
    onError: (e: Error) => toast.error(e.message),
  })

  const rows = list.data ?? []
  const pending = rows.filter((r) => r.status === 'pending')
  const settled = rows.filter((r) => r.status !== 'pending')
  const section = (label: string) => (
    <p className="m-0 border-t border-line px-5 pt-3 text-[length:var(--sl-text-min)] font-semibold tracking-wide text-muted uppercase first:border-t-0">{label}</p>
  )

  return (
    <div ref={ref} id="arbitrages" className="scroll-mt-4">
      <Card className="flex flex-col">
        <div className="flex items-center justify-between gap-3 border-b border-line px-5 py-3">
          <h2 className="m-0 text-[length:var(--sl-panel-title)] font-display-style">{tr('Arbitrages')}</h2>
          {edit && <SectionAction word={tr('Arbitrage')} full={tr('Demander un arbitrage')} onClick={() => setAsking(true)} />}
        </div>
        {list.isPending && <p className="m-0 px-5 py-4 text-muted">{tr('Chargement…')}</p>}
        {!list.isPending && rows.length === 0 && (
          <p className="m-0 px-5 py-4 text-muted">{tr('Aucune demande. Une décision à obtenir d\'un supérieur sans attendre le comité de pilotage (Copil) : posez la question, proposez les options, il tranche ou renvoie en instance.')}</p>
        )}
        {pending.length > 0 && section(tr('En attente'))}
        {pending.map((r) => (
          <Row key={r.id} r={r} onAnswer={() => setAnswering(r)} onWithdraw={() => withdraw.mutate(r)} onReassign={() => setReassigning(r)} />
        ))}
        {settled.length > 0 && section(tr('Traitées'))}
        {settled.map((r) => (
          <Row key={r.id} r={r} />
        ))}
      </Card>
      {asking && <AskDialog project={project} onClose={() => setAsking(false)} />}
      {answering && <AnswerDialog r={answering} onClose={() => setAnswering(null)} />}
      {reassigning && <ReassignDialog r={reassigning} onClose={() => setReassigning(null)} />}
    </div>
  )
}

/** Motif de la recommandation : texte enrichi (0.1.14) */
function Rationale({ text }: { text: string }) {
  return (
    <div className="text-[length:var(--sl-text-small)] text-muted">
      <span>{tr('Recommandation :')} </span>
      {isBlockText(text) ? <RichText text={text} className="mt-0.5" /> : <RichLine text={text} />}
    </div>
  )
}

function Row({ r, onAnswer, onWithdraw, onReassign }: { r: ArbitrationItem; onAnswer?: () => void; onWithdraw?: () => void; onReassign?: () => void }) {
  return (
    <div className={cn('flex flex-col gap-1.5 border-t border-line px-5 py-3 first:border-t-0', r.status === 'withdrawn' && 'text-muted')} {...target('arbitrage', r.id)}>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex min-w-0 flex-1 items-baseline gap-1.5"><CodeMark code={r.code} fixed /><RichText text={r.question} className="min-w-0 flex-1 font-semibold" /></div>
        {/* Demande d'investissement (0.8.2) : le montant, pour qui voit les montants */}
        {r.kind === 'investment' && (
          <Badge tone="neutral">{r.amount != null ? tr('Investissement : {amount}', { amount: eurosExact(r.amount) }) : tr('Investissement')}</Badge>
        )}
        <Badge tone={statusTone[r.status]}>{statusLabel[r.status]}</Badge>
        {/* Revue du design (0.1.18, règle 9) : l'action là où est la question */}
        {r.can_answer && onAnswer && (
          // Bouton secondaire (0.8.3) : « Décider · n », en tête de la fiche, est l'action pleine
          <Button size="sm" variant="secondary" onClick={onAnswer}>{tr('Décider de l’arbitrage')}</Button>
        )}
      </div>
      {/* Les options côte à côte : on compare d'un regard */}
      <ol className="m-0 grid list-none grid-cols-1 gap-2 p-0 lg:grid-cols-[repeat(auto-fit,minmax(14rem,1fr))]">
        {r.options.map((o, i) => (
          <li key={i} className={cn('flex flex-col rounded-ui-sm border px-2.5 py-2', r.chosen === i ? 'border-ink font-semibold' : r.recommended === i && r.status === 'pending' ? 'border-accent' : 'border-line')}>
            <span>
              {String.fromCharCode(65 + i)}. {optionLabel(r.kind === 'investment', o.label)}
              {r.recommended === i && <span className="text-accent">{tr('· recommandée')}</span>}
              {r.chosen === i && <span className="font-normal text-muted">{tr('· retenue')}</span>}
            </span>
            {impactLine(o) && <span className="text-[length:var(--sl-text-small)] font-normal text-muted">{impactLine(o)}</span>}
          </li>
        ))}
      </ol>
      {r.rationale && <Rationale text={r.rationale} />}
      {r.answer && <p className="m-0 text-[length:var(--sl-text-small)]">{tr('Réponse : {answer}', { answer: r.answer })}</p>}
      <span className="flex flex-wrap items-center gap-2 text-[length:var(--sl-text-small)] text-muted">
        {r.requester} → {r.recipient}
        {r.status === 'pending' && (
          <span className={cn(r.late && 'font-semibold text-rough')}>
            · {r.late ? tr('échue le ') : tr('pour le ')}
            {frDate(r.due_date, false)}
          </span>
        )}
        {r.answered_at && r.status !== 'pending' && <span>{tr('· le {frDate}', { frDate: frDate(r.answered_at, false) })}</span>}
        {r.status === 'deferred' && <span>· {r.meeting_id ? tr('à l\'ordre du jour du prochain comité de pilotage (Copil)') : tr('au prochain comité de pilotage (Copil) préparé')}</span>}
        {r.can_reassign && onReassign && (
          <button type="button" className="sl-link" onClick={onReassign}>{tr('Changer de destinataire')}</button>
        )}
        {r.can_withdraw && onWithdraw && (
          <button type="button" className="sl-link" onClick={onWithdraw}>{tr('Retirer')}</button>
        )}
      </span>
    </div>
  )
}

const emptyOption = () => ({ label: '', delay: '', cost: '', load: '' })

function AskDialog({ project, onClose }: { project: ProjectDetail; onClose: () => void }) {
  const qc = useQueryClient()
  const people = useQuery({ queryKey: ['arbitration-recipients', project.id], queryFn: () => api.arbitrations.recipients(project.id) })
  // Instances de décision (0.5.3) : vide tant que l'option est coupée, et rien ne change
  const bodies = useQuery({ queryKey: ['bodies'], queryFn: api.bodies.list })
  const [toBody, setToBody] = useState(false)
  const inAWeek = new Date(Date.now() + 7 * 86_400_000).toISOString().slice(0, 10)
  const [draft, setDraft] = useState<ArbitrationDraft>({
    recipient_id: '',
    question: '',
    options: [emptyOption(), emptyOption()],
    recommended: null,
    rationale: '',
    due_date: inAWeek,
  })
  const amounts = project.access.can_see_amounts
  const investment = draft.kind === 'investment'
  const problem = draftProblem(draft, today())
  const set = (patch: Partial<ArbitrationDraft>) => setDraft((d) => ({ ...d, ...patch }))
  const setOption = (i: number, key: 'label' | 'delay' | 'cost' | 'load', value: string) =>
    set({ options: draft.options.map((o, j) => (j === i ? { ...o, [key]: value } : o)) })
  const removeOption = (i: number) =>
    set({
      options: draft.options.filter((_, j) => j !== i),
      recommended: draft.recommended === i ? null : draft.recommended !== null && draft.recommended > i ? draft.recommended - 1 : draft.recommended,
    })

  const save = async () => {
    const r = await api.arbitrations.add(project.id, cleanDraft(draft))
    toast.success(r.body_id ? tr('Arbitrage adressé à {recipient}, rendu en séance', { recipient: r.recipient }) : tr('Demande envoyée à {recipient}', { recipient: r.recipient }))
    qc.invalidateQueries({ queryKey: ['arbitrations'] })
    qc.invalidateQueries({ queryKey: ['project', project.id], exact: true })
  }
  // Le message dit quoi corriger ; il se range sous le champ concerné, ou au bandeau pour les options
  const check = (): Issue[] => {
    if (!problem) return []
    const field = !draft.recipient_id && !draft.body_id
      ? toBody ? 'body_id' : 'recipient_id'
      : plainText(draft.question).trim().length < 5
        ? 'question'
        : investment && !(draft.amount && draft.amount > 0)
          ? 'amount'
          : draft.options.length >= 2 && draft.options.every((o) => o.label.trim())
          ? 'due_date'
          : undefined
    return [{ field, text: problem }]
  }

  return (
    <FormShell
      variant="center"
      onClose={onClose}
      title={tr('Demander un arbitrage')}
      description={tr('Une décision à obtenir sans attendre le prochain comité de pilotage (Copil). Le destinataire est prévenu tout de suite.')}
      validate={check}
      onSubmit={save}
      submitLabel={tr('Envoyer la demande')}
    >
      {/* Demande d'investissement (0.8.2, choix A) : pour qui voit les montants du projet */}
      {amounts && (
        <RadioGroup
          name="kind"
          label={tr('Nature')}
          value={investment ? 'investment' : 'decision'}
          options={[
            { value: 'decision', label: tr('Une décision') },
            { value: 'investment', label: tr('Une demande d’investissement') },
          ]}
          onChange={(v) =>
            setDraft((d) =>
              v === 'investment'
                ? asInvestment(d)
                : { ...d, kind: 'decision', amount: null, options: [emptyOption(), emptyOption()], recommended: null },
            )
          }
        />
      )}
      {(bodies.data ?? []).length > 0 && (
        <RadioGroup
          name="target"
          label={tr('Adressé à')}
          value={toBody ? 'body' : 'person'}
          options={[
            { value: 'person', label: tr('Une personne') },
            { value: 'body', label: tr('Une instance') },
          ]}
          onChange={(v) => {
            if (v === 'body') {
              setToBody(true)
              set({ recipient_id: '' })
            } else {
              setToBody(false)
              set({ body_id: null })
            }
          }}
        />
      )}
      {toBody ? (
        <Field name="body_id" label={tr('Instance de décision')} hint={tr('Rendu en séance, au nom de l’instance, par qui tient le comité.')} required>
          {(id, hint, invalid) => <Combobox id={id} aria-describedby={hint} aria-invalid={invalid} aria-label={tr('Instance de décision')} placeholder={tr('Choisir…')} value={draft.body_id ?? ''} onChange={(v) => set({ body_id: v })} options={(bodies.data ?? []).map((b) => ({ id: b.id, label: b.name }))} />}
        </Field>
      ) : (
        <Field name="recipient_id" label={tr('Destinataire')} hint={tr('Une personne qui peut lire le projet : pilote, directeur, DGS, élu.')} required>
          {(id, hint, invalid) => (
            <Combobox id={id} aria-describedby={hint} aria-invalid={invalid} aria-label={tr('Destinataire')} placeholder={tr('Choisir…')} value={draft.recipient_id ?? ''} onChange={(v) => set({ recipient_id: v })} options={(people.data ?? []).map((p) => ({ id: p.id, label: p.name, hint: p.title ?? undefined }))} recentKey="person" />
          )}
        </Field>
      )}
      <Field name="question" label={tr('Question')} required>
        {(id) => <RichTextEditor id={id} rows={2} value={draft.question} onChange={(question) => set({ question })} images={{ kind: 'project', id: project.id }} />}
      </Field>
      {investment && (
        <Field name="amount" label={tr('Montant demandé')} hint={tr('En euros, hors taxes. Visible de qui voit les montants du projet.')} required>
          {(id, hint, invalid) => (
            <Input
              id={id}
              aria-describedby={hint}
              aria-invalid={invalid}
              type="number"
              inputMode="decimal"
              min={0}
              step="any"
              value={draft.amount ?? ''}
              onChange={(e) => set({ amount: e.target.value === '' ? null : Number(e.target.value) })}
              className="w-44"
            />
          )}
        </Field>
      )}
      {investment ? (
        <RadioGroup
          name="recommended"
          label={tr('Décision attendue : votre recommandation')}
          value={draft.recommended === null ? '' : String(draft.recommended)}
          options={draft.options.map((o, i) => ({ value: String(i), label: tr(o.label) }))}
          onChange={(v) => set({ recommended: Number(v) })}
        />
      ) : (
      <fieldset className="m-0 flex flex-col gap-3 border-0 p-0">
        <legend className="mb-1.5 font-medium">{tr('Options et impacts')}</legend>
        {draft.options.map((o, i) => (
          <div key={i} className="flex flex-col gap-2 rounded-ui-sm border border-line p-3">
            <div className="flex items-center gap-2">
              <span className="font-data text-muted">{String.fromCharCode(65 + i)}</span>
              <Input aria-label={tr('Option {fromCharCode}', { fromCharCode: String.fromCharCode(65 + i) })} placeholder={tr('Libellé de l\'option')} value={o.label} onChange={(e) => setOption(i, 'label', e.target.value)} className="flex-1" />
              <label className="flex shrink-0 items-center gap-1.5 text-[length:var(--sl-text-small)]">
                <input type="radio" name="recommended" checked={draft.recommended === i} onChange={() => set({ recommended: i })} />{tr('Recommandée')}</label>
              {draft.options.length > 2 && (
                <Button type="button" size="sm" variant="ghost" aria-label={tr('Retirer l\'option {fromCharCode}', { fromCharCode: String.fromCharCode(65 + i) })} onClick={() => removeOption(i)}>
                  ✕
                </Button>
              )}
            </div>
            <div className="grid gap-2 sm:grid-cols-3">
              <Input aria-label={tr('Impact sur le délai')} placeholder={tr('Délai')} value={o.delay ?? ''} onChange={(e) => setOption(i, 'delay', e.target.value)} />
              <Input
                aria-label={tr('Impact sur le coût')}
                placeholder={amounts ? tr('Coût') : tr('Coût (masqué aux lecteurs)')}
                value={o.cost ?? ''}
                onChange={(e) => setOption(i, 'cost', e.target.value)}
              />
              <Input aria-label={tr('Impact sur la charge')} placeholder={tr('Charge')} value={o.load ?? ''} onChange={(e) => setOption(i, 'load', e.target.value)} />
            </div>
          </div>
        ))}
        {draft.options.length < 4 && (
          <Button type="button" size="sm" variant="secondary" className="self-start" onClick={() => set({ options: [...draft.options, emptyOption()] })}>{tr('Ajouter une option')}</Button>
        )}
      </fieldset>
      )}
      <Field name="rationale" label={tr('Votre recommandation')} hint={tr('Facultatif : pourquoi l\'option recommandée.')}>
        {(id, hint) => (
          <RichTextEditor id={id} aria-describedby={hint} rows={2} value={draft.rationale ?? ''} onChange={(rationale) => set({ rationale })} images={{ kind: 'project', id: project.id }} />
        )}
      </Field>
      <Field name="due_date" label={tr('Échéance')} required>
        {(id, hint, invalid) => <Input id={id} aria-describedby={hint} aria-invalid={invalid} type="date" min={today()} value={draft.due_date} onChange={(e) => set({ due_date: e.target.value })} className="w-44" />}
      </Field>
    </FormShell>
  )
}

export function AnswerDialog({ r, onClose }: { r: ArbitrationItem; onClose: () => void }) {
  const qc = useQueryClient()
  const [option, setOption] = useState<number | null>(null) // rien de coché d’office : une décision qui engage se choisit (0.2.1, F5)
  const [answer, setAnswer] = useState('')
  const [deferring, setDeferring] = useState(false)
  const refresh = () => {
    qc.invalidateQueries({ queryKey: ['arbitrations'] })
    qc.invalidateQueries({ queryKey: ['me', 'arbitrations'] })
    qc.invalidateQueries({ queryKey: ['decisions', r.project_id] })
    qc.invalidateQueries({ queryKey: ['project', r.project_id], exact: true })
  }
  const send = async (outcome: 'decided' | 'deferred') => {
    const done = await api.arbitrations.answer(r.id, { outcome, option: outcome === 'decided' ? option : null, answer: answer.trim() || null })
    toast.success(done.status === 'decided' ? tr('Arbitrage rendu : la décision est au registre') : tr('Renvoyé au prochain Copil du projet'))
    refresh()
  }
  // « Renvoyer en instance » n'a pas besoin d'option : il part par son propre bouton
  const defer = async () => {
    setDeferring(true)
    try {
      await send('deferred')
      onClose()
    } catch (e) {
      notifyError(e)
    } finally {
      setDeferring(false)
    }
  }
  const check = (): Issue[] => (option === null ? [{ field: 'option', text: tr('Choisissez l’option retenue') }] : [])
  const description = tr('{project} · demandé par {requester}, pour le {frDate}.', { project: coded({ code: r.project_code, name: r.project }), requester: r.requester, frDate: frDate(r.due_date) })
  return (
    <FormShell
      variant="side"
      onClose={onClose}
      title={tr("Rendre l'arbitrage")}
      description={description}
      validate={check}
      onSubmit={() => send('decided')}
      submitLabel={tr('Trancher l’arbitrage')}
      pending={deferring}
      extra={<Button variant="ghost" busy={deferring} onClick={() => void defer()}>{tr('Renvoyer en instance')}</Button>}
    >
      <div className="flex min-w-0 items-baseline gap-1.5"><CodeMark code={r.code} /><RichText text={r.question} className="min-w-0 flex-1 font-semibold" /></div>
      <RadioGroup
        name="option"
        label={tr('Option retenue')}
        value={option === null ? '' : String(option)}
        onChange={(v) => setOption(Number(v))}
        options={r.options.map((o, i) => ({
          value: String(i),
          label: (
            <span className="flex flex-col">
              <span>
                {String.fromCharCode(65 + i)}. {optionLabel(r.kind === 'investment', o.label)}
                {r.recommended === i && <span className="text-accent">{tr('· recommandée')}</span>}
              </span>
              {impactLine(o) && <span className="text-[length:var(--sl-text-small)] text-muted">{impactLine(o)}</span>}
            </span>
          ),
        }))}
      />
      {r.rationale && <Rationale text={r.rationale} />}
      <Field name="answer" label={tr('Votre réponse')} hint={tr('Facultatif : conditions, réserves. Elle accompagne la décision au registre.')}>
        {(id, hint) => <Textarea id={id} aria-describedby={hint} rows={2} value={answer} onChange={(e) => setAnswer(e.target.value)} />}
      </Field>
    </FormShell>
  )
}
