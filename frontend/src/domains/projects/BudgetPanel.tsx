import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'

import { api, isStale, type Budget, type BudgetSection, type OrderItem, type VatSplit } from '../../api'
import { budgetLead, byYear, orderRows, pct, SPENT_HINT, statusLabel, toInvoice } from '../../lib/budget'
import { cn } from '../../lib/cn'
import { useScrollFade } from '../../lib/scrollFade'
import { csvBlob, download } from '../../lib/download'
import { fileName, stem, toCsv } from '../../lib/exports'
import { euros, eurosExact, localToday } from '../../lib/format'
import { frDate } from '../../lib/instances'
import { Badge } from '../../components/ui/Badge'
import { Button } from '../../components/ui/Button'
import { Card } from '../../components/ui/Card'
import { CodeMark } from '../../components/ui/CodeMark'
import { Segmented } from '../../components/ui/Tabs'
import { ScreenActions } from '../../components/ui/PageActions'
import { askConfirm } from '../../components/ui/confirm'
import { FundingTab } from './FundingTab'
import { Available, lineOption, OrderCredit, overrunOf } from './BudgetCredits'
import { ApCp, apAction, apTab, opensAp, showsAp } from './BudgetAp'
import { ImportDialog, importActions } from './BudgetImport'
import { Input, Select } from '../../components/ui/Field'
import { toast } from '../../components/ui/toast'
import { EmptyState } from '../../components/ui/EmptyState'
import { tr, locale } from '../../lib/i18n'
import { useSubView } from '../../lib/useSubView'
import { BUDGET_VIEW_IDS, budgetBase, type BudgetView } from '../../lib/projectViews'

export { ProgrammeBudgetPanel } from './ProgrammeBudgetPanel'

export const budgetQuery = (projectId: string) => ({ queryKey: ['budget', projectId], queryFn: () => api.budget.get(projectId) })

const today = () => localToday()

/**
 * Budget et achats d'un projet : prévu (lignes), engagé (commandes), réalisé (factures), par
 * exercice et par section (investissement et fonctionnement dans le public).
 */
export function BudgetPanel({ projectId, projectName }: { projectId: string; projectName: string }) {
  const qc = useQueryClient()
  const query = useQuery(budgetQuery(projectId))
  // Vue portée par l'adresse (0.3.2, PR 4) : la feuille « Aller à » du téléphone y mène, le retour la suit
  const [asked, setTab] = useSubView<BudgetView>(BUDGET_VIEW_IDS, 'synthese', budgetBase(projectId))
  const set = (b: Budget) => {
    qc.setQueryData(['budget', projectId], b)
    // Geste enregistré malgré un dépassement (contrôle « avertir », 0.5.0)
    if (b.warning) toast.warning(b.warning)
    qc.invalidateQueries({ queryKey: ['project', projectId] })
    qc.invalidateQueries({ queryKey: ['projects'] })
    qc.invalidateQueries({ queryKey: ['summary'] })
    qc.invalidateQueries({ queryKey: ['projection', projectId] })
  }
  // Import d'un fichier (0.5.1) : essai à blanc, rapport, puis confirmation
  const [importing, setImporting] = useState(false)
  // AP ou enveloppe ouverte depuis le menu d'actions (P8, 0.6.5) : l'onglet paraît le temps de la saisir
  const [creatingAp, setCreatingAp] = useState(false)
  const b = query.data
  if (!b) return null
  // Onglet AP/CP (Enveloppe en privé) : seulement si une autorisation existe (P8) ; sinon la synthèse
  const apShown = showsAp(b) || creatingAp
  const tab: BudgetView = asked === 'apcp' && !apShown ? 'synthese' : asked
  const openAp = () => {
    setCreatingAp(true)
    setTab('apcp')
  }
  // Projet d'investissement public sans AP (P8) : une invite discrète dans l'onglet, pour qui la gère
  const apHint = b.sector === 'public' && opensAp(b) && !creatingAp && b.lines.some((l) => l.section === 'investment')

  // Classeur Excel (0.5.0, lot 4) : synthèse, lignes, commandes et factures ; le serveur l'inscrit au journal
  const exportXlsx = async () => {
    try {
      download(await api.budget.xlsx(projectId), `${fileName(stem('budget'), projectName, today())}.xlsx`)
    } catch (e) {
      toast.error((e as Error).message)
    }
  }

  const exportCsv = async () => {
    try {
      await api.recordExport('budget-csv', projectId)
      download(csvBlob(toCsv(orderRows(b))), `${fileName(stem('commandes'), projectName, today())}.csv`)
    } catch (e) {
      toast.error((e as Error).message)
    }
  }

  return (
    <Card className="flex flex-col">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line px-5 py-3">
        <h2 className="m-0 text-[length:var(--sl-panel-title)] font-display-style">{tr('Budget et achats')}</h2>
        <div className="flex min-w-0 items-center gap-2 max-lg:w-full">
          {/* Onglets sur une ligne au téléphone (rc.18, lot RK) : la rangée défile plutôt que de passer à la ligne */}
          <Segmented
            label={tr('Vue du budget')}
            className="max-lg:hidden"
            value={tab}
            options={[
              ['synthese', tr('Synthèse')],
              ['lignes', tr('Prévu ({length})', { length: b.lines.length })],
              ['commandes', tr('Commandes ({length})', { length: b.orders.length })],
              // Entreprise (tri du 16/12) : pas de subvention, des recettes et des financements
              ['financements', b.sector === 'public' ? tr('Recettes et subventions') : tr('Recettes et financements')],
              ...(apShown ? ([['apcp', apTab(b)]] as const) : []),
            ]}
            onChange={setTab}
          />
          {/* L'export dans le menu d'actions, avec un libellé qui dit ce qu'on obtient (règle 2) */}
          <ScreenActions
            secondary={[
              ...(b.lines.length || b.orders.length ? [{ label: tr('Exporter le budget (Excel)'), group: 'export' as const, onSelect: () => void exportXlsx() }] : []),
              ...(b.orders.length > 0 ? [{ label: tr('Exporter les commandes (CSV)'), group: 'export' as const, onSelect: () => void exportCsv() }] : []),
              ...(b.can_import ? importActions(projectId, projectName, () => setImporting(true)) : []),
              ...(opensAp(b) && !creatingAp ? [{ label: apAction(b), group: 'setting' as const, onSelect: openAp }] : []),
            ]}
          />
          {b.can_import && <ImportDialog projectId={projectId} open={importing} onOpenChange={setImporting} />}
        </div>
      </div>

      {/* Revue du design (0.1.18) : le verdict en une phrase, une seule barre, puis les tableaux */}
      <div className="flex flex-col gap-3 border-b border-line px-5 py-4">
        <p className="sl-lead text-[length:var(--sl-panel-title)]!">
          {budgetLead(b).map((part, i) => (
            <span key={i} className={part.tone === 'rough' ? 'text-rough' : undefined}>
              {i ? ' ' : ''}
              {part.text}
            </span>
          ))}
        </p>
        {b.planned > 0 && (
          <div className="flex flex-col gap-1.5">
            <div aria-hidden="true" className="relative h-2 overflow-hidden rounded-full bg-sunken">
              <span className={cn('absolute inset-y-0 left-0', b.committed > b.planned ? 'bg-rough' : 'bg-ink/35')} style={{ width: `${Math.min(100, pct(b.committed, b.planned))}%` }} />
              <span className="absolute inset-y-0 left-0 bg-ink" style={{ width: `${Math.min(100, pct(b.spent, b.planned))}%` }} />
            </div>
            <p className="m-0 flex flex-wrap gap-x-5 gap-y-0.5 text-[length:var(--sl-text-small)] text-muted">
              <span title={SPENT_HINT}>
                <span aria-hidden="true" className="mr-1.5 inline-block size-2 rounded-full bg-ink" />
                {tr('facturé {amount} ({pct} %)', { amount: euros(b.spent), pct: pct(b.spent, b.planned) })}
              </span>
              <span>
                <span aria-hidden="true" className={cn('mr-1.5 inline-block size-2 rounded-full', b.committed > b.planned ? 'bg-rough' : 'bg-ink/35')} />
                {tr('engagé {amount} ({pct} %)', { amount: euros(b.committed), pct: pct(b.committed, b.planned) })}
              </span>
              <span>{tr('prévu {amount} {unit}', { amount: euros(b.planned), unit: tr(b.unit) })}</span>
            </p>
          </div>
        )}
      </div>
      {b.vat_totals && b.orders.length > 0 && (
        // Revue du design (0.1.18, règle 8) : le détail hors taxes et toutes taxes se lit à la demande
        <details className="border-b border-line px-5 py-2 text-[length:var(--sl-text-small)] text-muted">
          <summary className="w-fit cursor-pointer hover:text-ink">{tr('Montants hors taxes et toutes taxes')}</summary>
          <p className="m-0 mt-1">{tr('Engagé {eurosExact} HT · {eurosExact2} TTC — facturé {eurosExact3} HT · {eurosExact4} TTC', { eurosExact: eurosExact(b.vat_totals.committed_ht), eurosExact2: eurosExact(b.vat_totals.committed_ttc), eurosExact3: eurosExact(b.vat_totals.spent_ht), eurosExact4: eurosExact(b.vat_totals.spent_ttc) })}{' '}<span className="whitespace-nowrap">{tr('(chaque commande à son taux de TVA)')}</span>
          </p>
        </details>
      )}
      {b.manual && (
        <p className="m-0 border-b border-line px-5 py-2.5 text-[length:var(--sl-text-small)] text-muted">{tr('Prévu et engagé sont saisis à la main sur la fiche. Dès la première ligne de budget ou la première commande, ils sont calculés ici.')}</p>
      )}

      {apHint && tab !== 'apcp' && (
        <p className="m-0 border-b border-line px-5 py-2.5 text-[length:var(--sl-text-small)] text-muted">
          {tr('Opération d’investissement sans autorisation de programme.')}{' '}
          <Button variant="link" size="word" onClick={openAp}>
            {tr('Saisir l’AP')}
          </Button>
        </p>
      )}
      {tab === 'synthese' && <Summary b={b} />}
      {tab === 'lignes' && <Lines b={b} projectId={projectId} onChange={set} />}
      {tab === 'commandes' && <Orders b={b} projectId={projectId} onChange={set} />}
      {tab === 'apcp' && (
        <ApCp
          b={b}
          projectId={projectId}
          creating={creatingAp && !b.authorisation}
          onChange={(x) => {
            set(x)
            setCreatingAp(false)
          }}
          onClose={() => {
            setCreatingAp(false)
            setTab('synthese')
          }}
        />
      )}
      {tab === 'financements' && <FundingTab projectId={projectId} unit={b.unit} />}
    </Card>
  )
}


/** Taux de TVA courants en France (%) */
const VAT_RATES = [20, 10, 5.5, 2.1, 0]

/** L'autre unité que celle de l'organisation, et le taux : « 1 000,00 € HT · TVA 20 % » */

/** « chap. 21 · nature 2183 · fonction 020 », ou vide */
function imputation(l: { chapter?: string | null; nature?: string | null; function_code?: string | null }) {
  return [l.chapter && `chap. ${l.chapter}`, l.nature && `nature ${l.nature}`, l.function_code && `fonction ${l.function_code}`].filter(Boolean).join(' · ')
}

function vatNote(b: Budget, v: VatSplit, rate?: number) {
  const other = b.unit === 'TTC' ? `${eurosExact(v.ht)} ${tr('HT')}` : `${eurosExact(v.ttc)} ${tr('TTC')}`
  return tr('{other} · TVA {toLocaleString} %', { other, toLocaleString: (rate ?? 20).toLocaleString(locale()) })
}


function Summary({ b }: { b: Budget }) {
  const blocks = byYear(b.rows)
  // Téléphone (revue des parcours 0.9.2) : montants sur une ligne, fondu du côté qui reste à lire
  const fade = useScrollFade<HTMLDivElement>()
  if (!blocks.length) return <p className="m-0 px-5 py-4 text-muted">{tr('Pas encore de ligne de budget ni de commande.')}</p>
  return (
    <div ref={fade} role="region" tabIndex={0} aria-label={tr('Budget par exercice, tableau défilant')} className="overflow-x-auto">
      <table className="sl-table w-full border-collapse text-left">
        <caption className="sr-only">{tr('Budget par exercice')}</caption>
        <thead>
          <tr className="text-[length:var(--sl-text-min)] text-muted">
            <th className="px-5 py-2 font-medium">{tr('Exercice')}</th>
            <th className="px-2 py-2 text-right font-medium">{tr('Prévu')}</th>
            <th className="px-2 py-2 text-right font-medium">{tr('Engagé')}</th>
            <th className="px-2 py-2 text-right font-medium" title={SPENT_HINT}>{tr('Réalisé (facturé)')}</th>
            <th className="px-2 py-2 text-right font-medium" title={tr('Factures payées, à leur date de paiement')}>{b.sector === 'public' ? tr('Mandaté') : tr('Payé')}</th>
            <th className="px-5 py-2 text-right font-medium">{tr('Reste à engager')}</th>
          </tr>
        </thead>
        <tbody className="font-data whitespace-nowrap">
          {blocks.map((y) => (
            <YearRows key={y.year} block={y} labels={b.labels} />
          ))}
        </tbody>
      </table>
    </div>
  )
}

function YearRows({ block, labels }: { block: ReturnType<typeof byYear>[number]; labels: Budget['labels'] }) {
  const cell = 'px-2 py-1.5 text-right'
  return (
    <>
      <tr className="border-t border-line font-semibold">
        <td className="px-5 py-2">{block.year}</td>
        <td className={cell}>{euros(block.total.planned)}</td>
        <td className={cell}>{euros(block.total.committed)}</td>
        <td className={cell}>{euros(block.total.spent)}</td>
        <td className={cell}>{euros(block.total.paid)}</td>
        <td className={cn('px-5 py-1.5 text-right', block.total.available < 0 && 'text-rough')}>{euros(block.total.available)}</td>
      </tr>
      {block.rows.map((r) => (
        <tr key={r.section} className="text-muted">
          <td className="py-1 pr-2 pl-9 font-body whitespace-normal">{labels[r.section]}</td>
          <td className={cell}>{euros(r.planned)}</td>
          <td className={cell}>{euros(r.committed)}</td>
          <td className={cell}>{euros(r.spent)}</td>
          <td className={cell}>{euros(r.paid ?? 0)}</td>
          <td className={cn('px-5 py-1 text-right', r.available < 0 && 'text-rough')}>{euros(r.available)}</td>
        </tr>
      ))}
    </>
  )
}

function Lines({ b, projectId, onChange }: { b: Budget; projectId: string; onChange: (b: Budget) => void }) {
  const [form, setForm] = useState({ section: 'investment' as BudgetSection, fiscal_year: new Date().getFullYear(), label: '', amount: '', chapter: '', nature: '', function_code: '' })
  // Ligne changée par quelqu'un d'autre (B-17) : le budget est rechargé, le formulaire garde la saisie
  const onError = (e: Error) => {
    if (isStale(e)) void api.budget.get(projectId).then(onChange)
    toast.error(e.message)
  }
  const add = useMutation({
    mutationFn: () =>
      api.budget.addLine(projectId, {
        ...form,
        label: form.label.trim(),
        amount: Number(form.amount),
        chapter: form.chapter.trim() || null,
        nature: form.nature.trim() || null,
        function_code: form.function_code.trim() || null,
      }),
    onSuccess: (x) => {
      onChange(x)
      setForm({ ...form, label: '', amount: '', nature: '' })
    },
    onError,
  })
  const remove = useMutation({ mutationFn: (l: { id: string; version?: number }) => api.budget.removeLine(l.id, l.version), onSuccess: onChange, onError })
  // Codes de la comptabilité publique : absents du privé, sauf pour qui les a déjà saisis (P8)
  const imputed = b.sector === 'public' || b.lines.some((l) => imputation(l))
  const submit = (e: FormEvent) => {
    e.preventDefault()
    if (form.label.trim().length >= 2 && Number(form.amount) >= 0 && form.amount !== '') add.mutate()
  }
  return (
    <>
      <ul className="m-0 flex list-none flex-col p-0">
        {b.lines.length === 0 && <li><EmptyState className="px-5 py-4">{b.can_edit ? tr('Aucune ligne de budget : saisissez la première ci-dessous, elle donne le budget prévu du projet.') : tr('Aucune ligne de budget.')}</EmptyState></li>}
        {b.lines.map((l) => (
          <li key={l.id} className="flex flex-wrap items-center gap-x-3 gap-y-1 border-b border-line px-5 py-2.5 last:border-b-0">
            <Badge tone={l.section === 'investment' ? 'accent' : 'neutral'}>{b.labels[l.section]}</Badge>
            <span className="text-muted">{l.fiscal_year}</span>
            {/* Retour du 12 novembre : sur téléphone, le libellé passe à la ligne au lieu de recouvrir le montant */}
            <span className="flex min-w-0 flex-1 basis-40 flex-col">
              <span className="font-semibold break-words">{l.label}</span>
              {imputation(l) && <span className="font-data text-[length:var(--sl-text-min)] text-muted">{imputation(l)}</span>}
            </span>
            <span className="shrink-0 font-data whitespace-nowrap">{eurosExact(l.amount)}</span>
            {l.available === undefined ? <span className="w-24 shrink-0 text-right text-[length:var(--sl-text-min)] text-muted">{tr('{pct} % engagé', { pct: pct(l.committed, l.amount) })}</span> : <Available l={l} />}
            {b.can_edit && (
              <Button size="sm" variant="ghost" aria-label={tr('Retirer {label}', { label: l.label })} onClick={async () => (await askConfirm(tr('Retirer la ligne « {label} » ?', { label: l.label }), tr('Son montant ne compte plus dans le budget. C’est définitif.'), tr('Retirer'))) && remove.mutate(l)}>
                ×
              </Button>
            )}
          </li>
        ))}
      </ul>
      {b.can_edit && (
        <form onSubmit={submit} className="flex flex-wrap items-end gap-2 border-t border-line px-5 py-3">
          <Select aria-label={tr('Section')} value={form.section} onChange={(e) => setForm({ ...form, section: e.target.value as BudgetSection })} className="w-auto">
            <option value="investment">{b.labels.investment}</option>
            <option value="operating">{b.labels.operating}</option>
          </Select>
          <Input aria-label={tr('Exercice')} type="number" min={2000} max={2100} value={form.fiscal_year} onChange={(e) => setForm({ ...form, fiscal_year: Number(e.target.value) })} className="w-24" />
          <div className="min-w-[10rem] flex-1">
            <Input aria-label={tr('Libellé de la ligne')} placeholder={tr('Prestation de migration')} value={form.label} onChange={(e) => setForm({ ...form, label: e.target.value })} />
          </div>
          <Input aria-label={tr('Montant {unit}', { unit: tr(b.unit) })} type="number" min={0} step="0.01" placeholder={`€ ${tr(b.unit)}`} value={form.amount} onChange={(e) => setForm({ ...form, amount: e.target.value })} className="w-32" />
          <Button type="submit" variant="secondary" disabled={add.isPending}>{tr('Ajouter')}</Button>
          {imputed && (
            // Imputation comptable (P8, 0.6.5) : repliée dans le public ; dans le privé, seulement
            // pour qui l'a déjà saisie, alors ouverte
            <details className="w-full text-[length:var(--sl-text-small)] text-muted" open={b.sector !== 'public' || undefined}>
              <summary aria-controls="sl-imputation" className="flex min-h-[var(--sl-target-min)] w-fit cursor-pointer items-center hover:text-ink">{tr('Imputation comptable (facultatif)')}</summary>
              <div id="sl-imputation" className="flex flex-wrap items-center gap-2 pt-1">
                <Input aria-label={tr('Chapitre')} placeholder={tr('Chapitre (21)')} value={form.chapter} maxLength={10} onChange={(e) => setForm({ ...form, chapter: e.target.value })} className="w-32" />
                <Input aria-label={tr('Nature')} placeholder={tr('Nature (2183)')} value={form.nature} maxLength={20} onChange={(e) => setForm({ ...form, nature: e.target.value })} className="w-32" />
                <Input aria-label={tr('Fonction')} placeholder={tr('Fonction (020)')} value={form.function_code} maxLength={10} onChange={(e) => setForm({ ...form, function_code: e.target.value })} className="w-32" />
              </div>
            </details>
          )}
        </form>
      )}
    </>
  )
}

function Orders({ b, projectId, onChange }: { b: Budget; projectId: string; onChange: (b: Budget) => void }) {
  const [open, setOpen] = useState<string | null>(null)
  const [adding, setAdding] = useState(false)
  return (
    <>
      {b.can_edit && !adding && (
        <div className="border-b border-line px-5 py-2.5">
          <Button size="sm" variant="secondary" onClick={() => setAdding(true)}>{tr('Nouvelle commande')}</Button>
        </div>
      )}
      {adding && <NewOrder b={b} projectId={projectId} onDone={(x) => { if (x) onChange(x); setAdding(false) }} />}
      <ul className="m-0 flex list-none flex-col p-0">
        {b.orders.length === 0 && <li className="px-5 py-4 text-muted">{tr('Aucune commande.')}</li>}
        {b.orders.map((o) => (
          <OrderRow key={o.id} b={b} o={o} open={open === o.id} onToggle={() => setOpen(open === o.id ? null : o.id)} onChange={onChange} />
        ))}
      </ul>
    </>
  )
}

function NewOrder({ b, projectId, onDone }: { b: Budget; projectId: string; onDone: (b?: Budget) => void }) {
  const qc = useQueryClient()
  const [form, setForm] = useState({ number: '', label: '', amount: '', vat_rate: '20', ordered_on: today(), budget_line_id: b.lines[0]?.id ?? '', company_id: '', contract_id: '' })
  const [newSupplier, setNewSupplier] = useState('')
  const add = useMutation({
    mutationFn: async () => {
      let company = form.company_id
      if (company === 'new' && newSupplier.trim()) {
        const p = await api.procurement.addSupplier({ name: newSupplier.trim() })
        qc.setQueryData(['procurement'], p)
        company = p.suppliers.find((s) => s.name.toLowerCase() === newSupplier.trim().toLowerCase())?.id ?? ''
      }
      return api.budget.addOrder(projectId, {
        number: form.number.trim(),
        label: form.label.trim(),
        amount: Number(form.amount),
        vat_rate: Number(form.vat_rate),
        ordered_on: form.ordered_on,
        budget_line_id: form.budget_line_id || null,
        company_id: company && company !== 'new' ? company : null,
        contract_id: form.contract_id || null,
      })
    },
    onSuccess: (x) => {
      // Dépassement en mode « avertir » : le panneau le dit (set), pas deux messages
      if (!x.warning) toast.success(tr('Commande enregistrée'))
      onDone(x)
    },
    onError: (e: Error) => toast.error(e.message),
  })
  const contracts = b.contracts.filter((c) => !form.company_id || form.company_id === 'new' || c.company_id === form.company_id)
  const submit = (e: FormEvent) => {
    e.preventDefault()
    // Mode « bloquer » : le bouton reste atteignable, un clic ramène sur le message
    if (blocked) {
      const message = document.getElementById('order-credit')
      message?.scrollIntoView({ block: 'center' })
      return message?.focus()
    }
    add.mutate()
  }
  const valid = form.number.trim() && form.label.trim().length >= 2 && Number(form.amount) > 0 && form.ordered_on
  const blocked = b.credit_control === 'block' && overrunOf(b, form.budget_line_id, Number(form.amount)) > 0
  return (
    <form onSubmit={submit} className="flex flex-col gap-2 border-b border-line bg-bg px-5 py-3">
      <div className="flex flex-wrap gap-2">
        <Input aria-label={tr('Numéro de commande')} placeholder="BC-2026-075" value={form.number} onChange={(e) => setForm({ ...form, number: e.target.value })} className="w-40" />
        <div className="min-w-[12rem] flex-1">
          <Input aria-label={tr('Objet de la commande')} placeholder={tr('Objet')} value={form.label} onChange={(e) => setForm({ ...form, label: e.target.value })} />
        </div>
        <Input aria-label={tr('Montant {unit}', { unit: tr(b.unit) })} type="number" min={0} step="0.01" placeholder={`€ ${tr(b.unit)}`} value={form.amount} onChange={(e) => setForm({ ...form, amount: e.target.value })} className="w-32" />
        <Select aria-label={tr('Taux de TVA')} value={form.vat_rate} onChange={(e) => setForm({ ...form, vat_rate: e.target.value })} className="w-28">
          {VAT_RATES.map((r) => (
            <option key={r} value={String(r)}>{tr('TVA {toLocaleString} %', { toLocaleString: r.toLocaleString(locale()) })}</option>
          ))}
        </Select>
        <Input aria-label={tr('Date de commande')} type="date" value={form.ordered_on} onChange={(e) => setForm({ ...form, ordered_on: e.target.value })} className="w-40" />
      </div>
      <div className="flex flex-wrap gap-2">
        <Select aria-label={tr('Ligne de budget')} value={form.budget_line_id} onChange={(e) => setForm({ ...form, budget_line_id: e.target.value })} className="w-auto max-w-full">
          <option value="">{tr('Sans ligne de budget')}</option>
          {b.lines.map((l) => (
            <option key={l.id} value={l.id}>
              {lineOption(b, l)}
            </option>
          ))}
        </Select>
        <Select aria-label={tr('Fournisseur')} value={form.company_id} onChange={(e) => setForm({ ...form, company_id: e.target.value, contract_id: '' })} className="w-auto max-w-full">
          <option value="">{tr('Fournisseur…')}</option>
          {b.suppliers.map((s) => (
            <option key={s.id} value={s.id}>
              {s.name}
            </option>
          ))}
          <option value="new">{tr('+ Nouveau fournisseur')}</option>
        </Select>
        {form.company_id === 'new' && <Input aria-label={tr('Nom du nouveau fournisseur')} placeholder={tr('Nom du fournisseur')} value={newSupplier} onChange={(e) => setNewSupplier(e.target.value)} className="w-56" />}
        {contracts.length > 0 && (
          <Select aria-label={tr('Marché')} value={form.contract_id} onChange={(e) => setForm({ ...form, contract_id: e.target.value })} className="w-auto max-w-full">
            <option value="">{tr('Hors marché')}</option>
            {contracts.map((c) => (
              <option key={c.id} value={c.id}>
                {c.reference} · {c.title}
              </option>
            ))}
          </Select>
        )}
      </div>
      <OrderCredit b={b} lineId={form.budget_line_id} amount={Number(form.amount)} id="order-credit" />
      <div className="flex gap-2">
        <Button type="submit" variant="primary" disabled={!valid || add.isPending} aria-disabled={blocked || undefined} aria-describedby={blocked ? 'order-credit' : undefined}>{tr('Engager la commande')}</Button>
        <Button variant="ghost" onClick={() => onDone()}>{tr('Annuler')}</Button>
      </div>
    </form>
  )
}

function OrderRow({ b, o, open, onToggle, onChange }: { b: Budget; o: OrderItem; open: boolean; onToggle: () => void; onChange: (b: Budget) => void }) {
  const onError = (e: Error) => toast.error(e.message)
  const patch = useMutation({ mutationFn: (body: Parameters<typeof api.budget.patchOrder>[1]) => api.budget.patchOrder(o.id, body), onSuccess: onChange, onError })
  const remove = useMutation({ mutationFn: () => api.budget.removeOrder(o.id), onSuccess: onChange, onError })
  const pay = useMutation({ mutationFn: ({ id, on }: { id: string; on: string | null }) => api.budget.payInvoice(id, on), onSuccess: onChange, onError })
  const dropInvoice = useMutation({ mutationFn: api.budget.removeInvoice, onSuccess: onChange, onError })
  const [inv, setInv] = useState({ number: '', amount: '', invoice_date: today() })
  const addInvoice = useMutation({
    mutationFn: () => api.budget.addInvoice(o.id, { number: inv.number.trim(), amount: Number(inv.amount), invoice_date: inv.invoice_date }),
    onSuccess: (x) => {
      onChange(x)
      setInv({ number: '', amount: '', invoice_date: today() })
    },
    onError,
  })
  const share = pct(o.invoiced, o.amount)
  const tone = o.status === 'cancelled' ? 'neutral' : o.status === 'closed' ? 'calm' : 'accent'
  return (
    <li className={cn('border-b border-line last:border-b-0', o.status === 'cancelled' && 'opacity-60')}>
      <button type="button" aria-expanded={open} onClick={onToggle} className="flex w-full flex-wrap items-center gap-x-3 gap-y-1 px-5 py-2.5 text-left hover:bg-sunken">
        <span className="font-data text-[length:var(--sl-text-small)] text-muted">{o.number}</span>
        <span className="min-w-0 flex-1 font-semibold"><CodeMark code={o.code} />{o.label}</span>
        {o.company && <span className="text-muted">{o.company.name}</span>}
        <span className="flex flex-col items-end leading-tight">
          <span className="font-data">{eurosExact(o.amount)}</span>
          {o.vat && <span className="text-[length:var(--sl-text-min)] text-muted">{vatNote(b, o.vat, o.vat_rate)}</span>}
        </span>
        <Badge tone={tone}>{statusLabel[o.status]}</Badge>
        <span className="flex w-full items-center gap-2 text-[length:var(--sl-text-min)] text-muted">
          <span className="h-1.5 flex-1 rounded-full bg-sunken">
            <span className="block h-1.5 rounded-full bg-calm" style={{ width: `${Math.min(share, 100)}%` }} />
          </span>{tr('{share} % facturé · commandée le {frDate} · exercice {year}{v}', { share, frDate: frDate(o.ordered_on), year: o.fiscal_year ?? o.ordered_on.slice(0, 4), v: o.contract && tr(' · marché {reference}', { reference: o.contract.reference }) })}</span>
      </button>
      {open && (
        <div className="flex flex-col gap-2 bg-bg px-5 py-3">
          {o.invoices.length === 0 && <span className="text-muted">{tr('Aucune facture.')}</span>}
          {o.invoices.map((i) => (
            <div key={i.id} className="flex flex-wrap items-center gap-x-3 gap-y-1">
              <CodeMark code={i.code} fixed />
              <span className="font-data text-[length:var(--sl-text-small)]">{i.number}</span>
              <span className="text-muted">{frDate(i.invoice_date)}</span>
              {i.future && <Badge tone="swell">{tr('Datée après aujourd’hui')}</Badge>}
              <span className="font-data">{eurosExact(i.amount)}</span>
              {i.vat && <span className="text-[length:var(--sl-text-min)] text-muted">{vatNote(b, i.vat, i.vat_rate)}</span>}
              {b.can_edit ? (
                <label className="flex items-center gap-1.5 text-[length:var(--sl-text-small)]">
                  <input type="checkbox" checked={Boolean(i.paid_on)} onChange={(e) => pay.mutate({ id: i.id, on: e.target.checked ? today() : null })} />
                  {i.paid_on ? tr('Payée le {frDate}', { frDate: frDate(i.paid_on) }) : tr('À payer')}
                </label>
              ) : (
                <span className="text-muted">{i.paid_on ? tr('Payée le {frDate}', { frDate: frDate(i.paid_on) }) : tr('À payer')}</span>
              )}
              {b.can_edit && o.status === 'ordered' && (
                <Button size="sm" variant="ghost" aria-label={tr('Retirer la facture {number}', { number: i.number })} onClick={async () => (await askConfirm(tr('Retirer la facture {number} ?', { number: i.number }), tr('Son montant ne compte plus dans le facturé de la commande. C’est définitif.'), tr('Retirer'))) && dropInvoice.mutate(i.id)}>
                  ×
                </Button>
              )}
            </div>
          ))}
          {b.can_edit && o.status === 'ordered' && (
            <form
              className="flex flex-wrap items-end gap-2"
              onSubmit={(e) => {
                e.preventDefault()
                if (inv.number.trim() && Number(inv.amount) > 0) addInvoice.mutate()
              }}
            >
              <Input aria-label={tr('Numéro de facture')} placeholder={tr('Facture n°')} value={inv.number} onChange={(e) => setInv({ ...inv, number: e.target.value })} className="w-36" />
              <Input aria-label={tr('Montant facturé {unit}', { unit: tr(b.unit) })} type="number" min={0} step="0.01" placeholder={tr('Reste {eurosExact}', { eurosExact: eurosExact(toInvoice(o)) })} value={inv.amount} onChange={(e) => setInv({ ...inv, amount: e.target.value })} className="w-44" />
              <Input aria-label={tr('Date de facture')} type="date" value={inv.invoice_date} onChange={(e) => setInv({ ...inv, invoice_date: e.target.value })} className="w-40" />
              <Button type="submit" size="sm" variant="secondary" disabled={addInvoice.isPending}>{tr('Ajouter la facture')}</Button>
            </form>
          )}
          <Subcontracts b={b} o={o} onChange={onChange} />
          {b.can_edit && (
            <div className="flex flex-wrap gap-2 border-t border-line pt-2">
              <OrderYear o={o} onSave={(fiscal_year) => patch.mutate({ fiscal_year })} />
              {o.status === 'ordered' && (
                <Button size="sm" variant="ghost" title={tr('Le reste non facturé est dégagé')} onClick={() => patch.mutate({ status: 'closed' })}>{tr('Solder')}</Button>
              )}
              {o.status !== 'ordered' && (
                <Button size="sm" variant="ghost" onClick={() => patch.mutate({ status: 'ordered' })}>{tr('Rouvrir')}</Button>
              )}
              {o.status === 'ordered' && o.invoiced === 0 && (
                <Button size="sm" variant="ghost" onClick={() => patch.mutate({ status: 'cancelled' })}>{tr('Annuler la commande')}</Button>
              )}
              {o.invoices.length === 0 && (
                <Button size="sm" variant="ghost" onClick={async () => (await askConfirm(tr('Supprimer la commande {number} ?', { number: o.number }), tr('« {label} » sort du budget. C’est définitif.', { label: o.label }))) && remove.mutate()}>{tr('Supprimer')}</Button>
              )}
            </div>
          )}
        </div>
      )}
    </li>
  )
}

/** Sous-traitance déclarée sur une commande : qui, quoi, combien, paiement direct, acceptation */
function Subcontracts({ b, o, onChange }: { b: Budget; o: OrderItem; onChange: (b: Budget) => void }) {
  const onError = (e: Error) => toast.error(e.message)
  const [form, setForm] = useState({ name: '', siret: '', scope: '', amount: '' })
  const [adding, setAdding] = useState(false)
  const add = useMutation({
    mutationFn: () =>
      api.budget.addSubcontract(o.id, { name: form.name.trim(), siret: form.siret.replace(/\s/g, '') || null, scope: form.scope.trim(), amount: Number(form.amount) }),
    onSuccess: (x) => {
      onChange(x)
      setForm({ name: '', siret: '', scope: '', amount: '' })
      setAdding(false)
      toast.success(tr('Sous-traitant déclaré'))
    },
    onError,
  })
  const patch = useMutation({
    mutationFn: ({ id, body }: { id: string; body: Parameters<typeof api.budget.patchSubcontract>[1] }) => api.budget.patchSubcontract(id, body),
    onSuccess: onChange,
    onError,
  })
  const remove = useMutation({ mutationFn: api.budget.removeSubcontract, onSuccess: onChange, onError })
  const list = o.subcontracts ?? []
  if (!list.length && !b.can_edit) return null
  const total = list.reduce((s, x) => s + x.amount, 0)
  return (
    <div className="flex flex-col gap-1.5 border-t border-line pt-2">
      <span className="text-[length:var(--sl-text-small)] font-semibold text-muted">{tr('Sous-traitance{v}', { v: list.length ? tr(' · {eurosExact} sur {eurosExact2}', { eurosExact: eurosExact(total), eurosExact2: eurosExact(o.amount) }) : '' })}</span>
      {list.map((x) => (
        <div key={x.id} className="flex flex-wrap items-center gap-x-3 gap-y-1 text-[length:var(--sl-text-small)]">
          <span className="font-medium">{x.name}</span>
          <span className="text-muted">{x.scope}</span>
          <span className="font-data">{eurosExact(x.amount)}</span>
          {b.can_edit ? (
            <label className="flex items-center gap-1.5 text-[length:var(--sl-text-small)]">
              <input type="checkbox" checked={x.direct_payment} onChange={(e) => patch.mutate({ id: x.id, body: { direct_payment: e.target.checked } })} />{tr('Paiement direct')}</label>
          ) : (
            x.direct_payment && <span className="text-[length:var(--sl-text-small)] text-muted">{tr('paiement direct')}</span>
          )}
          {x.direct_payment_expected && !x.direct_payment && <Badge tone="swell">{tr('paiement direct attendu (600 € TTC ou plus)')}</Badge>}
          {x.accepted_on ? (
            <span className="text-[length:var(--sl-text-small)] text-muted">{tr('acceptée le {frDate}', { frDate: frDate(x.accepted_on) })}</span>
          ) : b.can_edit ? (
            <Button size="sm" variant="ghost" onClick={() => patch.mutate({ id: x.id, body: { accepted_on: today() } })}>{tr('Marquer acceptée')}</Button>
          ) : (
            <Badge tone="swell">{tr('à accepter')}</Badge>
          )}
          {b.can_edit && (
            <Button size="sm" variant="ghost" aria-label={tr('Retirer {name}', { name: x.name })} onClick={async () => (await askConfirm(tr('Retirer « {name} » ?', { name: x.name }), tr('La sous-traitance n’est plus déclarée sur ce marché. C’est définitif.'), tr('Retirer'))) && remove.mutate(x.id)}>
              ×
            </Button>
          )}
        </div>
      ))}
      {b.can_edit && !adding && (
        <span>
          <Button size="sm" variant="ghost" onClick={() => setAdding(true)}>{tr('Déclarer un sous-traitant')}</Button>
        </span>
      )}
      {adding && (
        <form
          className="flex flex-wrap items-center gap-2"
          onSubmit={(e) => {
            e.preventDefault()
            if (form.name.trim().length >= 2 && form.scope.trim().length >= 2 && Number(form.amount) > 0) add.mutate()
          }}
        >
          <Input aria-label={tr('Sous-traitant')} placeholder={tr('Entreprise')} value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} className="w-44" />
          <Input aria-label={tr('SIRET du sous-traitant')} placeholder={tr('SIRET (facultatif)')} inputMode="numeric" value={form.siret} onChange={(e) => setForm({ ...form, siret: e.target.value })} className="w-40" />
          <Input aria-label={tr('Prestations sous-traitées')} placeholder={tr('Prestations')} value={form.scope} onChange={(e) => setForm({ ...form, scope: e.target.value })} className="w-48" />
          <Input aria-label={tr('Montant sous-traité {unit}', { unit: tr(b.unit) })} type="number" min={0} step="0.01" placeholder={`€ ${tr(b.unit)}`} value={form.amount} onChange={(e) => setForm({ ...form, amount: e.target.value })} className="w-32" />
          <Button type="submit" size="sm" variant="secondary" disabled={add.isPending}>{tr('Déclarer')}</Button>
          <Button size="sm" variant="ghost" onClick={() => setAdding(false)}>{tr('Annuler')}</Button>
        </form>
      )}
    </div>
  )
}

/** Exercice de l'engagement (0.5.0) : celui de sa ligne par défaut, modifiable (report, anticipation). */
function OrderYear({ o, onSave }: { o: OrderItem; onSave: (year: number) => void }) {
  const current = o.fiscal_year ?? Number(o.ordered_on.slice(0, 4))
  const [year, setYear] = useState(String(current))
  const value = Number(year)
  return (
    <form
      className="flex items-center gap-2"
      onSubmit={(e) => {
        e.preventDefault()
        if (value >= 2000 && value <= 2100 && value !== current) onSave(value)
      }}
    >
      <Input aria-label={tr('Exercice de l’engagement')} type="number" min={2000} max={2100} value={year} onChange={(e) => setYear(e.target.value)} className="w-24" />
      <Button type="submit" size="sm" variant="ghost" disabled={value === current}>{tr('Changer d’exercice')}</Button>
    </form>
  )
}
