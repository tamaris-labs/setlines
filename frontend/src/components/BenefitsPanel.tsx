import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useState } from 'react'

import { api, type Adoption, type Benefit, type BenefitInput, type BenefitNature, type BenefitPatch, type Delivery, type Outcome, type ProjectRoi } from '../api'
import {
  adoptionLabel,
  benefitState,
  deliveryLabel,
  draftOf,
  emptyDraft,
  expectedText,
  inputOf,
  natureLabel,
  ratioText,
  rateText,
  roiExplanations,
  outcomeText,
  paybackText,
  resultDraftOf,
  resultPatchOf,
  stateLabel,
  stateTone,
  valueText,
  yearsText,
  type BenefitDraft,
  type ResultDraft,
  parseNumber,
} from '../lib/benefits'
import type { Issue } from '../lib/apiError'
import { cn } from '../lib/cn'
import { CodeMark } from './ui/CodeMark'
import { day, euros } from '../lib/format'
import { projectPath } from '../lib/router'
import { Badge } from './ui/Badge'
import { ToggleButton } from './ui/ToggleButton'
import { Button, SectionAction } from './ui/Button'
import { Card, CardHeader } from './ui/Card'
import { askConfirm } from './ui/confirm'
import { Field, Input, Select, Textarea } from './ui/Field'
import { FoldList } from './ui/Fold'
import { FormShell } from './ui/FormShell'
import { toast } from './ui/toast'
import { labelColon, tr } from '../lib/i18n'

/**
 * Bénéfices attendus et bilan de clôture (lot EC, rc.12). Une demande déclare ce qu'elle doit
 * rapporter ; le projet le reprend à Take-off, puis mesure à la clôture ce qui a été obtenu.
 * Mêmes droits que la demande ou le projet : le serveur dit qui peut écrire (`can_edit`).
 */

const small = 'text-[length:var(--sl-text-small)]'

/** Choix exclusif en boutons (cibles du doigt) : livré, adopté. */
function Choice<T extends string>({ label, value, options, onChange, disabled }: { label: string; value: T | null; options: Record<T, string>; onChange: (v: T | null) => void; disabled?: boolean }) {
  return (
    <fieldset className="m-0 flex min-w-0 flex-col gap-1.5 border-0 p-0">
      <legend className="mb-1.5 p-0 font-medium">{label}</legend>
      <div className="flex flex-wrap gap-1.5">
        {(Object.keys(options) as T[]).map((k) => (
          <ToggleButton
            key={k}
            variant="tile"
            disabled={disabled}
            pressed={value === k}
            onPressedChange={() => onChange(value === k ? null : k)}
            className={cn(
              'rounded-ui-sm border px-3',
              value === k ? 'border-accent bg-accent-soft font-semibold text-accent' : 'border-line-strong bg-surface text-ink hover:bg-sunken',
            )}
          >
            {options[k]}
          </ToggleButton>
        ))}
      </div>
    </fieldset>
  )
}

function BenefitRow({ b, results, onOpen }: { b: Benefit; results: boolean; onOpen?: () => void }) {
  const state = benefitState(b)
  const body = (
    <>
      <span className="flex min-w-0 flex-1 flex-col gap-0.5">
        <span className="font-medium break-words"><CodeMark code={b.code} />{b.label}</span>
        <span className={cn(small, 'text-muted break-words')}>
          {b.nature ? `${natureLabel[b.nature]} · ` : ''}
          {b.indicator ? `${b.indicator} · ` : ''}
          {expectedText(b)}
          {b.target_date ? tr(' d’ici le {day}', { day: day(b.target_date) }) : ''}
        </span>
        {b.nature === 'financial' && b.annual_value != null && (
          <span className={cn(small, 'break-words')}>
            {tr('Gain prévu :')} <span className="font-data">{tr('{amount} par an', { amount: euros(b.annual_value) })}</span>
            {tr(' pendant {years}', { years: yearsText(b.value_years ?? 5) })}
            {results && b.annual_value_actual != null ? tr(' · mesuré : {amount} par an', { amount: euros(b.annual_value_actual) }) : ''}
          </span>
        )}
        {results && b.actual !== null && (
          <span className={cn(small, 'break-words')}>{tr('Obtenu :')}{' '}<span className="font-data">{valueText(b.actual, b.unit)}</span>
            {b.measured_on ? tr(' · mesuré le {day}', { day: day(b.measured_on) }) : ''}
          </span>
        )}
        {results && b.comment && <span className={cn(small, 'text-muted break-words')}>{b.comment}</span>}
      </span>
      {results && (
        <Badge tone={stateTone[state]} className="shrink-0">
          {stateLabel[state]}
        </Badge>
      )}
    </>
  )
  return (
    <li className="border-t border-line first:border-t-0">
      {onOpen ? (
        <button type="button" onClick={onOpen} className="flex min-h-row w-full items-start gap-3 bg-transparent px-5 py-2.5 text-left text-ink hover:bg-sunken">
          <span className="sr-only">{tr('Modifier :')}</span>
          {body}
        </button>
      ) : (
        <div className="flex items-start gap-3 px-5 py-2.5">{body}</div>
      )}
    </li>
  )
}

/** Saisie d'un bénéfice : l'attendu, puis (sur le projet) le résultat obtenu. */
function BenefitEditor({
  open,
  benefit,
  results,
  onClose,
  onCreate,
  onPatch,
  onRemove,
}: {
  open: boolean
  benefit: Benefit | null
  /** Montrer la valeur obtenue, la date de mesure et le commentaire (projet seulement) */
  results: boolean
  onClose: () => void
  onCreate: (body: BenefitInput) => Promise<unknown>
  onPatch: (body: BenefitPatch) => Promise<unknown>
  onRemove: () => void
}) {
  const [d, setD] = useState<BenefitDraft>(emptyDraft)
  const [r, setR] = useState<ResultDraft>(resultDraftOf(null))
  useEffect(() => {
    if (open) {
      setD(benefit ? draftOf(benefit) : emptyDraft)
      setR(resultDraftOf(benefit))
    }
  }, [open, benefit])
  const amounts = !benefit?.amounts_hidden
  const set = (patch: Partial<BenefitDraft>) => setD((x) => ({ ...x, ...patch }))
  const expected = inputOf(d, amounts)
  const result = results ? resultPatchOf(r, benefit, amounts) : {}
  const number = tr('Un nombre est attendu, par exemple 12,5')
  const check = (): Issue[] => {
    const issues: Issue[] = []
    if (d.label.trim().length < 2) issues.push({ field: 'label', text: tr('Le bénéfice est à nommer (deux caractères au moins)') })
    if (amounts) {
      if (parseNumber(d.baseline) === undefined) issues.push({ field: 'baseline', text: number })
      if (parseNumber(d.target) === undefined) issues.push({ field: 'target', text: number })
      if (d.nature === 'financial') {
        const annual = parseNumber(d.annual_value)
        if (annual === undefined || (annual !== null && annual < 0)) issues.push({ field: 'annual_value', text: tr('Un montant positif est attendu, en euros') })
        const years = d.value_years.trim() ? Number(d.value_years) : null
        if (years !== null && !(Number.isInteger(years) && years >= 1 && years <= 30)) issues.push({ field: 'value_years', text: tr('Un nombre d’années entre 1 et 30 est attendu') })
      }
    }
    if (results && benefit) {
      if (parseNumber(r.actual) === undefined) issues.push({ field: 'actual', text: number })
      const gain = parseNumber(r.annual_value_actual)
      if (gain === undefined || (gain !== null && gain < 0)) issues.push({ field: 'annual_value_actual', text: tr('Un montant positif est attendu, en euros') })
    }
    // Filet : un cas que la liste ci-dessus n'aurait pas vu ne part pas au serveur
    if (!issues.length && (!expected || !result)) issues.push({ text: tr('Une valeur saisie n’est pas un nombre') })
    return issues
  }
  return (
    <FormShell
      variant="center"
      open={open}
      onClose={onClose}
      title={benefit ? benefit.label : tr('Nouveau bénéfice attendu')}
      code={benefit?.code}
      description={benefit ? undefined : tr('Ce que le projet doit rapporter, et comment on le saura.')}
      validate={check}
      onSubmit={() => (benefit ? onPatch({ ...expected!, ...result! }) : onCreate(expected!))}
      onDone={() => {}}
      submitLabel={benefit ? tr('Enregistrer le bénéfice') : tr('Ajouter le bénéfice')}
      danger={benefit ? { label: tr('Retirer le bénéfice'), onClick: onRemove } : undefined}
    >
        <Field name="label" label={tr('Bénéfice')} hint={tr('« Moins d’appels à l’accueil », « Coût des liaisons louées »')}>
          {(id, hint, invalid) => <Input id={id} aria-describedby={hint} aria-invalid={invalid} value={d.label} maxLength={200} onChange={(e) => set({ label: e.target.value })} />}
        </Field>
        <Field name="indicator" label={tr('Indicateur')} hint={tr('Facultatif : ce que l’on mesure, et où')}>
          {(id, hint) => <Input id={id} aria-describedby={hint} value={d.indicator} maxLength={200} onChange={(e) => set({ indicator: e.target.value })} />}
        </Field>
        <Field name="nature" label={tr('Nature')} hint={tr('Le retour en euros ne se calcule que pour un bénéfice financier ; les autres se mesurent par leur indicateur.')}>
          {(id, hint) => (
            <Select id={id} aria-describedby={hint} value={d.nature} disabled={!amounts && d.nature === 'financial'} onChange={(e) => set({ nature: e.target.value as BenefitNature | '' })}>
              <option value="">{tr('Non précisée')}</option>
              {(Object.keys(natureLabel) as BenefitNature[])
                .filter((n) => amounts || n !== 'financial' || d.nature === 'financial')
                .map((n) => (
                  <option key={n} value={n}>{natureLabel[n]}</option>
                ))}
            </Select>
          )}
        </Field>
        {amounts && d.nature === 'financial' && (
          <div className="grid grid-cols-2 gap-3 max-sm:grid-cols-1 [&>*]:min-w-0">
            <Field name="annual_value" label={tr('Gain par an')} hint={tr('Économie, recette ou coût évité, en euros')}>
              {(id, hint, invalid) => <Input id={id} aria-describedby={hint} aria-invalid={invalid} inputMode="decimal" value={d.annual_value} onChange={(e) => set({ annual_value: e.target.value })} />}
            </Field>
            <Field name="value_years" label={tr('Pendant (années)')} hint={tr('5 si vide')}>
              {(id, hint, invalid) => <Input id={id} aria-describedby={hint} aria-invalid={invalid} inputMode="numeric" value={d.value_years} onChange={(e) => set({ value_years: e.target.value })} />}
            </Field>
          </div>
        )}
        {benefit?.amounts_hidden && <p className={cn(small, 'm-0 text-muted')}>{tr('Montant réservé aux responsables et pilotes : les valeurs ne s’affichent pas.')}</p>}
        <div className="grid grid-cols-2 gap-3 max-sm:grid-cols-1 [&>*]:min-w-0">
          {amounts && (
            <>
              <Field name="baseline" label={tr('Départ')} hint={tr('Facultatif')}>
                {(id, hint, invalid) => <Input id={id} aria-describedby={hint} aria-invalid={invalid} inputMode="decimal" value={d.baseline} onChange={(e) => set({ baseline: e.target.value })} />}
              </Field>
              <Field name="target" label={tr('Cible')}>
                {(id, hint, invalid) => <Input id={id} aria-describedby={hint} aria-invalid={invalid} inputMode="decimal" value={d.target} onChange={(e) => set({ target: e.target.value })} />}
              </Field>
            </>
          )}
          <Field name="unit" label={tr('Unité')} hint={tr('%, €/an, appels/mois…')}>
            {(id, hint) => <Input id={id} aria-describedby={hint} value={d.unit} maxLength={40} disabled={!amounts} onChange={(e) => set({ unit: e.target.value })} />}
          </Field>
          <Field name="target_date" label={tr('Atteinte prévue le')}>
            {(id) => <Input id={id} type="date" value={d.target_date} onChange={(e) => set({ target_date: e.target.value })} />}
          </Field>
        </div>
        {results && benefit && (
          <section className="flex flex-col gap-3 border-t border-line pt-4" aria-label={tr('Résultat obtenu')}>
            <h3 className="m-0 text-[length:var(--sl-text)] font-semibold">{tr('Résultat obtenu')}</h3>
            <div className="grid grid-cols-2 gap-3 max-sm:grid-cols-1 [&>*]:min-w-0">
              {amounts && (
                <Field name="actual" label={tr('Valeur obtenue')} hint={benefit.unit ?? undefined}>
                  {(id, hint, invalid) => <Input id={id} aria-describedby={hint} aria-invalid={invalid} inputMode="decimal" value={r.actual} onChange={(e) => setR({ ...r, actual: e.target.value })} />}
                </Field>
              )}
              {amounts && d.nature === 'financial' && (
                <Field name="annual_value_actual" label={tr('Gain mesuré par an')} hint={tr('En euros')}>
                  {(id, hint, invalid) => <Input id={id} aria-describedby={hint} aria-invalid={invalid} inputMode="decimal" value={r.annual_value_actual} onChange={(e) => setR({ ...r, annual_value_actual: e.target.value })} />}
                </Field>
              )}
              <Field name="measured_on" label={tr('Mesurée le')} hint={tr('Aujourd’hui si vide')}>
                {(id, hint) => <Input id={id} aria-describedby={hint} type="date" value={r.measured_on} onChange={(e) => setR({ ...r, measured_on: e.target.value })} />}
              </Field>
            </div>
            <Field name="comment" label={tr('Commentaire')} hint={tr('Facultatif : ce qui explique l’écart')}>
              {(id, hint) => <Textarea id={id} aria-describedby={hint} rows={2} maxLength={2000} value={r.comment} onChange={(e) => setR({ ...r, comment: e.target.value })} />}
            </Field>
          </section>
        )}
    </FormShell>
  )
}

/** Liste et saisie, communes à la demande et au projet. */
function useBenefitEditing(keys: unknown[][], create: (body: BenefitInput) => Promise<Benefit>) {
  const qc = useQueryClient()
  const [editing, setEditing] = useState<Benefit | 'new' | null>(null)
  const refresh = () => keys.forEach((queryKey) => qc.invalidateQueries({ queryKey }))
  const done = (message: string) => {
    refresh()
    setEditing(null)
    toast.success(message)
  }
  const add = useMutation({ mutationFn: create, onSuccess: () => done(tr('Bénéfice attendu ajouté')) })
  const patch = useMutation({
    mutationFn: ({ id, body }: { id: string; body: BenefitPatch }) => api.benefits.patch(id, body),
    onSuccess: () => done(tr('Bénéfice enregistré')),
  })
  const remove = useMutation({ mutationFn: (id: string) => api.benefits.remove(id), onSuccess: () => done(tr('Bénéfice retiré')), onError: (e: Error) => toast.error(e.message) })
  const current = editing === 'new' ? null : editing
  const editor = (results: boolean) => (
    <BenefitEditor
      open={editing !== null}
      benefit={current}
      results={results}
      onClose={() => setEditing(null)}
      onCreate={(body) => add.mutateAsync(body)}
      onPatch={(body) => (current ? patch.mutateAsync({ id: current.id, body }) : Promise.resolve())}
      onRemove={async () => {
        if (current && (await askConfirm(tr('Retirer ce bénéfice ?'), tr('« {label} » ne sera plus suivi.', { label: current.label }), tr('Retirer')))) remove.mutate(current.id)
      }}
    />
  )
  return { setEditing, editor }
}

/** Sur la fiche d'une demande (Lineup) : l'attendu seulement, le résultat se suit sur le projet. */
export function RequestBenefits({ requestId, described = false }: { requestId: string; described?: boolean }) {
  const q = useQuery({ queryKey: ['benefits', 'request', requestId], queryFn: () => api.benefits.ofRequest(requestId), retry: false })
  const { setEditing, editor } = useBenefitEditing([['benefits', 'request', requestId]], (body) => api.benefits.addToRequest(requestId, body))
  const d = q.data
  if (!d) return null
  return (
    <div className="flex flex-col gap-2">
      {d.benefits.length > 0 ? (
        <Card className="overflow-hidden">
          <FoldList items={d.benefits} row={(b) => <BenefitRow key={b.id} b={b} results={false} onOpen={d.can_edit ? () => setEditing(b) : undefined} />} />
        </Card>
      ) : (
        <p className="m-0 text-muted">
          {/* Le texte du dépôt n'est pas « aucun bénéfice » : il reste à le chiffrer (audit demandeur) */}
          {described
            ? d.can_edit ? tr('Bénéfices décrits ci-dessous, pas encore chiffrés : ajoutez-en un pour le mesurer.') : tr('Bénéfices décrits ci-dessous, pas encore chiffrés.')
            : d.can_edit ? tr('Aucun bénéfice chiffré : ajoutez ce que le projet doit rapporter.') : tr('Aucun bénéfice chiffré.')}
        </p>
      )}
      {d.project_id && d.benefits.length > 0 && (
        <p className={cn(small, 'm-0 text-muted')}>{tr('Repris par le projet, qui en mesure le résultat.')}{' '}<a href={projectPath(d.project_id)} className="text-accent underline">{tr('Voir le projet')}</a>
        </p>
      )}
      {d.can_edit && (
        <div>
          <SectionAction word={tr('Bénéfice')} full={tr('Ajouter un bénéfice')} onClick={() => setEditing('new')} />
        </div>
      )}
      {d.can_edit && editor(false)}
    </div>
  )
}

/** Bilan de clôture : livré, adopté, commentaire ; le projet est terminé ou arrêté. */
function OutcomeForm({ projectId, outcome, canEdit }: { projectId: string; outcome: Outcome; canEdit: boolean }) {
  const qc = useQueryClient()
  const [delivered, setDelivered] = useState<Delivery | null>(outcome.delivered)
  const [adopted, setAdopted] = useState<Adoption | null>(outcome.adopted)
  const [note, setNote] = useState(outcome.note ?? '')
  useEffect(() => {
    setDelivered(outcome.delivered)
    setAdopted(outcome.adopted)
    setNote(outcome.note ?? '')
  }, [outcome.delivered, outcome.adopted, outcome.note])
  const save = useMutation({
    mutationFn: () => api.benefits.outcome(projectId, { delivered, adopted, note: note.trim() || null, on: outcome.on }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['benefits', 'project', projectId] })
      qc.invalidateQueries({ queryKey: ['benefits', 'summary'] })
      qc.invalidateQueries({ queryKey: ['project', projectId, 'activity'] })
      toast.success(tr('Bilan de clôture enregistré'))
    },
    onError: (e: Error) => toast.error(e.message),
  })
  if (!canEdit) {
    const text = outcomeText(outcome)
    return (
      <div className="flex flex-col gap-1 px-5 py-3">
        <h3 className="m-0 text-[length:var(--sl-text)] font-semibold">{tr('Bilan de clôture')}</h3>
        <p className="m-0">{text || <span className="text-muted">{tr('Pas encore écrit.')}</span>}</p>
        {outcome.note && <p className="m-0 whitespace-pre-line text-muted">{outcome.note}</p>}
        {outcome.on && text && <p className={cn(small, 'm-0 text-muted')}>{tr('Écrit le {day}', { day: day(outcome.on) })}</p>}
      </div>
    )
  }
  const changed = delivered !== outcome.delivered || adopted !== outcome.adopted || (note.trim() || null) !== (outcome.note ?? null)
  return (
    <form
      className="flex flex-col gap-4 px-5 py-4"
      onSubmit={(e) => {
        e.preventDefault()
        save.mutate()
      }}
    >
      <h3 className="m-0 text-[length:var(--sl-text)] font-semibold">{tr('Bilan de clôture')}</h3>
      <Choice label={tr('Livré')} value={delivered} options={deliveryLabel} onChange={setDelivered} />
      <Choice label={tr('Adopté par ses utilisateurs')} value={adopted} options={adoptionLabel} onChange={setAdopted} />
      <Field label={tr('Commentaire')} hint={tr('Facultatif : ce qui a marché, ce qui reste à faire')}>
        {(id, hint) => <Textarea id={id} aria-describedby={hint} rows={3} maxLength={4000} value={note} onChange={(e) => setNote(e.target.value)} />}
      </Field>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className={cn(small, 'text-muted')}>{outcome.on ? tr('Écrit le {day}', { day: day(outcome.on) }) : ''}</span>
        <Button type="submit" variant="primary" disabled={!changed || save.isPending}>{tr('Enregistrer le bilan')}</Button>
      </div>
    </form>
  )
}

/**
 * Sur la synthèse du projet : bénéfices attendus (repris de la demande ou ajoutés), puis, une fois
 * le projet terminé ou arrêté, le bilan de clôture et la valeur obtenue de chaque bénéfice.
 * Rien pour un prestataire (le serveur refuse) ; rien à montrer, rien d'affiché.
 */
export function BenefitsPanel({ projectId, status }: { projectId: string; /** Le statut changé (terminé, arrêté) rouvre le bilan */ status?: string }) {
  const q = useQuery({ queryKey: ['benefits', 'project', projectId, status], queryFn: () => api.benefits.ofProject(projectId), retry: false })
  const { setEditing, editor } = useBenefitEditing(
    [
      ['benefits', 'project', projectId],
      ['benefits', 'summary'],
      ['project', projectId, 'activity'],
    ],
    (body) => api.benefits.addToProject(projectId, body),
  )
  const d = q.data
  if (!d) return null
  const written = d.outcome.delivered !== null || d.outcome.adopted !== null
  if (!d.can_edit && d.benefits.length === 0 && !written) return null
  const measured = d.benefits.filter((b) => b.actual !== null).length
  return (
    <Card className="flex flex-col">
      <CardHeader
        title={tr('Bénéfices attendus')}
        count={d.benefits.length || undefined}
        subtitle={d.closed && d.benefits.length ? tr('{measured} sur {length} mesuré{v} : ce que le projet a rapporté.', { measured, length: d.benefits.length, v: measured > 1 ? 's' : '' }) : undefined}
        help={d.closed ? tr('Ce que le projet a rapporté.') : tr('Ce que le projet doit rapporter. La valeur obtenue se mesure à la clôture.')}
        mobileSubtitle={d.closed && d.benefits.length > 0}
        actions={
          d.can_edit ? (
            <Button size="sm" variant="ghost" onClick={() => setEditing('new')}>{tr('Ajouter')}</Button>
          ) : undefined
        }
      />
      {d.benefits.length === 0 ? (
        <p className="m-0 px-5 py-4 text-muted">{tr('Aucun bénéfice attendu : ajoutez ce que le projet doit rapporter, et comment on le mesurera.')}</p>
      ) : (
        <FoldList items={d.benefits} row={(b) => <BenefitRow key={b.id} b={b} results={d.closed || b.actual !== null} onOpen={d.can_edit ? () => setEditing(b) : undefined} />} />
      )}
      {d.benefits.length > 0 && <RoiBlock projectId={projectId} canEdit={d.can_edit} />}
      {d.closed && (
        <div className="border-t border-line">
          <OutcomeForm projectId={projectId} outcome={d.outcome} canEdit={d.can_edit} />
        </div>
      )}
      {d.can_edit && editor(d.closed)}
    </Card>
  )
}

/**
 * Retour sur investissement (lot RB, rc.21) : le coût en face des bénéfices. Le retour en euros
 * ne se calcule que pour les bénéfices financiers ; les autres sont listés avec leur atteinte.
 */
function RoiBlock({ projectId, canEdit }: { projectId: string; canEdit: boolean }) {
  const q = useQuery({ queryKey: ['benefits', 'project', projectId, 'roi'], queryFn: () => api.benefits.roi(projectId), retry: false })
  const r = q.data
  if (!r) return null
  return (
    <section className="flex flex-col gap-1.5 border-t border-line px-5 py-3" aria-label={tr('Retour sur investissement')}>
      <h3 className="m-0 text-[length:var(--sl-text)] font-semibold">{tr('Retour sur investissement')}</h3>
      {r.amounts_hidden ? (
        <p className={cn(small, 'm-0 text-muted')}>{tr('Coût et gains réservés aux responsables et pilotes.')}</p>
      ) : (
        <>
          <RoiFigures r={r} />
          {canEdit && <RunningCost projectId={projectId} r={r} />}
        </>
      )}
      {r.non_financial.length > 0 && (
        <p className={cn(small, 'm-0 text-muted break-words')}>
          {tr('En face du coût, aussi :')}{' '}
          {r.non_financial.map((b) => `${b.label}${b.nature ? ` (${natureLabel[b.nature].toLowerCase()})` : ''}`).join(' · ')}
        </p>
      )}
    </section>
  )
}

function RoiFigures({ r }: { r: ProjectRoi }) {
  if (!r.annual_gain) {
    return <p className={cn(small, 'm-0 text-muted')}>{r.financial_benefits ? tr('Indiquez le gain par an d’un bénéfice financier pour calculer le retour.') : tr('Aucun bénéfice financier : le projet se juge sur ses autres bénéfices, sans retour en euros.')}</p>
  }
  const rows: [string, string | null][] = [
    [tr('Coût prévu'), r.cost_planned ? euros(r.cost_planned) : null],
    [tr('Coût réalisé (factures et temps passés)'), r.cost_actual ? euros(r.cost_actual) : null],
    [tr('Gain prévu'), r.running_cost ? tr('{amount} par an', { amount: euros(r.annual_gain) }) : tr('{amount} par an, {total} sur la durée', { amount: euros(r.annual_gain), total: euros(r.gain_over_period) })],
    [tr('Coût de fonctionnement'), r.running_cost ? tr('{amount} par an (maintenance {maintenance}, licences {licences})', { amount: euros(r.running_cost), maintenance: euros(r.running_maintenance ?? 0), licences: euros(r.running_licences ?? 0) }) : null],
    [tr('Gain net'), r.running_cost && r.net_annual_gain != null ? tr('{amount} par an, {total} sur la durée', { amount: euros(r.net_annual_gain), total: euros(r.gain_over_period) }) : null],
    [tr('Retour prévu'), ratioText(r.roi_planned) && `${ratioText(r.roi_planned)} · ${paybackText(r.payback_years_planned)}`],
    [tr('Retour constaté'), ratioText(r.roi_actual) && `${ratioText(r.roi_actual)} · ${paybackText(r.payback_years_actual)}`],
  ]
  const shown = rows.filter((x): x is [string, string] => !!x[1])
  return (
    <>
      <dl className={cn(small, 'm-0 grid grid-cols-[auto_1fr] gap-x-3 gap-y-0.5 max-sm:grid-cols-1')}>
        {shown.map(([k, v]) => (
          <div key={k} className="contents">
            <dt className="text-muted">{k}</dt>
            <dd className="m-0 font-data break-words max-sm:mb-1">{v}</dd>
          </div>
        ))}
      </dl>
      {r.npv_enabled && r.cash_flows && <NpvFigures r={r} />}
      {roiExplanations(r, euros).length > 0 && (
        <details className={small}>
          <summary className="cursor-pointer text-accent">{tr('Comment ces chiffres sont calculés')}</summary>
          <dl className="m-0 mt-1 flex flex-col gap-1">
            {roiExplanations(r, euros).map((x) => (
              <div key={x.label}>
                <dt className="inline font-semibold">{labelColon(x.label)}</dt>
                <dd className="m-0 inline text-muted">{x.text}</dd>
              </div>
            ))}
          </dl>
        </details>
      )}
      {!r.cost_planned && !r.cost_actual && <p className={cn(small, 'm-0 text-muted')}>{tr('Coût non renseigné : le retour se calcule quand le budget est saisi.')}</p>}
      {!!r.unrated_days && <p className={cn(small, 'm-0 text-muted')}>{tr('{n} jours passés sans taux journalier ne sont pas comptés.', { n: r.unrated_days })}</p>}
    </>
  )
}

/** VAN et TRI (rc.21.1, SH), si l'organisation les a activés : flux par année et résultats. */
function NpvFigures({ r }: { r: ProjectRoi }) {
  const cash = r.cash_flows ?? []
  return (
    <div className={cn(small, 'flex flex-col gap-1')}>
      <p className="m-0">
        <span className="text-muted">{tr('VAN à {rate}', { rate: rateText(r.discount_rate) ?? '—' })} </span>
        <span className={cn('font-data', (r.npv ?? 0) < 0 && 'text-rough')}>{r.npv != null ? euros(r.npv) : '—'}</span>
        <span className="text-muted"> · {tr('TRI')} </span>
        <span className="font-data">{rateText(r.irr) ?? tr('aucun')}</span>
      </p>
      <div role="region" tabIndex={0} aria-label={tr('Flux de bénéfices par année, défilant')} className="overflow-x-auto">
        <table className="border-collapse font-data">
          <caption className="sr-only">{tr('Flux de bénéfices par année')}</caption>
          <thead>
            <tr className="text-muted">
              {cash.map((_, t) => (
                <th key={t} className="px-2 py-0.5 text-right font-normal">{tr('An {t}', { t })}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            <tr>
              {cash.map((c, t) => (
                <td key={t} className={cn('px-2 py-0.5 text-right', c < 0 && 'text-rough')}>{euros(c)}</td>
              ))}
            </tr>
          </tbody>
        </table>
      </div>
    </div>
  )
}

/** Saisie du coût de fonctionnement après le projet (rc.21.1, SH) : maintenance, licences, par an. */
function RunningCost({ projectId, r }: { projectId: string; r: ProjectRoi }) {
  const qc = useQueryClient()
  const [open, setOpen] = useState(false)
  const [maintenance, setMaintenance] = useState(r.running_maintenance?.toString() ?? '')
  const [licences, setLicences] = useState(r.running_licences?.toString() ?? '')
  const num = (v: string) => (v.trim() === '' ? null : Number(v.replace(',', '.')))
  const valid = [maintenance, licences].every((v) => v.trim() === '' || (Number.isFinite(num(v)) && (num(v) ?? 0) >= 0))
  const save = useMutation({
    mutationFn: () => api.benefits.setRunning(projectId, { maintenance: num(maintenance), licences: num(licences) }),
    onSuccess: (next) => {
      qc.setQueryData(['benefits', 'project', projectId, 'roi'], next)
      setOpen(false)
      toast.success(tr('Coût de fonctionnement enregistré'))
    },
    onError: (e: Error) => toast.error(e.message),
  })
  if (!open)
    return (
      <div>
        <Button size="sm" variant="ghost" onClick={() => setOpen(true)}>{r.running_cost ? tr('Modifier le coût de fonctionnement') : tr('Ajouter le coût de fonctionnement')}</Button>
      </div>
    )
  return (
    <form
      className="flex flex-wrap items-end gap-2"
      onSubmit={(e) => {
        e.preventDefault()
        if (valid) save.mutate()
      }}
    >
      <label className={cn(small, 'flex flex-col gap-0.5')}>
        {tr('Maintenance par an (€)')}
        <Input inputMode="decimal" value={maintenance} onChange={(e) => setMaintenance(e.target.value)} className="w-36" />
      </label>
      <label className={cn(small, 'flex flex-col gap-0.5')}>
        {tr('Licences par an (€)')}
        <Input inputMode="decimal" value={licences} onChange={(e) => setLicences(e.target.value)} className="w-36" />
      </label>
      <Button type="submit" size="sm" variant="primary" disabled={!valid || save.isPending}>{tr('Enregistrer les coûts')}</Button>
      <Button type="button" size="sm" variant="ghost" onClick={() => setOpen(false)}>{tr('Annuler')}</Button>
    </form>
  )
}
