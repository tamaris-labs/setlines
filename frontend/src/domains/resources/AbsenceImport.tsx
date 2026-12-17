import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useRef, useState } from 'react'

import { api, type AbsenceImport, type ImportStatus } from '../../api'
import { Button } from '../../components/ui/Button'
import { Dialog, DialogContent } from '../../components/ui/Dialog'
import { Input } from '../../components/ui/Field'
import { toast } from '../../components/ui/toast'
import { cn } from '../../lib/cn'
import { day } from '../../lib/format'
import { tr } from '../../lib/i18n'
import { useHidden } from '../../lib/modules'
import { useMe } from '../../lib/session'

/**
 * Import des absences (0.4.3, Pro) : un fichier CSV ou iCal exporté du SIRH, lu d'abord en aperçu,
 * appliqué ensuite. Seules les dates passent : le motif n'est jamais lu. Une absence saisie à la
 * main n'est jamais touchée ; un nouvel import du même fichier met à jour sans doublon.
 */
const STATUS: Record<ImportStatus, string> = {
  new: tr('ajoutée'),
  update: tr('dates changées'),
  same: tr('déjà là'),
  unknown: tr('adresse inconnue'),
  manual: tr('saisie à la main, gardée'),
  invalid: tr('ligne illisible'),
  removed: tr('annulée, retirée'),
  cancelled: tr('annulée, rien à retirer'),
  taken: tr('identifiant d’une autre personne, écartée'),
}
const KEPT = new Set<ImportStatus>(['new', 'update', 'removed'])

/** Compte rendu d'un import ou d'une lecture du flux ; les absences retirées (annulées) si il y en a */
function imported(out: AbsenceImport): string {
  const vars = { added: out.added, updated: out.updated, removed: out.removed ?? 0 }
  return vars.removed
    ? tr('{added} absence(s) ajoutée(s), {updated} mise(s) à jour, {removed} retirée(s)', vars)
    : tr('{added} absence(s) ajoutée(s), {updated} mise(s) à jour', vars)
}

export function AbsenceImportDialog({ open, onClose }: { open: boolean; onClose: () => void }) {
  // Flux iCal : fonction Pro, cachée sans la licence qui l'ouvre (tri du 16/12, sinon un 404)
  const feed = !useHidden(useMe().data).has('absence_feed')
  const qc = useQueryClient()
  const fileInput = useRef<HTMLInputElement>(null)
  const [file, setFile] = useState<{ name: string; format: 'csv' | 'ical'; content: string } | null>(null)
  const [preview, setPreview] = useState<AbsenceImport | null>(null)
  const close = () => {
    setFile(null)
    setPreview(null)
    onClose()
  }
  const look = useMutation({
    mutationFn: (f: { format: 'csv' | 'ical'; content: string }) => api.absences.preview(f.format, f.content),
    onSuccess: setPreview,
    onError: (e: Error) => toast.error(e.message),
  })
  const apply = useMutation({
    mutationFn: () => api.absences.import(file!.format, file!.content),
    onSuccess: (out) => {
      qc.invalidateQueries({ queryKey: ['load'] })
      qc.invalidateQueries({ queryKey: ['teams'] })
      toast.success(imported(out))
      close()
    },
    onError: (e: Error) => toast.error(e.message),
  })
  const pick = async (f: File | undefined) => {
    if (!f) return
    const format = /\.(ics|ical)$/i.test(f.name) ? 'ical' : 'csv'
    const content = await f.text()
    setFile({ name: f.name, format, content })
    look.mutate({ format, content })
  }
  const useful = preview?.rows.filter((r) => KEPT.has(r.status)).length ?? 0
  return (
    <Dialog open={open} onOpenChange={(o) => !o && close()}>
      {open && (
        <DialogContent
          title={tr('Importer des absences')}
          description={tr('Fichier CSV (courriel ; début ; fin ; demi-journée ; identifiant) ou agenda iCal du SIRH. Seules les dates sont reprises, jamais le motif.')}
        >
          <div className="flex flex-col gap-3">
            <p className="m-0 font-semibold">{tr('Importer un fichier')}</p>
            {/* Le champ natif parle la langue du navigateur : un bouton à nous, le nom du fichier à côté */}
            <input ref={fileInput} type="file" className="sr-only" tabIndex={-1} accept=".csv,.txt,.ics,.ical,text/csv,text/calendar" aria-label={tr('Fichier des absences')} onChange={(e) => void pick(e.target.files?.[0])} />
            <span className="flex min-w-0 flex-wrap items-center gap-2">
              <Button variant="secondary" onClick={() => fileInput.current?.click()}>
                {file ? tr('Changer de fichier') : tr('Choisir un fichier')}
              </Button>
              <span className="min-w-0 break-all text-muted">{file ? file.name : tr('Aucun fichier choisi : l’import attend un fichier CSV ou iCal.')}</span>
            </span>
            {preview && (
              <>
                <p className="m-0">
                  {tr('{n} ligne(s) lue(s) dans {file} : {useful} à reprendre, {skipped} écartée(s).', { n: preview.rows.length, file: file?.name ?? '', useful, skipped: preview.skipped })}
                </p>
                <div role="region" tabIndex={0} aria-label={tr('Aperçu de l’import, tableau défilant')} className="max-h-[45vh] overflow-auto">
                  <table className="sl-table w-full border-collapse text-[length:var(--sl-text-small)]">
                    <caption className="sr-only">{tr('Aperçu de l’import')}</caption>
                    <thead>
                      <tr className="text-muted">
                        <th className="py-1 text-left font-medium">{tr('Ligne')}</th>
                        <th className="py-1 text-left font-medium">{tr('Personne')}</th>
                        <th className="py-1 text-left font-medium">{tr('Dates')}</th>
                        <th className="py-1 text-left font-medium">{tr('Suite')}</th>
                      </tr>
                    </thead>
                    <tbody>
                      {preview.rows.map((r) => (
                        <tr key={r.line} className="border-t border-line">
                          <td className="py-1 font-data">{r.line}</td>
                          <td className="py-1">{r.name ?? r.email ?? '—'}</td>
                          <td className="py-1">{r.start ? `${day(r.start, false)}${r.end && r.end !== r.start ? ` → ${day(r.end, false)}` : ''}${r.half_day ? ` (${tr('½ journée')})` : ''}` : '—'}</td>
                          <td className={cn('py-1', KEPT.has(r.status) ? 'text-ink' : 'text-muted')}>{STATUS[r.status]}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </>
            )}
            <span className="flex justify-end gap-2">
              <Button variant="ghost" onClick={close}>{tr('Annuler')}</Button>
              <Button disabled={!useful || apply.isPending} onClick={() => apply.mutate()}>
                {useful ? tr('Importer {n} absence(s)', { n: useful }) : tr('Importer')}
              </Button>
            </span>
            {feed && <FeedSettings />}
          </div>
        </DialogContent>
      )}
    </Dialog>
  )
}

/** État d'une lecture : le compte rendu du serveur, traduit */
function feedStatus(status?: string | null): string {
  const r = /^(\d+) ajoutées, (\d+) mises à jour, (\d+) retirées, (\d+) écartées$/.exec(status ?? '')
  if (r) return tr('{added} ajoutées, {updated} mises à jour, {removed} retirées, {skipped} écartées', { added: r[1], updated: r[2], removed: r[3], skipped: r[4] })
  const m = /^(\d+) ajoutées, (\d+) mises à jour, (\d+) écartées$/.exec(status ?? '')
  if (m) return tr('{added} ajoutées, {updated} mises à jour, {skipped} écartées', { added: m[1], updated: m[2], skipped: m[3] })
  return status ? tr(status) : ''
}

/** Flux iCal du SIRH : une adresse relue chaque nuit, ou à la demande */
function FeedSettings() {
  const qc = useQueryClient()
  const q = useQuery({ queryKey: ['absences', 'feed'], queryFn: api.absences.feed })
  // L'adresse enregistrée ne se relit que masquée (elle porte souvent un jeton) : le champ sert
  // à en saisir une nouvelle
  const [url, setUrl] = useState('')
  const save = useMutation({
    mutationFn: (next: string | null) => api.absences.setFeed(next),
    onSuccess: (data) => {
      qc.setQueryData(['absences', 'feed'], data)
      setUrl('')
      toast.success(data.url ? tr('Flux enregistré : il sera relu chaque nuit') : tr('Flux retiré'))
    },
    onError: (e: Error) => toast.error(e.message),
  })
  const read = useMutation({
    mutationFn: api.absences.readFeed,
    onSuccess: (out) => {
      qc.invalidateQueries({ queryKey: ['absences', 'feed'] })
      qc.invalidateQueries({ queryKey: ['load'] })
      toast.success(imported(out))
    },
    onError: (e: Error) => {
      qc.invalidateQueries({ queryKey: ['absences', 'feed'] })
      toast.error(e.message)
    },
  })
  return (
    <section aria-label={tr('Flux iCal relu chaque nuit')} className="flex flex-col gap-2 border-t border-line pt-3">
      <p className="m-0 font-semibold">{tr('Flux iCal relu chaque nuit')}</p>
      <span className="flex flex-wrap items-center gap-2">
        <Input aria-label={tr('Adresse du flux iCal')} placeholder={q.data?.url ?? 'https://…/absences.ics'} value={url} onChange={(e) => setUrl(e.target.value)} className="min-w-0 flex-1" />
        <Button size="sm" variant="secondary" disabled={!url.trim() || save.isPending} onClick={() => save.mutate(url.trim())}>{tr('Enregistrer')}</Button>
        <Button size="sm" variant="ghost" disabled={!q.data?.url || read.isPending} onClick={() => read.mutate()}>{tr('Lire maintenant')}</Button>
        {q.data?.url && <Button size="sm" variant="ghost" disabled={save.isPending} onClick={() => save.mutate(null)}>{tr('Retirer')}</Button>}
      </span>
      {q.data?.read_at && (
        <p className="m-0 text-[length:var(--sl-text-small)] text-muted">
          {tr('Dernière lecture le {when} : {status}', { when: day(q.data.read_at.slice(0, 10)), status: feedStatus(q.data.status) })}
        </p>
      )}
    </section>
  )
}
