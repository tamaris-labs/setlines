import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useRef, useState } from 'react'

import { api, type AgileData, type BacklogImportResult, type BacklogPreview, type StoryKind, type StoryStatus } from '../../api'
import { Badge } from '../../components/ui/Badge'
import { Button } from '../../components/ui/Button'
import { Dialog, DialogContent } from '../../components/ui/Dialog'
import { toast } from '../../components/ui/toast'
import { backlogSummary, sourceNotice } from '../../lib/importSource'
import { kindLabel, statusLabel } from '../../lib/agile'
import { tr } from '../../lib/i18n'

/**
 * Reprendre un backlog par fichier (0.6.3) : l'export CSV de Jira, Linear ou GitHub Issues.
 * Fichier, aperçu et rapport à blanc d'un coup, puis « Reprendre » ; rien n'est écrit avant.
 */
export function BacklogImport({ data }: { data: AgileData }) {
  const qc = useQueryClient()
  const input = useRef<HTMLInputElement>(null)
  const [open, setOpen] = useState(false)
  const [file, setFile] = useState<File | null>(null)
  const [preview, setPreview] = useState<BacklogPreview | null>(null)
  const [dry, setDry] = useState<BacklogImportResult | null>(null)
  const [done, setDone] = useState<BacklogImportResult | null>(null)

  const reset = () => {
    setFile(null)
    setPreview(null)
    setDry(null)
    setDone(null)
  }
  const read = useMutation({
    mutationFn: async (f: File) => ({ preview: await api.agile.backlogImportPreview(data.project_id, f), report: await api.agile.backlogImport(data.project_id, f, true) }),
    onSuccess: (r) => {
      setPreview(r.preview)
      setDry(r.report)
    },
    onError: (e: Error) => {
      toast.error(e.message)
      reset()
    },
  })
  const run = useMutation({
    mutationFn: (f: File) => api.agile.backlogImport(data.project_id, f),
    onSuccess: (r) => {
      setDone(r)
      qc.invalidateQueries({ queryKey: ['agile', data.project_id] })
      qc.invalidateQueries({ queryKey: ['agile-metrics', data.project_id] })
      qc.invalidateQueries({ queryKey: ['project', data.project_id] })
    },
    onError: (e: Error) => toast.error(e.message),
  })
  if (!data.can_edit) return null
  const shown = done ?? dry

  return (
    <Dialog
      open={open}
      onOpenChange={(v) => {
        setOpen(v)
        if (!v) reset()
      }}
    >
      <Button size="sm" variant="secondary" onClick={() => setOpen(true)}>{tr('Importer un backlog')}</Button>
      {open && (
        <DialogContent
          title={tr('Importer un backlog')}
          description={tr('L\'export CSV de Jira, Linear ou GitHub Issues : les tickets deviennent des stories, les epics sont retrouvées par leur nom ou créées. Rien n\'est écrit avant que vous confirmiez.')}
          wide
        >
          {!file || (!preview && read.isPending) ? (
            <div className="flex flex-col gap-3">
              <Button variant="primary" disabled={read.isPending} onClick={() => input.current?.click()}>
                {read.isPending ? tr('Lecture du fichier…') : tr('Choisir un fichier CSV')}
              </Button>
              <input
                ref={input}
                type="file"
                accept=".csv,.txt"
                className="sr-only"
                aria-label={tr('Fichier du backlog à importer')}
                onChange={(e) => {
                  const f = e.target.files?.[0]
                  if (!f) return
                  setFile(f)
                  read.mutate(f)
                }}
              />
              <p className="m-0 text-muted">{tr('5 Mo au plus. Les assignés sont rapprochés des membres par courriel puis par nom, sinon gardés en texte : aucun compte n\'est créé.')}</p>
            </div>
          ) : preview && shown ? (
            <div className="flex flex-col gap-4">
              <div className="flex flex-wrap items-center gap-2">
                <strong>{preview.filename}</strong>
                {sourceNotice(preview.source) && <Badge tone="accent">{sourceNotice(preview.source)}</Badge>}
              </div>
              {!done && (
                <div role="region" tabIndex={0} aria-label={tr('Aperçu des stories, défilant')} className="overflow-x-auto">
                  <table className="sl-table w-full border-collapse text-[length:var(--sl-text-small)]">
                    <caption className="sr-only">{tr('Aperçu des stories')}</caption>
                    <thead>
                      <tr className="text-left text-muted">
                        <th className="px-2 py-1 font-normal">{tr('Titre')}</th>
                        <th className="px-2 py-1 font-normal">{tr('Type')}</th>
                        <th className="px-2 py-1 font-normal">{tr('Statut')}</th>
                        <th className="px-2 py-1 font-normal">{tr('Points')}</th>
                        <th className="px-2 py-1 font-normal">{tr('Epic')}</th>
                        <th className="px-2 py-1 font-normal">{tr('Assigné')}</th>
                      </tr>
                    </thead>
                    <tbody>
                      {preview.rows.map((r) => (
                        <tr key={r.row} className="border-t border-line">
                          <td className="max-w-64 truncate px-2 py-1" title={r.title}>{r.title}</td>
                          <td className="px-2 py-1">{kindLabel[r.kind as StoryKind] ?? r.kind}</td>
                          <td className="px-2 py-1">{statusLabel[r.status as StoryStatus] ?? r.status}</td>
                          <td className="px-2 py-1 font-data">{r.points ?? ''}</td>
                          <td className="max-w-40 truncate px-2 py-1">{r.epic ?? ''}</td>
                          <td className="max-w-40 truncate px-2 py-1">{r.assignee ?? ''}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                  {preview.row_count > preview.rows.length && <p className="m-0 mt-1 text-muted">{tr('Aperçu des {n} premières stories sur {row_count}.', { n: preview.rows.length, row_count: preview.row_count })}</p>}
                </div>
              )}
              <div className="flex flex-col gap-2 rounded-ui border border-line p-4">
                <h3 className="m-0 text-[length:var(--sl-panel-title)] font-display-style">
                  {done ? tr('Backlog repris') : tr('Rapport à blanc : rien n\'est encore écrit')}
                </h3>
                <p className="m-0">{backlogSummary(shown)}</p>
                {shown.rejected.length > 0 && (
                  <ul className="m-0 list-none p-0 text-muted">
                    {shown.rejected.map((r, i) => (
                      <li key={i}><span className="font-data">{tr('Ligne {row}', { row: r.row })}</span> · {r.reason}</li>
                    ))}
                  </ul>
                )}
                {shown.corrected.length > 0 && (
                  <ul className="m-0 list-none p-0 text-muted">
                    {shown.corrected.map((c, i) => (
                      <li key={i}><span className="font-data">{tr('Ligne {row}', { row: c.row })}</span> · {c.note}</li>
                    ))}
                  </ul>
                )}
              </div>
              <div className="flex flex-wrap justify-end gap-2">
                {done ? (
                  <Button variant="primary" onClick={() => setOpen(false)}>{tr('Fermer l’import')}</Button>
                ) : (
                  <>
                    <Button variant="ghost" onClick={reset}>{tr('Choisir un autre fichier')}</Button>
                    <Button variant="primary" disabled={run.isPending || shown.imported === 0} onClick={() => file && run.mutate(file)}>
                      {run.isPending ? tr('Import en cours…') : tr('Reprendre')}
                    </Button>
                  </>
                )}
              </div>
            </div>
          ) : null}
        </DialogContent>
      )}
    </Dialog>
  )
}
