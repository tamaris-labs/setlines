import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'

import { api, type CompanyKind, type ContractInput, type ContractItem, type Procurement, type Supplier, type SupplierInput } from '../../api'
import { Badge } from '../../components/ui/Badge'
import { Button } from '../../components/ui/Button'
import { askConfirm } from '../../components/ui/confirm'
import { Card, CardHeader } from '../../components/ui/Card'
import { CodeMark } from '../../components/ui/CodeMark'
import { ActionsButton } from '../../components/ui/ContextMenu'
import { EmptyState } from '../../components/ui/EmptyState'
import { Input, Select } from '../../components/ui/Field'
import { toast } from '../../components/ui/toast'
import { contractStateLabel, pct } from '../../lib/budget'
import { eurosExact, localToday } from '../../lib/format'
import { frDate } from '../../lib/instances'
import { projectPath } from '../../lib/router'
import { QueryState } from '../../components/ui/QueryState'
import { ScreenHeader } from '../../components/ui/ScreenHeader'
import { locale, tr } from '../../lib/i18n'

const stateTone = { open: 'calm', near: 'swell', reached: 'rough' } as const

/** Achats et marchés : fournisseurs, marchés et leur consommation par les commandes des projets. */
export function ProcurementPage() {
  const qc = useQueryClient()
  const query = useQuery({ queryKey: ['procurement'], queryFn: api.procurement.get })
  const set = (p: Procurement) => qc.setQueryData(['procurement'], p)
  const p = query.data
  if (!p)
    return (
      <QueryState query={query} shape="list" fallback={tr('Les achats et marchés ne se sont pas chargés.')}>
        {() => null}
      </QueryState>
    )

  return (
    <div className="flex flex-col gap-5">
      <ScreenHeader title={tr('Achats et marchés')} note={p.can_see_amounts ? tr('Montants {unit}.', { unit: tr(p.unit) }) : tr('Les montants sont réservés aux pilotes et à l’administration.')} />
      <Contracts p={p} onChange={set} />
      <Companies p={p} kind="supplier" onChange={set} />
      <Companies p={p} kind="partner" onChange={set} />
    </div>
  )
}

function Contracts({ p, onChange }: { p: Procurement; onChange: (p: Procurement) => void }) {
  const [editing, setEditing] = useState<ContractItem | 'new' | null>(null)
  const [amending, setAmending] = useState<string | null>(null)
  return (
    <Card>
      <CardHeader
        title={tr('Marchés et contrats ({length})', { length: p.contracts.length })}
        subtitle={tr('Une commande ne peut pas dépasser le montant maximum de son marché.')}
        actions={
          p.can_manage && editing === null ? (
            <Button size="sm" variant="secondary" onClick={() => setEditing('new')} disabled={!p.suppliers.length && !p.partners?.length}>{tr('Nouveau marché')}</Button>
          ) : undefined
        }
      />
      {editing !== null && <ContractForm p={p} contract={editing === 'new' ? null : editing} onDone={(x) => { if (x) onChange(x); setEditing(null) }} />}
      {p.contracts.length === 0 && <EmptyState size="block" className="px-5">{tr('Aucun marché.')}</EmptyState>}
      <ul className="m-0 flex list-none flex-col p-0">
        {p.contracts.map((c) => (
          <li key={c.id} className="flex flex-col gap-2 border-b border-line px-5 py-3 last:border-b-0">
            <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
              <span className="font-data text-[length:var(--sl-text-small)] text-muted">{c.reference}</span>
              <span className="order-first min-w-0 basis-full font-semibold sm:order-none sm:basis-0 sm:flex-1"><CodeMark code={c.code} />{c.title}</span>
              <span className="text-muted">{c.company.name}</span>
              {c.expired ? <Badge>{tr('Échu')}</Badge> : <Badge tone={stateTone[c.state]}>{contractStateLabel[c.state]}</Badge>}
              {p.can_manage && editing === null && (
                <ActionsButton
                  label={tr('Actions du marché {reference}', { reference: c.reference })}
                  actions={[
                    { label: tr('Modifier'), onSelect: () => setEditing(c) },
                    { label: tr('Avenant ou reconduction'), onSelect: () => setAmending(c.id) },
                  ]}
                />
              )}
            </div>
            <span className="text-[length:var(--sl-text-small)] text-muted">
              {c.start_date ? tr('Du {frDate}', { frDate: frDate(c.start_date) }) : ''}
              {c.end_date ? tr(' au {frDate}', { frDate: frDate(c.end_date) }) : ''}
              {c.end_initial && c.end_date !== c.end_initial ? tr(' (fin initiale {frDate})', { frDate: frDate(c.end_initial) }) : ''}
              {c.amount_initial && c.amount_max !== c.amount_initial ? tr(' · initial {eurosExact}', { eurosExact: eurosExact(c.amount_initial) }) : ''}
              {c.change_pct ? (
                <span className={c.change_pct > 10 && p.sector === 'public' ? 'font-semibold text-swell' : undefined}>
                  {tr(' · avenants {v}{toLocaleString} %', { v: c.change_pct > 0 ? '+' : '', toLocaleString: c.change_pct.toLocaleString(locale()) })}
                  {c.change_pct > 10 && p.sector === 'public' ? tr(' du montant initial : vérifier qu’il ne s’agit pas d’une modification substantielle') : ''}
                </span>
              ) : null}
            </span>
            <Amendments p={p} c={c} onChange={onChange} open={amending === c.id} onOpen={(on) => setAmending(on ? c.id : null)} />
            {p.can_see_amounts && c.consumed !== undefined && (
              <div className="flex flex-col gap-1.5">
                {c.partial ? (
                  <p className="m-0 text-[length:var(--sl-text-small)] text-muted">
                    {tr('Sur vos projets : {consumed} engagés', { consumed: eurosExact(c.consumed) })}
                    {c.amount_max ? tr(', pour un maximum de {max}', { max: eurosExact(c.amount_max) }) : ''}
                    {tr(' ; le reste du marché vient de projets dont vous ne voyez pas les montants.')}
                  </p>
                ) : (
                <div className="flex items-center gap-2 text-[length:var(--sl-text-small)]">
                  <span className="h-2 flex-1 rounded-full bg-sunken">
                    <span
                      className={`block h-2 rounded-full ${c.state === 'reached' ? 'bg-rough' : c.state === 'near' ? 'bg-swell' : 'bg-calm'}`}
                      style={{ width: `${c.amount_max ? Math.min(pct(c.consumed, c.amount_max), 100) : 0}%` }}
                    />
                  </span>
                  <span className="font-data">
                    {eurosExact(c.consumed)}
                    {c.amount_max ? ` / ${eurosExact(c.amount_max)}` : tr(' (sans maximum)')}
                  </span>
                </div>
                )}
                {(c.projects?.length ?? 0) + (c.others ? 1 : 0) > 0 && (
                  <ul className="m-0 flex flex-col gap-0.5 pl-4 text-[length:var(--sl-text-small)] text-muted">
                    {c.projects?.map((x) => (
                      <li key={x.id}>
                        <a href={projectPath(x.id)}><CodeMark code={x.code} />{x.name}</a> · {eurosExact(x.committed)}
                      </li>
                    ))}
                    {c.others ? <li>{tr('Autres projets · {eurosExact}', { eurosExact: eurosExact(c.others) })}</li> : null}
                  </ul>
                )}
              </div>
            )}
          </li>
        ))}
      </ul>
    </Card>
  )
}

function ContractForm({ p, contract, onDone }: { p: Procurement; contract: ContractItem | null; onDone: (p?: Procurement) => void }) {
  const [form, setForm] = useState<ContractInput & { max: string }>({
    company_id: contract?.company.id ?? p.suppliers[0]?.id ?? p.partners?.[0]?.id ?? '',
    reference: contract?.reference ?? '',
    title: contract?.title ?? '',
    start_date: contract?.start_date ?? null,
    end_date: (contract ? (contract.end_initial ?? contract.end_date) : null) ?? null,
    notes: contract?.notes ?? null,
    max: contract ? String(contract.amount_initial ?? contract.amount_max ?? '') : '',
  })
  const save = useMutation({
    mutationFn: () => {
      const { max, ...body } = form
      const input = { ...body, amount_max: max ? Number(max) : null }
      return contract ? api.procurement.patchContract(contract.id, input) : api.procurement.addContract(input)
    },
    onSuccess: (x) => {
      toast.success(tr('Marché enregistré'))
      onDone(x)
    },
    onError: (e: Error) => toast.error(e.message),
  })
  const submit = (e: FormEvent) => {
    e.preventDefault()
    save.mutate()
  }
  return (
    <form onSubmit={submit} className="flex flex-col gap-2 border-b border-line bg-bg px-5 py-3">
      <div className="flex flex-wrap gap-2">
        <Input aria-label={tr('Référence du marché')} placeholder="2026-014" value={form.reference} onChange={(e) => setForm({ ...form, reference: e.target.value })} className="w-32" />
        <div className="min-w-[12rem] flex-1">
          <Input aria-label={tr('Objet du marché')} placeholder={tr('Accord-cadre…')} value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} />
        </div>
        <Select aria-label={tr('Titulaire')} value={form.company_id} onChange={(e) => setForm({ ...form, company_id: e.target.value })} className="w-auto">
          <optgroup label={tr('Fournisseurs')}>
            {p.suppliers.map((s) => (
              <option key={s.id} value={s.id}>
                {s.name}
              </option>
            ))}
          </optgroup>
          {!!p.partners?.length && (
            <optgroup label={tr('Partenaires')}>
              {p.partners.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.name}
                </option>
              ))}
            </optgroup>
          )}
        </Select>
      </div>
      <div className="flex flex-wrap items-center gap-2">
        <label className="flex items-center gap-1.5 text-muted">{tr('Du')}{' '}<Input aria-label={tr('Début du marché')} type="date" value={form.start_date ?? ''} onChange={(e) => setForm({ ...form, start_date: e.target.value || null })} className="w-40" />
        </label>
        <label className="flex items-center gap-1.5 text-muted">{tr('au')}{' '}<Input aria-label={tr('Fin du marché')} type="date" value={form.end_date ?? ''} onChange={(e) => setForm({ ...form, end_date: e.target.value || null })} className="w-40" />
        </label>
        <Input aria-label={tr('Montant maximum initial {unit}', { unit: p.unit })} type="number" min={0} step="0.01" placeholder={tr('Maximum € {unit} (facultatif)', { unit: p.unit })} value={form.max} onChange={(e) => setForm({ ...form, max: e.target.value })} className="w-56" />
      </div>
      <div className="flex gap-2">
        <Button type="submit" variant="primary" disabled={!form.reference.trim() || form.title.trim().length < 2 || !form.company_id || save.isPending}>{tr('Enregistrer le marché')}</Button>
        <Button variant="ghost" onClick={() => onDone()}>{tr('Annuler')}</Button>
      </div>
    </form>
  )
}

const companyText = {
  supplier: {
    title: (n: number) => tr('Fournisseurs ({length})', { length: n }),
    subtitle: () => tr('Titulaires des marchés et des commandes, et entreprises des prestataires invités.'),
    add: () => tr('Nouveau fournisseur'),
    name: () => tr('Nom du fournisseur'),
    added: () => tr('Fournisseur ajouté'),
    move: () => tr('Passer en partenaire'),
    moved: () => tr('Société passée en partenaire'),
  },
  partner: {
    title: (n: number) => tr('Partenaires ({length})', { length: n }),
    subtitle: () => tr('AMO, autres organisations, clients et entreprises des invités : ils peuvent aussi tenir un marché.'),
    add: () => tr('Nouveau partenaire'),
    name: () => tr('Nom du partenaire'),
    added: () => tr('Partenaire ajouté'),
    move: () => tr('Passer en fournisseur'),
    moved: () => tr('Société passée en fournisseur'),
  },
}

/** Sociétés d'un type : fournisseurs, ou partenaires (0.1.3), avec leurs personnes rattachées. */
function Companies({ p, kind, onChange }: { p: Procurement; kind: CompanyKind; onChange: (p: Procurement) => void }) {
  const text = companyText[kind]
  const list: Supplier[] = (kind === 'supplier' ? p.suppliers : p.partners) ?? []
  const [form, setForm] = useState<SupplierInput>({ name: '' })
  const [adding, setAdding] = useState(false)
  const add = useMutation({
    mutationFn: () => api.procurement.addSupplier({ ...form, kind, name: form.name.trim(), siret: form.siret?.replace(/\s/g, '') || null }),
    onSuccess: (x) => {
      onChange(x)
      setForm({ name: '' })
      setAdding(false)
      toast.success(text.added())
    },
    onError: (e: Error) => toast.error(e.message),
  })
  const move = useMutation({
    mutationFn: (s: Supplier) => api.procurement.patchSupplier(s.id, { name: s.name, kind: kind === 'supplier' ? 'partner' : 'supplier' }),
    onSuccess: (x) => {
      onChange(x)
      toast.success(text.moved())
    },
    onError: (e: Error) => toast.error(e.message),
  })
  const submit = (e: FormEvent) => {
    e.preventDefault()
    if (form.name.trim().length >= 2) add.mutate()
  }
  if (kind === 'partner' && !list.length && !p.can_add_supplier) return null
  return (
    <Card>
      <CardHeader
        title={text.title(list.length)}
        subtitle={text.subtitle() + (p.contacts_hidden ? ' ' + tr('Coordonnées masquées pour votre rôle.') : '')}
        actions={
          p.can_add_supplier && !adding ? (
            <Button size="sm" variant="secondary" onClick={() => setAdding(true)}>{text.add()}</Button>
          ) : undefined
        }
      />
      <ul className="m-0 flex list-none flex-col p-0">
        {list.map((s) => (
          <li key={s.id} className="flex flex-wrap items-center gap-x-3 gap-y-0.5 border-b border-line px-5 py-2.5">
            <span className="font-semibold">{s.name}</span>
            {!!s.people && <Badge>{s.people > 1 ? tr('{n} personnes', { n: s.people }) : tr('1 personne')}</Badge>}
            {s.siret && <span className="font-data text-[length:var(--sl-text-small)] text-muted">{tr('SIRET {replace}', { replace: s.siret.replace(/(\d{3})(\d{3})(\d{3})(\d{5})/, '$1 $2 $3 $4') })}</span>}
            {s.contact_name && <span className="text-muted">{s.contact_name}</span>}
            {s.contact_email && (
              <a href={`mailto:${s.contact_email}`} className="text-[length:var(--sl-text-small)] break-all">
                {s.contact_email}
              </a>
            )}
            {p.can_add_supplier && (
              <ActionsButton
                className="ml-auto"
                label={tr('Actions de la société {name}', { name: s.name })}
                actions={[{ label: text.move(), onSelect: () => move.mutate(s) }]}
              />
            )}
          </li>
        ))}
        {!list.length && <li className="px-5 py-2.5 text-muted">{tr('Aucune société pour l’instant.')}</li>}
      </ul>
      {p.can_add_supplier && adding && (
        <form onSubmit={submit} className="flex flex-wrap items-end gap-2 px-5 py-3">
          <div className="min-w-[12rem] flex-1">
            <Input aria-label={text.name()} placeholder={text.name()} value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />
          </div>
          <Input aria-label={tr('SIRET')} placeholder={tr('SIRET (14 chiffres)')} inputMode="numeric" value={form.siret ?? ''} onChange={(e) => setForm({ ...form, siret: e.target.value })} className="w-48" />
          <Input aria-label={tr('Contact')} placeholder={tr('Contact')} value={form.contact_name ?? ''} onChange={(e) => setForm({ ...form, contact_name: e.target.value || null })} className="w-40" />
          <Input aria-label={tr('Courriel du contact')} type="email" placeholder={tr('Courriel')} value={form.contact_email ?? ''} onChange={(e) => setForm({ ...form, contact_email: e.target.value || null })} className="w-52" />
          <Button type="submit" variant="primary" disabled={add.isPending}>{tr('Ajouter l’entreprise')}</Button>
          <Button variant="ghost" onClick={() => setAdding(false)}>{tr('Annuler')}</Button>
        </form>
      )}
    </Card>
  )
}

const kindLabel = { amendment: tr('Avenant'), renewal: tr('Reconduction') }

/** Avenants et reconductions d'un marché : la liste, et l'ajout pour qui tient les marchés */
function Amendments({ p, c, onChange, open, onOpen }: { p: Procurement; c: ContractItem; onChange: (p: Procurement) => void; open: boolean; onOpen: (on: boolean) => void }) {
  const [form, setForm] = useState({ kind: 'amendment' as 'amendment' | 'renewal', signed_on: localToday(), delta: '', end_date: '', note: '' })
  const add = useMutation({
    mutationFn: () =>
      api.procurement.addAmendment(c.id, {
        kind: form.kind,
        signed_on: form.signed_on,
        amount_delta: form.delta ? Number(form.delta.replace(',', '.')) : null,
        end_date: form.end_date || null,
        note: form.note.trim() || null,
      }),
    onSuccess: (x) => {
      onChange(x)
      onOpen(false)
      setForm({ ...form, delta: '', end_date: '', note: '' })
      toast.success(form.kind === 'renewal' ? tr('Reconduction enregistrée') : tr('Avenant enregistré'))
    },
    onError: (e: Error) => toast.error(e.message),
  })
  const remove = useMutation({
    mutationFn: (id: string) => api.procurement.removeAmendment(id),
    onSuccess: (x) => {
      onChange(x)
      toast.success(tr('Avenant retiré'))
    },
    onError: (e: Error) => toast.error(e.message),
  })
  const list = c.amendments ?? []
  if (!list.length && !open) return null
  const last = list[list.length - 1]
  return (
    <div className="flex flex-col gap-1 text-[length:var(--sl-text-small)]">
      {list.map((a) => (
        <div key={a.id} className="flex flex-wrap items-center gap-x-2 text-muted">
          <span className="font-medium text-ink">
            {kindLabel[a.kind]}
            {a.kind === 'amendment' ? ` n° ${a.number}` : ''}
          </span>
          <span>{tr('signé le {frDate}', { frDate: frDate(a.signed_on) })}</span>
          {a.amount_delta ? <span className="font-data">{`${a.amount_delta > 0 ? '+' : ''}${eurosExact(a.amount_delta)}`}</span> : null}
          {a.end_date && <span>{tr('fin au {frDate}', { frDate: frDate(a.end_date) })}</span>}
          {a.note && <span>· {a.note}</span>}
          {p.can_manage && a.id === last?.id && (
            <Button size="sm" variant="ghost" disabled={remove.isPending} onClick={async () => (await askConfirm(tr('Retirer {toLowerCase} {number} ?', { toLowerCase: kindLabel[a.kind].toLowerCase(), number: a.number }), tr('Il est retiré de l’historique du marché. C’est définitif.'), tr('Retirer'))) && remove.mutate(a.id)} aria-label={tr('Retirer {toLowerCase} {number}', { toLowerCase: kindLabel[a.kind].toLowerCase(), number: a.number })}>{tr('Retirer')}</Button>
          )}
        </div>
      ))}
      {open && (
        <form
          className="flex flex-wrap items-end gap-2 rounded-ui-sm bg-bg p-2"
          onSubmit={(e) => {
            e.preventDefault()
            add.mutate()
          }}
        >
          <Select aria-label={tr('Nature')} value={form.kind} onChange={(e) => setForm({ ...form, kind: e.target.value as 'amendment' | 'renewal' })} className="w-40">
            <option value="amendment">{tr('Avenant')}</option>
            <option value="renewal">{tr('Reconduction')}</option>
          </Select>
          <Input aria-label={tr('Signé le')} type="date" value={form.signed_on} onChange={(e) => setForm({ ...form, signed_on: e.target.value })} className="w-40" />
          {form.kind === 'amendment' && c.amount_max ? (
            <Input aria-label={tr('Variation du maximum {unit}', { unit: p.unit })} inputMode="decimal" placeholder={`± € ${p.unit}`} value={form.delta} onChange={(e) => setForm({ ...form, delta: e.target.value })} className="w-36" />
          ) : null}
          <Input aria-label={tr('Nouvelle fin')} type="date" value={form.end_date} onChange={(e) => setForm({ ...form, end_date: e.target.value })} className="w-40" />
          <div className="min-w-[10rem] flex-1">
            <Input aria-label={tr('Motif de l\'avenant')} placeholder={tr('Motif (facultatif)')} value={form.note} maxLength={500} onChange={(e) => setForm({ ...form, note: e.target.value })} />
          </div>
          <Button type="submit" variant="primary" size="sm" disabled={add.isPending || (!form.delta && !form.end_date)}>{tr('Enregistrer l’avenant')}</Button>
          <Button size="sm" variant="ghost" onClick={() => onOpen(false)}>{tr('Annuler')}</Button>
        </form>
      )}
    </div>
  )
}
