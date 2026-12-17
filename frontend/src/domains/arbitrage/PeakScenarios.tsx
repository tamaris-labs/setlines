import { useMutation, useQueries, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'

import { api, type PeakScenario, type PeakView, type SavedScenario } from '../../api'
import { cn } from '../../lib/cn'
import { download } from '../../lib/download'
import { fileName, stem } from '../../lib/exports'
import { dateTime, day, localToday } from '../../lib/format'
import { Button } from '../../components/ui/Button'
import { Card, CardHeader } from '../../components/ui/Card'
import { CodeMark } from '../../components/ui/CodeMark'
import { coded } from '../../lib/codes'
import { Field, Input } from '../../components/ui/Field'
import { FormShell } from '../../components/ui/FormShell'
import type { Issue } from '../../lib/apiError'
import { toast } from '../../components/ui/toast'
import { tr } from '../../lib/i18n'

export const scenariosQuery = { queryKey: ['peak', 'scenarios'], queryFn: api.peak.scenarios.list }

/** Garder le scénario en cours sous un nom : rien ne change dans les projets */
export function SaveScenarioDialog({ open, scenario, onClose }: { open: boolean; scenario: PeakScenario; onClose: () => void }) {
  const qc = useQueryClient()
  const [name, setName] = useState('')
  const [note, setNote] = useState('')
  const save = useMutation({
    mutationFn: () => api.peak.scenarios.save({ name: name.trim(), note: note.trim() || null, scenario }),
    onSuccess: (s) => {
      qc.setQueryData<SavedScenario[]>(scenariosQuery.queryKey, (old) => [s, ...(old ?? [])])
      toast.success(tr('Scénario « {name} » enregistré', { name: s.name }))
      setName('')
      setNote('')
      onClose()
    },
  })
  const validate = (): Issue[] => (name.trim() ? [] : [{ field: 'name', text: tr('Le nom du scénario est à renseigner') }])
  return (
    <FormShell
      variant="center"
      open={open}
      onClose={onClose}
      title={tr('Enregistrer le scénario')}
      description={tr('Pour le rouvrir ou le comparer plus tard. Les projets ne changent pas : seule la validation d’un arbitrage les modifie.')}
      validate={validate}
      onSubmit={() => save.mutateAsync()}
      submitLabel={tr('Enregistrer le scénario')}
    >
      <Field name="name" label={tr('Nom')} required>{(id, hint, invalid) => <Input id={id} aria-describedby={hint} aria-invalid={invalid} aria-required value={name} maxLength={120} onChange={(e) => setName(e.target.value)} placeholder={tr('ex. Sans le gymnase en 2027')} />}</Field>
      <Field name="note" label={tr('Note')} hint={tr('Facultatif : l’hypothèse, pour qui le rouvrira')}>
        {(id, hint, invalid) => <Input id={id} aria-describedby={hint} aria-invalid={invalid} value={note} maxLength={1000} onChange={(e) => setNote(e.target.value)} />}
      </Field>
    </FormShell>
  )
}

type Column = { key: string; label: string; view: PeakView | undefined }

const KPIS: { label: string; get: (v: PeakView) => number; fmt: (n: number) => string; bad?: boolean; good?: boolean }[] = [
  { label: tr('Projets décalés'), get: (v) => v.summary.shifted, fmt: String },
  { label: tr('Retard cumulé'), get: (v) => v.summary.delay_weeks, fmt: (n) => (n ? tr('+{n} sem.', { n }) : '0'), bad: true },
  { label: tr('Gain cumulé'), get: (v) => v.summary.gain_weeks, fmt: (n) => (n ? tr('−{n} sem.', { n }) : '0'), good: true },
  { label: tr('Conflits sur dates protégées'), get: (v) => v.summary.conflicts, fmt: String, bad: true },
  { label: tr('Non planifiables'), get: (v) => v.summary.unplannable, fmt: String, bad: true },
]

/**
 * Scénarios gardés : les rouvrir, en comparer jusqu'à trois au plan validé. Chaque scénario est
 * recalculé sur les données du jour (un projet avancé depuis change le résultat).
 */
export function PeakScenarios({ base, onOpen }: { base: PeakView; onOpen: (s: SavedScenario) => void }) {
  const qc = useQueryClient()
  // Réservés à qui simule : un responsable en lecture ne les demande pas (sinon un 403, tri du 16/12)
  const list = useQuery({ ...scenariosQuery, enabled: base.can_simulate })
  const [picked, setPicked] = useState<string[]>([])
  const remove = useMutation({
    mutationFn: (id: string) => api.peak.scenarios.remove(id),
    onSuccess: (_, id) => {
      qc.setQueryData<SavedScenario[]>(scenariosQuery.queryKey, (old) => (old ?? []).filter((s) => s.id !== id))
      setPicked((p) => p.filter((x) => x !== id))
      toast.success(tr('Scénario supprimé'))
    },
    onError: (e: Error) => toast.error(e.message),
  })
  const exportXlsx = useMutation({
    // Le serveur recalcule chaque vue avec les droits de la personne et trace l'export
    mutationFn: (ids: string[]) => api.peak.xlsx(ids),
    onSuccess: (blob) => {
      download(blob, `${fileName(stem('arbitrage'), stem('scenarios'), localToday())}.xlsx`)
      toast.success(tr('Classeur Excel prêt'))
    },
    onError: (e: Error) => toast.error(e.message),
  })
  const rows = list.data ?? []
  const chosen = picked.map((id) => rows.find((s) => s.id === id)).filter((s): s is SavedScenario => Boolean(s))
  const views = useQueries({
    queries: chosen.map((s) => ({ queryKey: ['peak', 'compare', s.id], queryFn: () => api.peak.simulate(s.scenario), staleTime: 30_000 })),
  })
  if (rows.length === 0) return null
  const columns: Column[] = [{ key: 'base', label: tr('Plan validé'), view: base }, ...chosen.map((s, i) => ({ key: s.id, label: s.name, view: views[i]?.data }))]
  const ends = (v: PeakView | undefined) => new Map((v?.projects ?? []).map((p) => [p.id, p]))
  const maps = columns.map((c) => ends(c.view))
  const differing = base.projects.filter((p) => !p.masked && maps.some((m) => (m.get(p.id)?.end ?? null) !== (p.end ?? null) || m.get(p.id)?.state !== p.state))
  const cell = (id: string, m: Map<string, PeakView['projects'][number]>) => {
    const p = m.get(id)
    if (!p) return '…'
    if (p.state === 'stopped') return tr('arrêté')
    if (p.state === 'suspended') return tr('suspendu')
    if (p.state === 'unplannable') return tr('non planifiable')
    return p.end ? day(p.end) : '—'
  }

  return (
    <Card className="overflow-hidden">
      <CardHeader
        title={tr('Scénarios enregistrés')}
        subtitle={tr('Ouvrir pour reprendre un scénario ; cocher jusqu’à trois pour les comparer au plan validé')}
        actions={
          <Button size="sm" variant="secondary" disabled={exportXlsx.isPending} onClick={() => exportXlsx.mutate(chosen.map((s) => s.id))}>
            {exportXlsx.isPending ? tr('Export…') : chosen.length ? tr('Exporter la comparaison (Excel)') : tr('Exporter le plan validé (Excel)')}
          </Button>
        }
      />
      <ul className="m-0 list-none p-0">
        {rows.map((s) => (
          <li key={s.id} className="flex flex-wrap items-center gap-x-3 gap-y-1 border-t border-line px-5 py-2">
            <label className="flex min-w-0 flex-1 items-start gap-2 max-lg:basis-full">
              <input
                type="checkbox"
                className="mt-1"
                checked={picked.includes(s.id)}
                disabled={!picked.includes(s.id) && picked.length >= 3}
                onChange={(e) => setPicked((p) => (e.target.checked ? [...p, s.id] : p.filter((x) => x !== s.id)))}
                aria-label={tr('Comparer {name}', { name: s.name })}
              />
              <span className="flex min-w-0 flex-col">
                <span className="font-medium">{s.name}</span>
                {/* rc.21 (#167) : au téléphone, la date et l'auteur passent à la ligne au lieu d'être
                    coupés ; la note, seule tronquée, se lit en entier au survol et au lecteur d'écran */}
                <span className="break-words text-[length:var(--sl-text-small)] text-muted">
                  {dateTime(s.created_at)}
                  {s.author ? ` · ${s.author}` : ''}
                </span>
                {s.note && (
                  <span className="line-clamp-3 break-words text-[length:var(--sl-text-small)] text-muted" title={s.note}>
                    {s.note}
                  </span>
                )}
              </span>
            </label>
            <Button size="sm" onClick={() => onOpen(s)}>{tr('Ouvrir')}</Button>
            {s.can_delete && (
              <Button size="sm" variant="ghost" disabled={remove.isPending} onClick={() => remove.mutate(s.id)} aria-label={tr('Supprimer {name}', { name: s.name })}>{tr('Supprimer')}</Button>
            )}
          </li>
        ))}
      </ul>
      {chosen.length > 0 && (
        <div role="region" tabIndex={0} aria-label={tr('Comparaison des scénarios, tableau défilant')} className="overflow-x-auto border-t border-line">
          <table className="w-full min-w-[560px] border-collapse text-[length:var(--sl-text-small)]">
            <caption className="sr-only">{tr('Comparaison des scénarios')}</caption>
            <thead>
              <tr>
                <th className="px-5 py-2 text-left font-normal text-muted">{tr('Comparaison')}</th>
                {columns.map((c) => (
                  <th key={c.key} className="px-3 py-2 text-right font-semibold">
                    {c.label}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {KPIS.map((k) => {
                const values = columns.map((c) => (c.view ? k.get(c.view) : null))
                const nums = values.filter((v): v is number => v !== null)
                const best = k.bad ? Math.min(...nums) : k.good ? Math.max(...nums) : null
                return (
                  <tr key={k.label} className="border-t border-line">
                    <td className="px-5 py-1.5">{k.label}</td>
                    {values.map((v, i) => (
                      <td key={columns[i].key} className={cn('px-3 py-1.5 text-right font-data', v !== null && best !== null && v === best && new Set(nums).size > 1 && 'font-semibold text-calm')}>
                        {v === null ? '…' : k.fmt(v)}
                      </td>
                    ))}
                  </tr>
                )
              })}
              {differing.length > 0 && (
                <tr className="border-t border-line-strong">
                  <td colSpan={columns.length + 1} className="px-5 pt-3 pb-1 text-[length:var(--sl-text-small)] font-semibold text-muted">{tr('Fin des projets qui changent')}</td>
                </tr>
              )}
              {differing.map((p) => (
                <tr key={p.id} className="border-t border-line">
                  <td className="max-w-64 truncate px-5 py-1.5" title={coded(p)}><CodeMark code={p.code} />{p.name}</td>
                  {maps.map((m, i) => (
                    <td key={columns[i].key} className="px-3 py-1.5 text-right font-data">
                      {cell(p.id, m)}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Card>
  )
}
