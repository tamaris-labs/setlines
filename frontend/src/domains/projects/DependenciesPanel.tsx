import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'

import { api, type LinkedProject, type Project } from '../../api'
import { day } from '../../lib/format'
import { projectPath } from '../../lib/router'
import { Button } from '../../components/ui/Button'
import { Card } from '../../components/ui/Card'
import { Input, Select } from '../../components/ui/Field'
import { askConfirm } from '../../components/ui/confirm'
import { notifyWithUndo, toast } from '../../components/ui/toast'
import { tr } from '../../lib/i18n'
import { CodeMark } from '../../components/ui/CodeMark'

function flat(rows: Project[]): Project[] {
  return rows.flatMap((p) => [p, ...flat(p.children ?? [])])
}

function Row({ link, onRemove, busy }: { link: LinkedProject; onRemove?: () => void; busy?: boolean }) {
  return (
    <li className="flex items-center justify-between gap-3 border-t border-line px-5 py-2 first:border-t-0">
      <span className="flex min-w-0 flex-col">
        {link.project_id ? (
          <a href={projectPath(link.project_id)} className="truncate font-medium text-ink">
            <CodeMark code={link.code} />{link.name}
          </a>
        ) : (
          <span className="text-muted">{link.name}</span>
        )}
        <span className="text-[length:var(--sl-text-small)] text-muted">
          {link.end_date ? tr('fin prévue {day}', { day: day(link.end_date) }) : link.project_id ? tr('sans date de fin') : tr('dates non visibles')}
          {link.note ? ` · ${link.note}` : ''}
        </span>
      </span>
      {onRemove && (
        <Button size="sm" variant="ghost" disabled={busy} onClick={onRemove} aria-label={tr('Ne plus attendre {name}', { name: link.name })}>{tr('Retirer')}</Button>
      )}
    </li>
  )
}

/**
 * Dépendances entre projets (fin → début) : ce que ce projet attend, et qui l'attend. Peak ·
 * Arbitrage place un projet non démarré après la fin de ceux qu'il attend.
 */
export function DependenciesPanel({ projectId }: { projectId: string }) {
  const qc = useQueryClient()
  const q = useQuery({ queryKey: ['dependencies', projectId], queryFn: () => api.dependencies.get(projectId) })
  const [adding, setAdding] = useState(false)
  const projects = useQuery({ queryKey: ['projects'], queryFn: api.projects, enabled: adding })
  const [choice, setChoice] = useState('')
  const [note, setNote] = useState('')
  const done = (data: Awaited<ReturnType<typeof api.dependencies.get>>, message: string) => {
    qc.setQueryData(['dependencies', projectId], data)
    qc.invalidateQueries({ queryKey: ['peak'] })
    qc.invalidateQueries({ queryKey: ['project', projectId] })
    toast.success(message)
  }
  const add = useMutation({
    mutationFn: () => api.dependencies.add(projectId, choice, note.trim() || null),
    onSuccess: (data) => {
      done(data, tr('Dépendance enregistrée : l’arbitrage en tient compte'))
      setAdding(false)
      setChoice('')
      setNote('')
    },
    onError: (e: Error) => toast.error(e.message),
  })
  const restore = useMutation({
    mutationFn: (link: LinkedProject) => api.dependencies.add(projectId, link.project_id!, link.note),
    onSuccess: (data) => done(data, tr('Dépendance remise')),
    onError: (e: Error) => toast.error(e.message),
  })
  const remove = useMutation({
    mutationFn: (link: LinkedProject) => api.dependencies.remove(projectId, link.id),
    onSuccess: (data, link) => {
      qc.setQueryData(['dependencies', projectId], data)
      qc.invalidateQueries({ queryKey: ['peak'] })
      qc.invalidateQueries({ queryKey: ['project', projectId] })
      if (link.project_id) notifyWithUndo(tr('Dépendance retirée'), () => restore.mutate(link))
      else toast.success(tr('Dépendance retirée'))
    },
    onError: (e: Error) => toast.error(e.message),
  })
  /** Retirer une dépendance (B-39) : la confirmation nomme le projet attendu et l'effet sur l'arbitrage */
  const askRemove = async (link: LinkedProject) => {
    const ok = await askConfirm(
      tr('Ne plus attendre « {name} » ?', { name: link.name }),
      tr('L’arbitrage pourra placer ce projet avant la fin de « {name} ». Vous pourrez annuler juste après.', { name: link.name }),
      tr('Retirer'),
    )
    if (ok) remove.mutate(link)
  }
  const d = q.data
  if (!d) return null
  if (!d.can_edit && d.waits_for.length === 0 && d.blocks.length === 0) return null
  const taken = new Set([projectId, ...d.waits_for.map((w) => w.project_id)])
  const options = flat(projects.data ?? []).filter((p) => !taken.has(p.id))

  // Revue du design (0.1.18, règle 7) : sans dépendance, le bloc tient en une ligne
  if (d.waits_for.length === 0 && d.blocks.length === 0 && !adding)
    return (
      <Card className="flex flex-col">
        <div className="flex flex-wrap items-center justify-between gap-3 px-5 py-2">
        <h2 className="m-0 text-[length:var(--sl-panel-title)] font-display-style">{tr('Dépendances')}</h2>
        <span className="flex items-center gap-3 text-muted">
          {tr('Aucune')}
          <Button size="sm" variant="ghost" onClick={() => setAdding(true)}>{tr('Ajouter')}</Button>
        </span>
        </div>
      </Card>
    )

  return (
    <Card className="flex flex-col">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line px-5 py-3">
        <h2 className="m-0 text-[length:var(--sl-panel-title)] font-display-style">{tr('Dépendances')}</h2>
        {d.can_edit && !adding && (
          <Button size="sm" variant="ghost" onClick={() => setAdding(true)}>{tr('Ajouter')}</Button>
        )}
      </div>
      <div className="flex flex-col gap-1 py-2">
        <p className="m-0 px-5 pt-1 text-[length:var(--sl-text-small)] font-semibold text-muted">{tr('Attend la fin de')}</p>
        {d.waits_for.length === 0 ? (
          <p className="m-0 px-5 pb-2 text-muted">{tr('Aucun projet.')}</p>
        ) : (
          <ul className="m-0 list-none p-0">
            {d.waits_for.map((w) => (
              <Row key={w.id} link={w} busy={remove.isPending} onRemove={d.can_edit ? () => void askRemove(w) : undefined} />
            ))}
          </ul>
        )}
        {d.blocks.length > 0 && (
          <>
            <p className="m-0 px-5 pt-2 text-[length:var(--sl-text-small)] font-semibold text-muted">{tr('Attendu par')}</p>
            <ul className="m-0 list-none p-0">
              {d.blocks.map((b) => (
                <Row key={b.id} link={b} />
              ))}
            </ul>
          </>
        )}
      </div>
      {adding && (
        <form
          className="flex flex-col gap-2 border-t border-line px-5 py-3"
          onSubmit={(e) => {
            e.preventDefault()
            if (choice) add.mutate()
          }}
        >
          <label className="flex flex-col gap-1 text-[length:var(--sl-text-small)] text-muted">{tr('Ce projet ne démarre qu’après la fin de')}<Select value={choice} onChange={(e) => setChoice(e.target.value)} aria-label={tr('Projet attendu')}>
              <option value="">{projects.isPending ? tr('Chargement…') : tr('Choisir un projet')}</option>
              {options.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                </option>
              ))}
            </Select>
          </label>
          <label className="flex flex-col gap-1 text-[length:var(--sl-text-small)] text-muted">{tr('Motif (facultatif)')}<Input value={note} maxLength={200} onChange={(e) => setNote(e.target.value)} placeholder={tr('mêmes équipes, prérequis technique…')} />
          </label>
          <div className="flex justify-end gap-2">
            <Button variant="ghost" onClick={() => setAdding(false)}>{tr('Annuler')}</Button>
            <Button type="submit" variant="primary" disabled={!choice || add.isPending}>{tr('Enregistrer la dépendance')}</Button>
          </div>
        </form>
      )}
    </Card>
  )
}
