import { useQuery } from '@tanstack/react-query'
import { useEffect } from 'react'

import { api } from '../api'
import { connectorClosed, useConnectorsOpen } from '../lib/connectors'
import { tr } from '../lib/i18n'
import { CodeRefLine } from './ProjectCodeCard'

/**
 * Ce que le dépôt de code montre d'une tâche (0.3.1, E26) : sa référence à citer, puis les
 * commits, demandes de fusion et tickets qui la citent. Rien tant que le lien est coupé.
 */
export function TaskCodeRefs({ taskId }: { taskId: string }) {
  const connectors = useConnectorsOpen()
  const query = useQuery({ queryKey: ['task-code', taskId], queryFn: () => api.code.task(taskId), retry: false, enabled: connectors.open })
  const d = query.data
  const { close } = connectors
  const closed = connectorClosed(d, query.error)
  useEffect(() => {
    if (closed) close()
  }, [closed, close])
  if (!d?.enabled) return null
  return (
    <section className="flex flex-col gap-1" aria-label={tr('Dépôt de code')}>
      <h3 className="m-0 text-[length:var(--sl-panel-title)] font-semibold">{tr('Dépôt de code')}</h3>
      <p className="m-0 text-[length:var(--sl-text-small)] text-muted">{tr('Référence à citer : {ref}', { ref: d.task_ref })}</p>
      {d.refs.length > 0 && (
        <ul className="m-0 list-none p-0">
          {d.refs.map((r) => (
            <CodeRefLine key={r.id} r={r} />
          ))}
        </ul>
      )}
    </section>
  )
}
