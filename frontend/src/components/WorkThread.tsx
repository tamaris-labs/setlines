import { useQuery } from '@tanstack/react-query'

import { api, type ThreadNode } from '../api'
import { cn } from '../lib/cn'
import { tr } from '../lib/i18n'
import { CodeMark } from './ui/CodeMark'

const kindLabel: Record<ThreadNode['kind'], string> = {
  request: tr('Demande'),
  project: tr('Projet'),
  phase: tr('Phase'),
  task: tr('Vous êtes ici'),
  milestone: tr('Jalon suivant'),
  story: tr('Story liée'),
  action: tr('Action d’origine'),
  decision: tr('Décision du projet'),
}

/**
 * Fil du travail (espace continu, étape 1) : ce qui entoure la tâche, dans vos droits.
 * Trait plein : lien posé par quelqu'un ; pointillé : déduit du planning ; une absence est dite.
 */
export function WorkThread({ taskId }: { taskId: string }) {
  const q = useQuery({ queryKey: ['thread', taskId], queryFn: () => api.thread.task(taskId) })
  if (q.isPending) return <p className="m-0 px-5 py-3 text-muted">{tr('Chargement du fil…')}</p>
  if (q.isError || !q.data) return null
  return (
    <section aria-label={tr('Fil du travail')} className="flex flex-col gap-2 border-b border-line px-5 py-4">
      <div className="flex items-baseline justify-between gap-3">
        <span className="font-semibold">{tr('Fil du travail')}</span>
        <span className="text-[length:var(--sl-text-min)] text-muted">{tr('— posé · ┄ déduit du planning')}</span>
      </div>
      <p className="m-0 text-[length:var(--sl-text-min)] text-muted">{tr('Ce qui entoure la tâche : d’où elle vient, ce qui en dépend, ce qui s’y rattache, dans vos droits.')}</p>
      <ol className="m-0 flex list-none flex-col p-0">
        {q.data.nodes.map((n) => (
          <li
            key={`${n.kind}-${n.id}`}
            className={cn(
              'grid grid-cols-[14px_minmax(0,1fr)_auto] items-start gap-2.5 py-1.5',
              n.relation === 'here' && '-mx-2 rounded-ui-sm bg-accent-soft px-2',
            )}
          >
            <span
              aria-hidden="true"
              className={
                n.relation === 'here'
                  ? 'mx-auto mt-1.5 h-2.5 w-2.5 rounded-full bg-accent'
                  : cn('mt-1 ml-1.5 h-full min-h-6 border-l-2', n.relation === 'computed' ? 'border-dashed border-swell/60' : 'border-accent/30')
              }
            />
            <span className="flex min-w-0 flex-col">
              <span className={cn('text-[length:var(--sl-text-min)] tracking-[0.08em] uppercase', n.relation === 'here' ? 'text-accent' : 'text-muted')}>
                {kindLabel[n.kind]}
                {n.relation === 'computed' && <span className="sr-only">{tr('(déduit du planning)')}</span>}
              </span>
              <span className={cn('min-w-0 break-words', n.relation === 'here' && 'font-semibold')}>
                <CodeMark code={n.code} />
                {n.title}
                {n.detail && <span className={cn('text-muted', n.late && 'text-rough')}> · {n.detail}</span>}
              </span>
            </span>
            {n.link && n.relation !== 'here' ? (
              <a href={n.link} className="sl-link text-[length:var(--sl-text-small)]">{tr('Ouvrir')}</a>
            ) : (
              <span />
            )}
          </li>
        ))}
        {q.data.absent.map((text) => (
          <li key={text} className="grid grid-cols-[14px_minmax(0,1fr)] gap-2.5 py-1 text-[length:var(--sl-text-small)] text-muted">
            <span aria-hidden="true" className="ml-1.5 border-l-2 border-dotted border-line-strong" />
            {text}
          </li>
        ))}
      </ol>
    </section>
  )
}
