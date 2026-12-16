/**
 * Import d'un fichier Excel de budget, commandes et factures (0.5.1, maquette validée le 28/11,
 * vues 1, 3 et 4) : le fichier est d'abord lu à blanc, le rapport dit ce qui serait créé, mis à
 * jour, laissé tel quel ou refusé, puis la personne confirme. Rien n'est écrit avant, rien n'est
 * gardé du fichier ; réimporter le même fichier ne double rien (références).
 */
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useId, useState } from 'react'

import { api, type BudgetImportReport, type BudgetImportRow } from '../../api'
import { cn } from '../../lib/cn'
import { download } from '../../lib/download'
import { fileName, stem } from '../../lib/exports'
import { tr } from '../../lib/i18n'
import { importDetail } from './budgetRefusals'
import type { PageAction } from '../../lib/pageActions'
import { Button } from '../../components/ui/Button'
import { Segmented } from '../../components/ui/Tabs'
import { Dialog, DialogContent } from '../../components/ui/Dialog'
import { toast } from '../../components/ui/toast'

const MAX_BYTES = 5 * 1024 * 1024

/** Les deux entrées « Importer » du menu « … » de l'onglet Budget */
export function importActions(projectId: string, projectName: string, open: () => void): PageAction[] {
  const template = async () => {
    try {
      download(await api.budget.importTemplate(projectId), `${fileName(stem('modele-import-budget'), projectName)}.xlsx`)
    } catch (e) {
      toast.error((e as Error).message)
    }
  }
  return [
    { label: tr('Télécharger le modèle d’import (Excel)'), group: 'import', onSelect: () => void template() },
    { label: tr('Importer un fichier (budget, commandes, factures)…'), group: 'import', onSelect: open },
  ]
}

const sheets = (): [string, string][] => [
  ['lines', tr('Lignes')],
  ['orders', tr('Commandes')],
  ['invoices', tr('Factures')],
]

function sheetName(kind: string) {
  return sheets().find(([k]) => k === kind)?.[1] ?? kind
}

function verdict(r: BudgetImportRow) {
  if (r.status === 'refused') return tr('Refusée')
  if (r.warning) return tr('Avertie')
  if (r.status === 'created') return tr('Créée')
  if (r.status === 'updated') return tr('Mise à jour')
  return tr('Inchangée')
}

export function ImportDialog({ projectId, open, onOpenChange }: { projectId: string; open: boolean; onOpenChange: (open: boolean) => void }) {
  const qc = useQueryClient()
  const id = useId()
  const [file, setFile] = useState<File | null>(null)
  const [report, setReport] = useState<BudgetImportReport | null>(null)
  const [all, setAll] = useState(false)
  const reset = () => {
    setFile(null)
    setReport(null)
    setAll(false)
  }
  const close = (o: boolean) => {
    if (!o) reset()
    onOpenChange(o)
  }
  const dry = useMutation({
    mutationFn: (f: File) => api.budget.importFile(projectId, f, false),
    onSuccess: setReport,
    onError: (e: Error) => {
      toast.error(e.message)
      setFile(null)
    },
  })
  const apply = useMutation({
    mutationFn: () => api.budget.importFile(projectId, file as File, true),
    onSuccess: (r) => {
      // Le budget de chaque projet touché, et ce qui en découle (fiche, portefeuille)
      qc.invalidateQueries({ queryKey: ['budget'] })
      qc.invalidateQueries({ queryKey: ['project'] })
      qc.invalidateQueries({ queryKey: ['projects'] })
      qc.invalidateQueries({ queryKey: ['summary'] })
      toast.success(importCounts(r).write > 1 ? tr('Import fait : {count} éléments importés.', { count: importCounts(r).write }) : tr('Import fait : un élément importé.'))
      close(false)
    },
    onError: (e: Error) => toast.error(e.message),
  })
  const choose = (f: File | undefined) => {
    if (!f) return
    if (!f.name.toLowerCase().endsWith('.xlsx')) return toast.error(tr('Déposez un fichier Excel (.xlsx)'))
    if (f.size > MAX_BYTES) return toast.error(tr('Le fichier dépasse 5 Mo'))
    setFile(f)
    dry.mutate(f)
  }

  return (
    <Dialog open={open} onOpenChange={close}>
      <DialogContent title={report && file ? tr('{name} : essai à blanc', { name: file.name }) : tr('Importer un fichier de budget')} wide>
        {!report ? (
          <div className="flex flex-col gap-3">
            <label
              htmlFor={`${id}-file`}
              onDragOver={(e) => e.preventDefault()}
              onDrop={(e) => {
                e.preventDefault()
                choose(e.dataTransfer.files[0])
              }}
              className="flex min-h-32 cursor-pointer flex-col items-center justify-center gap-1 rounded-ui border border-dashed border-line bg-sunken px-4 py-6 text-center"
            >
              <span className="font-medium">{dry.isPending ? tr('Lecture à blanc…') : tr('Choisir un fichier ou le déposer ici')}</span>
              <span className="text-[length:var(--sl-text-small)] text-muted">{tr('Fichier Excel (.xlsx), 5 Mo et 5 000 lignes au plus')}</span>
            </label>
            <input id={`${id}-file`} type="file" accept=".xlsx,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" className="sr-only" disabled={dry.isPending} onChange={(e) => choose(e.target.files?.[0])} />
            <p className="m-0 text-[length:var(--sl-text-small)] text-muted">{tr('Le fichier est d’abord lu à blanc : rien n’est écrit avant votre confirmation. Il n’est pas gardé.')}</p>
          </div>
        ) : (
          <Report report={report} all={all} onAll={setAll} />
        )}
        {report && (
          <div className="mt-4 flex flex-wrap justify-end gap-2">
            <Button variant="ghost" onClick={() => close(false)}>{tr('Annuler')}</Button>
            <Button variant="primary" disabled={importCounts(report).write === 0 || apply.isPending} onClick={() => apply.mutate()}>
              {importCounts(report).write > 1 ? tr('Importer les {count} éléments valides', { count: importCounts(report).write }) : tr('Importer l’élément valide')}
            </Button>
          </div>
        )}
      </DialogContent>
    </Dialog>
  )
}

/** Ce que la confirmation écrira (créés et mis à jour) et ce qui est déjà à jour (inchangés) */
function importCounts(r: BudgetImportReport) {
  const s = Object.values(r.sheets)
  return { write: s.reduce((n, x) => n + x.created + x.updated, 0), same: s.reduce((n, x) => n + x.same, 0) }
}

function Report({ report, all, onAll }: { report: BudgetImportReport; all: boolean; onAll: (all: boolean) => void }) {
  const flagged = report.rows.filter((r) => r.status === 'refused' || r.warning)
  const rows = all ? report.rows : flagged
  const { write, same } = importCounts(report)
  return (
    <div className="flex flex-col gap-3">
      <p role="status" className="m-0">
        {write > 1 ? tr('{count} éléments prêts à importer', { count: write }) : write === 1 ? tr('Un élément prêt à importer') : same > 0 && report.refused === 0 ? tr('Tout est déjà à jour : rien à importer') : tr('Aucun élément à importer')}
        {write > 0 && same > 0 && (same > 1 ? tr(', {count} déjà à jour', { count: same }) : tr(', un déjà à jour'))}
        {report.refused > 0 && (
          <>
            {', '}
            <span className="text-rough">{report.refused > 1 ? tr('{count} refusés', { count: report.refused }) : tr('un refusé')}</span>
          </>
        )}
        {report.warned > 0 && (
          <>
            {', '}
            <span className="text-swell">{report.warned > 1 ? tr('{count} avertis', { count: report.warned }) : tr('un averti')}</span>
          </>
        )}
        .
      </p>
      <div role="region" tabIndex={0} aria-label={tr('Rapport par feuille, tableau défilant')} className="overflow-x-auto">
        <table className="sl-table w-full border-collapse text-[length:var(--sl-text-small)]">
          <caption className="sr-only">{tr('Rapport par feuille')}</caption>
          <thead>
            <tr className="text-muted">
              <th className="py-1.5 pr-3 text-left font-normal">{tr('Feuille')}</th>
              <th className="px-2 py-1.5 text-right font-normal">{tr('Créés')}</th>
              <th className="px-2 py-1.5 text-right font-normal">{tr('Mis à jour')}</th>
              <th className="px-2 py-1.5 text-right font-normal">{tr('Inchangés')}</th>
              <th className="py-1.5 pl-2 text-right font-normal">{tr('Refusés')}</th>
            </tr>
          </thead>
          <tbody className="font-data">
            {sheets().map(([k, label]) => {
              const s = report.sheets[k] ?? { created: 0, updated: 0, same: 0, refused: 0 }
              return (
                <tr key={k} className="border-t border-line">
                  <td className="py-1.5 pr-3 font-body">{label}</td>
                  <td className="px-2 py-1.5 text-right">{s.created}</td>
                  <td className="px-2 py-1.5 text-right">{s.updated}</td>
                  <td className="px-2 py-1.5 text-right">{s.same}</td>
                  <td className={cn('py-1.5 pl-2 text-right', s.refused > 0 && 'text-rough')}>{s.refused}</td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
      <Segmented
        label={tr('Lignes du rapport')}
        className="w-fit"
        value={all ? 'all' : 'flagged'}
        options={[
          ['flagged', tr('Refusés et avertis ({count})', { count: flagged.length })],
          ['all', tr('Tout ({count})', { count: report.rows.length })],
        ]}
        onChange={(v) => onAll(v === 'all')}
      />
      {rows.length > 0 && (
        <div role="region" tabIndex={0} aria-label={tr('Lignes du rapport, tableau défilant')} className="max-h-72 overflow-auto">
          <table className="sl-table w-full border-collapse text-[length:var(--sl-text-small)]">
            <caption className="sr-only">{tr('Lignes du rapport')}</caption>
            <thead>
              <tr className="text-muted">
                <th className="py-1.5 pr-3 text-left font-normal">{tr('Feuille, ligne')}</th>
                <th className="px-2 py-1.5 text-left font-normal">{tr('Référence')}</th>
                <th className="py-1.5 pl-2 text-left font-normal">{tr('Résultat')}</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr key={`${r.sheet}-${r.row}`} className="border-t border-line align-top">
                  <td className="py-1.5 pr-3 whitespace-nowrap">{tr('{sheet}, {row}', { sheet: sheetName(r.sheet), row: r.row })}</td>
                  <td className="px-2 py-1.5 font-data whitespace-nowrap">{r.reference ?? '—'}</td>
                  <td className="py-1.5 pl-2">
                    <span className={cn('font-semibold', r.status === 'refused' ? 'text-rough' : r.warning ? 'text-swell' : undefined)}>{verdict(r)}</span>{' '}
                    {[r.detail, r.warning].filter((x): x is string => Boolean(x)).map(importDetail).join(' ; ')}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {report.refused > 0 && <p className="m-0 text-[length:var(--sl-text-small)] text-muted">{report.refused > 1 ? tr('Les {count} refusés restent de côté : corrigez le fichier et réimportez-le, rien ne sera doublé.', { count: report.refused }) : tr('Le refusé reste de côté : corrigez le fichier et réimportez-le, rien ne sera doublé.')}</p>}
    </div>
  )
}
