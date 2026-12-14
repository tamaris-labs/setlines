import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useRef, useState } from 'react'

import { api, type NetworkOut } from '../../api'
import { ApiError } from '../../api/client'
import { notifyError } from '../../lib/apiError'
import { day } from '../../lib/format'
import { tr } from '../../lib/i18n'
import { fileSize } from '../../lib/thread'
import { Button } from '../../components/ui/Button'
import { Loading } from '../../components/ui/Skeleton'

/** Ce que la personne peut faire quand le dossier ne s'ouvre pas : le chemin reste à copier dessous */
function fallback(error: unknown): string {
  const code = error instanceof ApiError ? error.code : null
  if (code === 'network_folder.negotiate' || code === 'network_folder.ntlm')
    return tr('Ce navigateur n’a pas présenté votre identité Windows : ouvrez Setlines depuis un poste du domaine, ou copiez le chemin ci-dessous.')
  if (code === 'network_folder.denied') return tr('Windows ne vous donne pas accès à ce dossier.')
  if (code === 'network_folder.other_person') return tr('La session Windows de ce poste n’est pas la vôtre : le dossier ne s’ouvre qu’avec votre identité.')
  return (error as Error | null)?.message || tr('Dossier réseau injoignable.')
}

/**
 * Dossier réseau du projet ouvert au nom de la personne (1.0.8) : Windows applique ses propres
 * droits, Setlines n'en a aucun. Rien n'est gardé : la liste est relue à chaque ouverture. Quand le
 * poste ou le navigateur ne présente pas d'identité Windows, le chemin à copier reste la voie.
 */
export function NetworkFolder({ projectId, root }: { projectId: string; root: string }) {
  const qc = useQueryClient()
  const input = useRef<HTMLInputElement>(null)
  const [path, setPath] = useState<string[]>([])
  const key = ['network', projectId, path.join('/')]
  const query = useQuery({ queryKey: key, queryFn: () => api.network.list(projectId, path), staleTime: 0, gcTime: 0, retry: false })
  const upload = useMutation({
    mutationFn: async (files: File[]) => {
      let last: NetworkOut | null = null
      for (const f of files) last = await api.network.upload(projectId, f, path)
      return last
    },
    onSuccess: (x) => x && qc.setQueryData(key, x),
    onError: (e: Error) => notifyError(e),
  })
  const data = query.data
  const trail = (
    <nav aria-label={tr('Dossier réseau courant')} className="flex min-w-0 flex-wrap items-center gap-1">
      <Button size="word" variant="link" onClick={() => setPath([])}>{root}</Button>
      {path.map((name, i) => (
        <span key={path.slice(0, i + 1).join('/')} className="flex items-center gap-1">
          <span aria-hidden className="text-muted">›</span>
          <Button size="word" variant="link" onClick={() => setPath(path.slice(0, i + 1))}>{name}</Button>
        </span>
      ))}
    </nav>
  )
  if (query.isError)
    return (
      <section aria-label={tr('Dossier réseau')} className="flex flex-col gap-2 border-b border-line px-5 py-4">
        {path.length > 0 && trail}
        <p className="m-0 text-muted">{fallback(query.error)}</p>
        <div className="flex flex-wrap gap-2">
          <Button size="sm" variant="secondary" onClick={() => query.refetch()}>{tr('Réessayer')}</Button>
          {path.length > 0 && <Button size="sm" variant="ghost" onClick={() => setPath([])}>{tr('Ouvrir le dossier')}</Button>}
        </div>
      </section>
    )
  if (!data) return <Loading lines={3} className="px-5 py-4" />
  const pick = (list: FileList | null) => {
    const chosen = [...(list ?? [])]
    if (chosen.length) upload.mutate(chosen)
  }
  return (
    <section aria-label={tr('Dossier réseau')} className="flex flex-col border-b border-line">
      <div className="flex flex-wrap items-center justify-between gap-2 px-5 py-2.5">
        {trail}
        {data.can_upload && (
          <div className="flex flex-wrap gap-1.5">
            <Button size="sm" variant="secondary" busy={upload.isPending} aria-label={tr('Ajouter un fichier au dossier réseau')} onClick={() => input.current?.click()}>{tr('Ajouter')}</Button>
            <input
              ref={input}
              type="file"
              multiple
              className="sr-only"
              aria-label={tr('Fichiers à déposer')}
              onChange={(e) => {
                pick(e.target.files)
                e.target.value = ''
              }}
            />
          </div>
        )}
      </div>
      {data.entries.length === 0 && <p className="m-0 px-5 py-3 text-muted">{tr('Dossier vide.')}</p>}
      <ul className="m-0 flex list-none flex-col p-0">
        {data.entries.map((e) => (
          <li key={e.name} className="flex items-center gap-3 border-t border-line px-5 py-2 hover:bg-sunken/60">
            {e.folder ? (
              <Button size="word" variant="link" className="min-w-0 flex-1 justify-start truncate" onClick={() => setPath([...path, e.name])}>
                <span aria-hidden>›</span>
                {e.name}
              </Button>
            ) : (
              <a href={api.network.fileUrl(projectId, [...path, e.name])} download={e.name} className="min-w-0 flex-1 truncate text-accent hover:underline">{e.name}</a>
            )}
            <span className="shrink-0 text-[length:var(--sl-text-small)] text-muted">
              {e.folder ? '' : fileSize(e.size)}
              {e.modified ? ` · ${day(e.modified)}` : ''}
            </span>
          </li>
        ))}
      </ul>
    </section>
  )
}
