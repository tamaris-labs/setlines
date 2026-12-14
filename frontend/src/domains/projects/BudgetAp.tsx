/**
 * AP/CP d'une opération ou d'un programme (public), enveloppe pluriannuelle d'un programme et ses
 * tranches (privé, 0.5.1) : le montant voté, son échéancier, l'engagé et le mandaté de chaque
 * exercice, et les reports de crédits non consommés d'un exercice au suivant (maquette validée le
 * 28/11, vues 5 à 7). Les boutons ne paraissent qu'à qui gère l'AP (pilotes, administration).
 */
import { useMutation } from '@tanstack/react-query'
import { useState } from 'react'

import { api, type Authorisation, type Budget, type CreditRow } from '../../api'
import type { Issue } from '../../lib/apiError'
import { cn } from '../../lib/cn'
import { eurosExact } from '../../lib/format'
import { frDate } from '../../lib/instances'
import { tr } from '../../lib/i18n'
import { Button } from '../../components/ui/Button'
import { askConfirm } from '../../components/ui/confirm'
import { Field, Input } from '../../components/ui/Field'
import { FormShell } from '../../components/ui/FormShell'
import { toast } from '../../components/ui/toast'

type Props = {
  b: Budget
  projectId: string
  onChange: (b: Budget) => void
  programme?: boolean
  /** Ouverte depuis le menu d'actions (P8) : le formulaire d'emblée ; `onClose` à l'abandon */
  creating?: boolean
  onClose?: () => void
}

/** Les mots de l'écran : AP et CP dans le public, enveloppe et tranches dans le privé (décision 6) */
function words(b: Budget) {
  const pub = b.sector === 'public'
  return {
    pub,
    cp: pub ? tr('CP') : tr('Tranche'),
    paid: pub ? tr('Mandaté') : tr('Payé'),
    left: pub ? tr('CP restants') : tr('Tranche restante'),
    rest: pub ? tr('Reste sur l’AP') : tr('Reste sur l’enveloppe'),
    revise: pub ? tr('Réviser l’AP') : tr('Réviser l’enveloppe'),
    saved: pub ? tr('AP enregistrée') : tr('Enveloppe enregistrée'),
  }
}

/**
 * L'onglet AP/CP (Enveloppe en privé) se montre-t-il ? Seulement si une autorisation existe (P8,
 * 0.6.5) : sinon, qui peut en ouvrir une le fait depuis le menu d'actions (`opensAp`).
 */
export const showsAp = (b: Budget | undefined) => Boolean(b?.authorisation)

/** Entrée du menu d'actions : ouvrir l'AP ou l'enveloppe, tant qu'il n'y en a pas (le serveur décide du droit) */
export const opensAp = (b: Budget | undefined) => Boolean(b && !b.authorisation && b.can_manage_ap)

/** Libellés de l'onglet et de l'entrée du menu, selon le secteur */
export const apTab = (b: Budget) => (b.sector === 'public' ? 'AP/CP' : tr('Enveloppe'))
export const apAction = (b: Budget) => (b.sector === 'public' ? tr('Saisir l’AP et ses CP') : tr('Ouvrir une enveloppe pluriannuelle'))

export function ApCp({ b, projectId, onChange, programme, creating = false, onClose }: Props) {
  const ap = b.authorisation
  const w = words(b)
  const [editing, setEditing] = useState(creating)
  const [carry, setCarry] = useState<CreditRow | null>(null)
  const onError = (e: Error) => toast.error(e.message)
  const remove = useMutation({ mutationFn: () => api.budget.removeAuthorisation(projectId), onSuccess: onChange, onError })
  const cancel = useMutation({ mutationFn: (id: string) => api.budget.cancelCarryover(id), onSuccess: onChange, onError })

  if (editing || (!ap && b.can_manage_ap)) {
    if (!editing && !ap)
      return (
        <div className="flex flex-col items-start gap-2 px-5 py-4">
          <p className="m-0 text-muted">{w.pub ? (programme ? tr('Aucune autorisation de programme sur ce programme.') : tr('Aucune autorisation de programme sur cette opération.')) : tr('Aucune enveloppe pluriannuelle.')}</p>
          <Button size="sm" variant="secondary" onClick={() => setEditing(true)}>{w.pub ? tr('Saisir l’AP et ses CP') : tr('Ouvrir une enveloppe pluriannuelle')}</Button>
        </div>
      )
    return (
      <ApForm
        b={b}
        ap={ap ?? null}
        projectId={projectId}
        onDone={(x) => {
          if (x) {
            onChange(x)
            toast.success(w.saved)
          }
          setEditing(false)
          if (!x && !ap) onClose?.()
        }}
      />
    )
  }
  if (!ap) return <p className="m-0 px-5 py-4 text-muted">{w.pub ? tr('Aucune autorisation de programme sur cette opération.') : tr('Aucune enveloppe pluriannuelle.')}</p>
  const cell = 'px-3 py-1.5 text-right font-data'
  const paid = ap.paid ?? 0
  const lastYear = ap.credits[ap.credits.length - 1]?.fiscal_year
  return (
    <div className="flex flex-col">
      <div className="flex flex-wrap items-baseline gap-x-6 gap-y-2 px-5 py-3">
        <div className="flex flex-col">
          <span className="font-semibold">
            {w.pub ? ap.reference : tr('{reference}, enveloppe CAPEX', { reference: ap.reference })}
            {ap.voted_on && <span className="font-normal text-muted">{tr(', votée le {frDate}', { frDate: frDate(ap.voted_on) })}</span>}
          </span>
          <span className="font-data text-[length:var(--sl-panel-title)]">{eurosExact(ap.amount)} {tr(b.unit)}</span>
        </div>
        <div className="flex flex-col">
          <span className="text-[length:var(--sl-text-small)] text-muted">{w.paid}</span>
          <span className="font-data">{eurosExact(paid)}</span>
        </div>
        <div className="flex flex-col">
          <span className="text-[length:var(--sl-text-small)] text-muted">{w.rest}</span>
          <span className="font-data">{eurosExact(ap.remaining)}</span>
        </div>
        {b.can_manage_ap && (
          <span className="ml-auto flex gap-1">
            <Button size="sm" variant="ghost" onClick={() => setEditing(true)}>{w.revise}</Button>
            <Button
              size="sm"
              variant="ghost"
              disabled={remove.isPending}
              onClick={async () =>
                (await askConfirm(
                  w.pub ? tr('Retirer l’autorisation de programme ?') : tr('Retirer l’enveloppe pluriannuelle ?'),
                  w.pub ? tr('Ses crédits de paiement et ses reports sont retirés avec elle. C’est définitif.') : tr('Ses tranches et ses reports sont retirés avec elle. C’est définitif.'),
                  tr('Retirer'),
                )) && remove.mutate()
              }
            >
              {tr('Retirer')}
            </Button>
          </span>
        )}
      </div>
      {ap.coverage && <Coverage c={ap.coverage} pub={w.pub} />}
      <Signals ap={ap} pub={w.pub} />
      <div role="region" tabIndex={0} aria-label={tr('Échéancier par exercice, tableau défilant')} className="overflow-x-auto">
        <table className="sl-table w-full border-collapse text-[length:var(--sl-text-small)]">
          <caption className="sr-only">{tr('Échéancier par exercice')}</caption>
          <thead>
            <tr className="border-t border-line text-muted">
              <th className="px-5 py-2 text-left font-normal">{tr('Exercice')}</th>
              <th className="px-3 py-2 text-right font-normal">{w.cp}</th>
              <th className="px-3 py-2 text-right font-normal">{tr('Engagé')}</th>
              <th className="px-3 py-2 text-right font-normal">{w.paid}</th>
              <th className="px-5 py-2 text-right font-normal">{w.left}</th>
            </tr>
          </thead>
          <tbody>
            {ap.credits.map((c) => (
              <tr key={c.fiscal_year} className="border-t border-line">
                <td className="px-5 py-1.5">
                  <span className="flex flex-wrap items-center gap-2">
                    {c.fiscal_year}
                    {b.can_manage_ap && c.fiscal_year !== lastYear && (c.carry_room ?? 0) > 0 && (
                      <Button size="sm" variant="ghost" onClick={() => setCarry(c)} aria-label={tr('Reporter des crédits de {year}', { year: c.fiscal_year })}>
                        {tr('Reporter les crédits…')}
                      </Button>
                    )}
                  </span>
                  <CarryNote c={c} />
                </td>
                <td className={cell}>{eurosExact(c.amount)}</td>
                <td className={cn(cell, (c.over ?? 0) > 0 && 'text-rough')}>
                  {(c.over ?? 0) > 0 && <span aria-hidden="true">▲ </span>}
                  {eurosExact(c.committed)}
                </td>
                <td className={cell}>{eurosExact(c.paid ?? 0)}</td>
                <td className={cn('px-5 py-1.5 text-right font-data', (c.remaining ?? 0) < 0 && 'text-rough')}>{eurosExact(c.remaining ?? c.amount - (c.paid ?? 0))}</td>
              </tr>
            ))}
            <tr className="border-t border-line font-semibold">
              <td className="px-5 py-2">{tr('Total')}</td>
              <td className={cell}>{eurosExact(ap.credits_total)}</td>
              <td className={cell}>{eurosExact(ap.committed ?? 0)}</td>
              <td className={cell}>{eurosExact(paid)}</td>
              <td className="px-5 py-2 text-right font-data">{eurosExact(ap.remaining)}</td>
            </tr>
          </tbody>
        </table>
      </div>
      {!!ap.carryovers?.length && (
        <div className="border-t border-line px-5 py-3">
          <h3 className="m-0 mb-1.5 text-[length:var(--sl-text-small)] font-semibold">{tr('Reports')}</h3>
          <ul className="m-0 flex list-none flex-col gap-1.5 p-0">
            {ap.carryovers.map((x) => (
              <li key={x.id} className="flex flex-wrap items-center gap-x-3 gap-y-1">
                <span>
                  <span className="font-data">{tr('{amount} de {from} à {to}', { amount: eurosExact(x.amount), from: x.from_year, to: x.to_year })}</span>
                  <span className="text-muted">{tr(' · {reason}, par {who} le {day}', { reason: x.reason, who: x.created_by, day: frDate(x.created_at.slice(0, 10)) })}</span>
                </span>
                {b.can_manage_ap && (
                  <Button
                    size="sm"
                    variant="ghost"
                    disabled={cancel.isPending}
                    onClick={async () =>
                      (await askConfirm(
                        tr('Annuler le report de {from} à {to} ?', { from: x.from_year, to: x.to_year }),
                        tr('Les {amount} reviennent à l’exercice {from}. L’annulation est inscrite au journal.', { amount: eurosExact(x.amount), from: x.from_year }),
                        tr('Annuler le report'),
                      )) && cancel.mutate(x.id)
                    }
                  >
                    {tr('Annuler le report')}
                  </Button>
                )}
              </li>
            ))}
          </ul>
        </div>
      )}
      <p className="m-0 border-t border-line px-5 py-2 text-[length:var(--sl-text-min)] text-muted">
        {programme
          ? tr('Engagé et mandaté : commandes et factures d’investissement des opérations couvertes.')
          : tr('Engagé et mandaté : commandes et factures imputées sur une ligne d’investissement de l’opération.')}
      </p>
      {carry && <CarryDialog b={b} projectId={projectId} row={carry} onClose={() => setCarry(null)} onChange={onChange} />}
    </div>
  )
}

/** « 400 000,00 votés, dont 40 000,00 reportés en 2027 », « dont 40 000,00 reportés de 2026 » */
function CarryNote({ c }: { c: CreditRow }) {
  const parts: string[] = []
  if (c.carried_out) parts.push(tr('{voted} votés, dont {amount} reportés en {year}', { voted: eurosExact(c.voted ?? 0), amount: eurosExact(c.carried_out), year: c.fiscal_year + 1 }))
  if (c.carried_in) parts.push(tr('dont {amount} reportés de {year}', { amount: eurosExact(c.carried_in), year: c.fiscal_year - 1 }))
  if (!parts.length) return null
  return <span className="block text-[length:var(--sl-text-min)] text-muted">{parts.join(' ; ')}</span>
}

function Coverage({ c, pub }: { c: NonNullable<Authorisation['coverage']>; pub: boolean }) {
  const n = { count: c.covered, hidden: c.confidential }
  const hidden = c.confidential > 1 ? 'many' : c.confidential === 1 ? 'one' : 'none'
  const covered = pub
    ? c.covered === 0
      ? tr('Ne couvre encore aucune opération.')
      : c.covered === 1
        ? hidden === 'none' ? tr('Couvre une opération.') : tr('Couvre une opération confidentielle, comptée sans nom.')
        : hidden === 'none'
          ? tr('Couvre {count} opérations.', n)
          : hidden === 'one'
            ? tr('Couvre {count} opérations, dont une confidentielle comptée sans nom.', n)
            : tr('Couvre {count} opérations, dont {hidden} confidentielles comptées sans nom.', n)
    : c.covered === 0
      ? tr('Ne couvre encore aucun sous-projet.')
      : c.covered === 1
        ? hidden === 'none' ? tr('Couvre un sous-projet.') : tr('Couvre un sous-projet confidentiel, compté sans nom.')
        : hidden === 'none'
          ? tr('Couvre {count} sous-projets.', n)
          : hidden === 'one'
            ? tr('Couvre {count} sous-projets, dont un confidentiel compté sans nom.', n)
            : tr('Couvre {count} sous-projets, dont {hidden} confidentiels comptés sans nom.', n)
  const own = c.own.map((o) => `${o.name} (${o.reference})`).join(', ')
  const ownCount = c.own.length + c.own_hidden
  return (
    <p className="m-0 border-t border-line px-5 py-2 text-[length:var(--sl-text-small)] text-muted">
      {covered}{' '}
      {ownCount > 0 &&
        (pub
          ? ownCount > 1
            ? tr('{count} opérations ont leur AP propre et sont suivies à part{names}.', { count: ownCount, names: own ? ` : ${own}` : '' })
            : tr('Une opération a son AP propre et est suivie à part{names}.', { names: own ? ` : ${own}` : '' })
          : ownCount > 1
            ? tr('{count} sous-projets ont leur enveloppe propre et sont suivis à part{names}.', { count: ownCount, names: own ? ` : ${own}` : '' })
            : tr('Un sous-projet a son enveloppe propre et est suivi à part{names}.', { names: own ? ` : ${own}` : '' }))}
      {c.unread > 0 && (
        <span className="text-swell">
          {' '}
          {c.unread > 1 ? tr('Lecture partielle : {count} sous-projets que vous ne lisez pas n’y figurent pas.', { count: c.unread }) : tr('Lecture partielle : un sous-projet que vous ne lisez pas n’y figure pas.')}
        </span>
      )}
    </p>
  )
}

/** Dépassements : l'engagé au-delà de l'AP, ou au-delà du CP d'un exercice ; CP non répartis */
function Signals({ ap, pub }: { ap: Authorisation; pub: boolean }) {
  const over = ap.credits.filter((c) => (c.over ?? 0) > 0)
  const lines: { tone: 'rough' | 'swell'; text: string }[] = []
  if ((ap.over_ap ?? 0) > 0) lines.push({ tone: 'rough', text: pub ? tr('L’engagé dépasse l’AP de {amount}.', { amount: eurosExact(ap.over_ap) }) : tr('L’engagé dépasse l’enveloppe de {amount}.', { amount: eurosExact(ap.over_ap) }) })
  for (const c of over)
    lines.push({
      tone: 'rough',
      text: pub
        ? tr('En {year}, l’engagé ({committed}) dépasse le CP de l’exercice ({amount}).', { year: c.fiscal_year, committed: eurosExact(c.committed), amount: eurosExact(c.amount) })
        : tr('En {year}, l’engagé ({committed}) dépasse la tranche de l’exercice ({amount}).', { year: c.fiscal_year, committed: eurosExact(c.committed), amount: eurosExact(c.amount) }),
    })
  if (ap.unscheduled > 0) lines.push({ tone: 'swell', text: pub ? tr('{eurosExact} d’AP restent à échelonner en CP.', { eurosExact: eurosExact(ap.unscheduled) }) : tr('{eurosExact} de l’enveloppe restent à répartir en tranches.', { eurosExact: eurosExact(ap.unscheduled) }) })
  if (ap.unscheduled < 0) lines.push({ tone: 'rough', text: pub ? tr('Les CP dépassent l’AP de {eurosExact}.', { eurosExact: eurosExact(-ap.unscheduled) }) : tr('Les tranches dépassent l’enveloppe de {eurosExact}.', { eurosExact: eurosExact(-ap.unscheduled) }) })
  if (!lines.length) return null
  return (
    <div className="flex flex-col gap-0.5 border-t border-line px-5 py-2 text-[length:var(--sl-text-small)]">
      {lines.map((l) => (
        <p key={l.text} className={cn('m-0', l.tone === 'rough' ? 'text-rough' : 'text-swell')}>
          {l.tone === 'rough' && <span aria-hidden="true">▲ </span>}
          {l.text}
        </p>
      ))}
    </div>
  )
}

/** Reporter un CP non consommé vers l'exercice suivant (vue 6 de la maquette) */
function CarryDialog({ b, projectId, row, onClose, onChange }: { b: Budget; projectId: string; row: CreditRow; onClose: () => void; onChange: (b: Budget) => void }) {
  const w = words(b)
  const room = row.carry_room ?? 0
  const [amount, setAmount] = useState('')
  const [reason, setReason] = useState('')
  const value = Number(amount)
  const tooMuch = amount !== '' && value > room + 0.005
  const save = useMutation({
    mutationFn: () => api.budget.carryOver(projectId, { from_year: row.fiscal_year, amount: value, reason: reason.trim() }),
    onSuccess: (x) => {
      onChange(x)
      toast.success(tr('Report enregistré'))
    },
  })
  const check = (): Issue[] => [
    ...(!(value > 0) ? [{ field: 'amount', text: tr('Le montant est à renseigner') }] : tooMuch ? [{ field: 'amount', text: tr('{room} au plus', { room: eurosExact(room) }) }] : []),
    ...(reason.trim().length < 3 ? [{ field: 'reason', text: tr('Le motif est à renseigner (trois caractères au moins)') }] : []),
  ]
  return (
    <FormShell
      variant="center"
      open
      onClose={onClose}
      title={tr('Reporter des crédits de {year}', { year: row.fiscal_year })}
      description={tr('Non consommé en {year} : {room} ({cp} {amount} − {paid} {done}).', {
        year: row.fiscal_year,
        room: eurosExact(room),
        cp: w.cp,
        amount: eurosExact(row.amount),
        paid: w.paid.toLowerCase(),
        done: eurosExact(row.paid ?? 0),
      })}
      validate={check}
      onSubmit={() => save.mutateAsync()}
      submitLabel={tr('Reporter les crédits')}
    >
      <p className="m-0">{tr('Vers l’exercice {year}', { year: row.fiscal_year + 1 })}</p>
      <Field name="amount" label={tr('Montant')} hint={tr('{room} au plus', { room: eurosExact(room) })}>
        {(id, hint, invalid) => <Input id={id} type="number" min={0} step="0.01" value={amount} onChange={(e) => setAmount(e.target.value)} aria-describedby={hint} aria-invalid={invalid || tooMuch || undefined} className="w-48" />}
      </Field>
      <Field name="reason" label={tr('Motif (obligatoire)')}>
        {(id, hint, invalid) => <Input id={id} aria-describedby={hint} aria-invalid={invalid} maxLength={300} value={reason} onChange={(e) => setReason(e.target.value)} />}
      </Field>
      <p className="m-0 text-[length:var(--sl-text-small)] text-muted">
        {w.pub
          ? tr('Le CP de {year} baisse, celui de {next} monte d’autant ; l’AP ne change pas. Le report est inscrit au journal et s’annule.', { year: row.fiscal_year, next: row.fiscal_year + 1 })
          : tr('La tranche de {year} baisse, celle de {next} monte d’autant ; l’enveloppe ne change pas. Le report est inscrit au journal et s’annule.', { year: row.fiscal_year, next: row.fiscal_year + 1 })}
      </p>
    </FormShell>
  )
}

/** Saisie ou révision de l'AP et de son échéancier ; la révision garde les reports */
function ApForm({ b, ap, projectId, onDone }: { b: Budget; ap: Authorisation | null; projectId: string; onDone: (b?: Budget) => void }) {
  const w = words(b)
  const year = new Date().getFullYear()
  const [form, setForm] = useState(() => ({
    reference: ap?.reference ?? '',
    amount: ap ? String(ap.amount) : '',
    voted_on: ap?.voted_on ?? '',
    credits: ap?.credits.filter((c) => (c.voted ?? c.amount) > 0).map((c) => ({ fiscal_year: c.fiscal_year, amount: String(c.voted ?? c.amount) })) ?? [
      { fiscal_year: year, amount: '' },
      { fiscal_year: year + 1, amount: '' },
    ],
  }))
  const save = useMutation({
    mutationFn: () =>
      api.budget.setAuthorisation(projectId, {
        reference: form.reference.trim(),
        amount: Number(form.amount),
        voted_on: form.voted_on || null,
        credits: form.credits.filter((c) => c.amount !== '').map((c) => ({ fiscal_year: c.fiscal_year, amount: Number(c.amount) })),
      }),
    onSuccess: (x) => onDone(x),
    onError: (e: Error) => toast.error(e.message),
  })
  const scheduled = form.credits.reduce((sum, c) => sum + (Number(c.amount) || 0), 0)
  return (
    <form
      className="flex flex-col gap-3 px-5 py-4"
      onSubmit={(e) => {
        e.preventDefault()
        save.mutate()
      }}
    >
      <div className="flex flex-wrap items-end gap-2">
        <Input aria-label={w.pub ? tr('Référence de l\'AP') : tr('Référence de l’enveloppe')} placeholder={w.pub ? 'AP-2026-03' : 'ENV-2026-01'} value={form.reference} onChange={(e) => setForm({ ...form, reference: e.target.value })} className="w-40" />
        <Input aria-label={w.pub ? tr('Montant de l\'AP {unit}', { unit: tr(b.unit) }) : tr('Montant de l’enveloppe {unit}', { unit: tr(b.unit) })} type="number" min={0} step="0.01" placeholder={`€ ${tr(b.unit)}`} value={form.amount} onChange={(e) => setForm({ ...form, amount: e.target.value })} className="w-40" />
        <label className="flex items-center gap-1.5 text-muted">
          {w.pub ? tr('votée le') : tr('décidée le')}{' '}
          <Input aria-label={w.pub ? tr('Date de la délibération') : tr('Date de la décision')} type="date" value={form.voted_on} onChange={(e) => setForm({ ...form, voted_on: e.target.value })} className="w-40" />
        </label>
      </div>
      <div className="flex flex-col gap-1.5">
        <span className="text-[length:var(--sl-text-small)] font-semibold text-muted">{w.pub ? tr('Crédits de paiement votés') : tr('Tranches annuelles')}</span>
        {form.credits.map((c, i) => (
          <div key={i} className="flex items-center gap-2">
            <Input
              aria-label={tr('Exercice')}
              type="number"
              min={2000}
              max={2100}
              value={c.fiscal_year}
              onChange={(e) => setForm({ ...form, credits: form.credits.map((x, j) => (j === i ? { ...x, fiscal_year: Number(e.target.value) } : x)) })}
              className="w-24"
            />
            <Input
              aria-label={`${w.cp} ${c.fiscal_year}`}
              type="number"
              min={0}
              step="0.01"
              placeholder={`€ ${tr(b.unit)}`}
              value={c.amount}
              onChange={(e) => setForm({ ...form, credits: form.credits.map((x, j) => (j === i ? { ...x, amount: e.target.value } : x)) })}
              className="w-40"
            />
            <Button size="sm" variant="ghost" aria-label={tr('Retirer l\'exercice {fiscal_year}', { fiscal_year: c.fiscal_year })} onClick={() => setForm({ ...form, credits: form.credits.filter((_, j) => j !== i) })}>
              ×
            </Button>
          </div>
        ))}
        <span>
          <Button size="sm" variant="ghost" onClick={() => setForm({ ...form, credits: [...form.credits, { fiscal_year: (form.credits[form.credits.length - 1]?.fiscal_year ?? year - 1) + 1, amount: '' }] })}>
            {tr('+ Exercice')}
          </Button>
        </span>
        <span className={cn('text-[length:var(--sl-text-small)]', form.amount && scheduled > Number(form.amount) ? 'text-rough' : 'text-muted')}>
          {w.pub
            ? tr('CP échelonnés : {eurosExact}{v}', { eurosExact: eurosExact(scheduled), v: form.amount ? tr(' sur {eurosExact} d’AP', { eurosExact: eurosExact(Number(form.amount)) }) : '' })
            : tr('Tranches réparties : {eurosExact}{v}', { eurosExact: eurosExact(scheduled), v: form.amount ? tr(' sur {eurosExact} d’enveloppe', { eurosExact: eurosExact(Number(form.amount)) }) : '' })}
        </span>
        {!!ap?.carryovers?.length && <span className="text-[length:var(--sl-text-small)] text-muted">{tr('Les reports sont gardés : ils s’appliquent aux montants votés ci-dessus.')}</span>}
      </div>
      <div className="flex gap-2">
        <Button type="submit" variant="primary" disabled={!form.reference.trim() || !(Number(form.amount) > 0) || save.isPending}>{tr('Enregistrer l’autorisation')}</Button>
        <Button variant="ghost" onClick={() => onDone()}>{tr('Annuler')}</Button>
      </div>
    </form>
  )
}
