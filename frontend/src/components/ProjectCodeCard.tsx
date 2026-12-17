import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect } from 'react'

import { api, type CodeRef, type ProjectCode } from '../api'
import { connectorClosed, useConnectorsOpen } from '../lib/connectors'
import { dateTime } from '../lib/format'
import { tr } from '../lib/i18n'
import { Badge } from './ui/Badge'
import { Button } from './ui/Button'
import { Card, CardHeader } from './ui/Card'
import { askConfirm } from './ui/confirm'
import { Select } from './ui/Field'
import { toast } from './ui/toast'
import { NewTabHint } from './ui/NewTabHint'

const kindLabel: Record<CodeRef['kind'], string> = { commit: tr('Commit'), merge_request: tr('Demande de fusion'), issue: tr('Ticket') }
const stateLabel: Record<string, string> = { open: tr('ouvert'), merged: tr('fusionné'), closed: tr('fermé') }

/** Une référence du dépôt, avec son lien (ouvert dans un nouvel onglet, sans transmettre l'origine). */
export function CodeRefLine({ r, withTask = false }: { r: CodeRef; withTask?: boolean }) {
  return (
    <li className="flex flex-wrap items-center gap-2 border-b border-line px-5 py-2 last:border-b-0">
      <Badge>{kindLabel[r.kind]}</Badge>
      <a href={r.url} target="_blank" rel="noopener noreferrer" className="min-w-0 flex-1 truncate text-accent hover:underline">
        {r.external_id} · {r.title}
        <NewTabHint />
      </a>
      {r.state && <Badge tone={r.state === 'merged' ? 'calm' : 'neutral'}>{stateLabel[r.state] ?? r.state}</Badge>}
      {withTask && <span className="text-[length:var(--sl-text-small)] text-muted">{r.task_name} ({r.task_ref})</span>}
      {r.occurred_at && <span className="text-[length:var(--sl-text-small)] text-muted">{dateTime(r.occurred_at)}</span>}
    </li>
  )
}

/**
 * Dépôt de code d'un projet (0.3.1, E26) : le responsable relie le projet à un dépôt déclaré par
 * l'administration et relit le dépôt ; tout lecteur du projet voit ce qui cite ses tâches.
 * Rien ne s'affiche tant que le lien avec le dépôt de code est coupé.
 */
export function ProjectCodeCard({ projectId }: { projectId: string }) {
  const qc = useQueryClient()
  const key = ['project-code', projectId]
  // Une seule réponse pour la session : lien coupé ou fonction absente (404), la fiche ne le redemande plus
  const connectors = useConnectorsOpen()
  const query = useQuery({ queryKey: key, queryFn: () => api.code.project(projectId), retry: false, enabled: connectors.open })
  const { close } = connectors
  const closed = connectorClosed(query.data, query.error)
  useEffect(() => {
    if (closed) close()
  }, [closed, close])
  const done = (d: ProjectCode) => {
    qc.setQueryData(key, d)
    void qc.invalidateQueries({ queryKey: ['task-code'] })
  }
  const onError = (e: Error) => toast.error(e.message)
  const link = useMutation({ mutationFn: (repoId: string | null) => api.code.link(projectId, repoId), onSuccess: done, onError })
  const sync = useMutation({
    mutationFn: () => api.code.sync(projectId),
    onSuccess: (d) => {
      done(d)
      if (d.repo?.last_error) toast.error(d.repo.last_error)
      else toast.success(tr('Dépôt relu'))
    },
    onError,
  })
  const d = query.data
  if (!d?.enabled) return null
  if (!d.repo && !d.can_edit) return null
  return (
    <Card>
      <CardHeader
        title={tr('Dépôt de code')}
        subtitle={tr('Commits, demandes de fusion et tickets qui citent une tâche par sa référence.')}
        actions={
          d.repo && d.can_edit ? (
            <span className="flex gap-2">
              <Button size="sm" variant="secondary" disabled={sync.isPending} onClick={() => sync.mutate()}>{tr('Relire le dépôt')}</Button>
              <Button size="sm" variant="ghost" onClick={async () => (await askConfirm(tr('Délier le dépôt ?'), tr('Les références relevées dans le dépôt ne s’affichent plus ; elles reviennent si vous le reliez de nouveau.'), tr('Délier'))) && link.mutate(null)}>{tr('Délier')}</Button>
            </span>
          ) : undefined
        }
      />
      {!d.repo ? (
        <div className="flex flex-wrap items-center gap-2 px-5 py-4">
          {d.choices.length === 0 ? (
            <span className="text-muted">{tr('Aucun dépôt déclaré : l’administration en déclare un dans Réglages.')}</span>
          ) : (
            <Select aria-label={tr('Relier à un dépôt')} value="" onChange={(e) => e.target.value && link.mutate(e.target.value)} className="w-auto">
              <option value="">{tr('Relier à un dépôt…')}</option>
              {d.choices.map((c) => (
                <option key={c.id} value={c.id}>{c.name}</option>
              ))}
            </Select>
          )}
        </div>
      ) : (
        <>
          <p className="m-0 border-b border-line px-5 py-2.5 text-[length:var(--sl-text-small)] text-muted">
            {d.repo.name}
            {d.repo.last_sync_at && ` · ${tr('lu le {dateTime}', { dateTime: dateTime(d.repo.last_sync_at) })}`}
            {d.repo.last_error && <Badge tone="rough" className="ml-2">{d.repo.last_error}</Badge>}
          </p>
          {d.refs.length === 0 ? (
            <p className="m-0 px-5 py-4 text-muted">{tr('Rien ne cite encore une tâche de ce projet. Citez son code (T-45, par exemple) dans un message de commit ou le titre d’une demande de fusion.')}</p>
          ) : (
            <ul className="m-0 list-none p-0">
              {d.refs.map((r) => (
                <CodeRefLine key={r.id} r={r} withTask />
              ))}
            </ul>
          )}
        </>
      )}
    </Card>
  )
}
