import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'

import { api, type RelatedKind, type RelatedRef } from '../api'
import { tr } from '../lib/i18n'
import { copyLink } from '../lib/useFavorite'
import { Button } from './ui/Button'
import { Input } from './ui/Field'
import { toast } from './ui/toast'
import { CodeMark } from './ui/CodeMark'

/** Code devant le titre (1.2.0), sauf s'il y est déjà (une demande se titre « D-4 … ») */
function ownCode(x: { code?: string | null; title: string }): string | null {
  return x.code && !x.title.startsWith(x.code) ? x.code : null
}

const relatedKindLabel: Record<RelatedKind, string> = {
  task: tr('Tâche'),
  risk: tr('Risque'),
  decision: tr('Décision'),
  action: tr('Action'),
  request: tr('Demande'),
  story: tr('Story'),
}

/**
 * Liens entre objets (E32) : ce qui est « relié à » cet objet, vu des deux côtés, dans les droits
 * de la personne ; « Relier à… » cherche un autre objet par son titre. « Copier le lien » (E33)
 * donne l'adresse qui ouvre l'objet mis en évidence.
 */
export function Related({ kind, id, className }: { kind: RelatedKind; id: string; className?: string }) {
  const qc = useQueryClient()
  const key = ['relations', kind, id]
  const q = useQuery({ queryKey: key, queryFn: () => api.relations.of(kind, id) })
  const [open, setOpen] = useState(false)
  const [text, setText] = useState('')
  const found = useQuery({
    queryKey: ['relations-search', kind, id, text.trim()],
    queryFn: () => api.relations.search(text.trim(), kind, id),
    enabled: open && text.trim().length >= 2,
  })
  const done = () => {
    qc.invalidateQueries({ queryKey: ['relations'] })
  }
  const add = useMutation({
    mutationFn: (r: RelatedRef) => api.relations.add(kind, id, r.kind, r.id),
    onSuccess: () => {
      done()
      setOpen(false)
      setText('')
      toast.success(tr('Lien ajouté'))
    },
    onError: (e: Error) => toast.error(e.message),
  })
  const remove = useMutation({
    mutationFn: (linkId: string) => api.relations.remove(linkId),
    onSuccess: done,
    onError: (e: Error) => toast.error(e.message),
  })
  if (q.isError || !q.data) return null
  const linked = new Set(q.data.links.map((l) => `${l.kind}-${l.id}`))
  return (
    <section aria-label={tr('Relié à')} className={className ?? 'flex flex-col gap-2 border-b border-line px-5 py-4'}>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="font-semibold">{tr('Relié à')}</span>
        <span className="flex flex-wrap gap-1">
          <Button size="sm" variant="ghost" onClick={() => copyLink(q.data.url)}>
            {tr('Copier le lien')}
          </Button>
          {q.data.can_link && !open && (
            <Button size="sm" variant="secondary" onClick={() => setOpen(true)}>
              {tr('Relier à…')}
            </Button>
          )}
        </span>
      </div>
      {q.data.links.length === 0 && !open && <p className="m-0 text-muted">{tr('Rien de relié pour l’instant.')}</p>}
      {q.data.links.length > 0 && (
        <ul className="m-0 flex list-none flex-col p-0">
          {q.data.links.map((l) => (
            <li key={l.link_id ?? `${l.kind}-${l.id}`} className="flex items-start justify-between gap-2 py-1">
              <a href={l.url} className="min-w-0 break-words text-ink no-underline hover:underline">
                <span className="text-[length:var(--sl-text-min)] text-muted">{relatedKindLabel[l.kind]} · </span>
                <CodeMark code={ownCode(l)} className="mr-1" />
                {l.title}
                {l.project && <span className="text-muted"> · {l.project}</span>}
              </a>
              {l.can_unlink && l.link_id && (
                <Button size="sm" variant="ghost" aria-label={tr('Retirer le lien vers {title}', { title: l.title })} onClick={() => remove.mutate(l.link_id as string)}>
                  ×
                </Button>
              )}
            </li>
          ))}
        </ul>
      )}
      {open && (
        <div className="flex flex-col gap-2">
          <span className="flex flex-wrap items-center gap-2">
            <span className="min-w-48 flex-1">
              <Input autoFocus aria-label={tr('Chercher l’objet à relier')} placeholder={tr('Titre d’une tâche, d’un risque, d’une décision…')} value={text} onChange={(e) => setText(e.target.value)} />
            </span>
            <Button size="sm" variant="ghost" onClick={() => setOpen(false)}>
              {tr('Annuler')}
            </Button>
          </span>
          {text.trim().length >= 2 && found.data && found.data.length === 0 && <p className="m-0 text-muted">{tr('Aucun objet trouvé dans vos droits.')}</p>}
          {found.data && found.data.length > 0 && (
            <ul className="m-0 flex list-none flex-col p-0">
              {found.data
                .filter((r) => !linked.has(`${r.kind}-${r.id}`))
                .map((r) => (
                  <li key={`${r.kind}-${r.id}`}>
                    <button type="button" className="sl-hit w-full rounded-ui-sm bg-transparent px-2 py-1.5 text-left font-[inherit] text-ink hover:bg-sunken" onClick={() => add.mutate(r)} disabled={add.isPending}>
                      <span className="text-[length:var(--sl-text-min)] text-muted">{relatedKindLabel[r.kind]} · </span>
                      <CodeMark code={ownCode(r)} className="mr-1" />
                      {r.title}
                      {r.project && <span className="text-muted"> · {r.project}</span>}
                    </button>
                  </li>
                ))}
            </ul>
          )}
        </div>
      )}
    </section>
  )
}
