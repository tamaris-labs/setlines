import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useRef, useState, type DragEvent, type FormEvent } from 'react'

import { api, type StorageEntry, type StorageOut } from '../../api'
import { day } from '../../lib/format'
import { hashParam } from '../../lib/router'
import { fileSize } from '../../lib/thread'
import { notifyError } from '../../lib/apiError'
import { tr } from '../../lib/i18n'
import { Badge } from '../../components/ui/Badge'
import { Button, linkButton } from '../../components/ui/Button'
import { askConfirm } from '../../components/ui/confirm'
import { ActionsButton } from '../../components/ui/ContextMenu'
import { Detail } from '../../components/ui/Detail'
import { EmptyState } from '../../components/ui/EmptyState'
import { Field, Input } from '../../components/ui/Field'
import { Loading } from '../../components/ui/Skeleton'
import { toast } from '../../components/ui/toast'
import { FilesPanel } from './FilesPanel'
import { NetworkFolder } from './NetworkFolder'

/** Retour de la connexion au stockage (`?stockage=…`), dit une fois. */
function useStorageReturn() {
  useEffect(() => {
    const outcome = hashParam('stockage')
    // Relié : le dossier s'affiche, sans message de plus
    if (outcome === 'annule') toast.error(tr('Connexion au stockage annulée.'))
    else if (outcome === 'erreur') toast.error(tr('La connexion au stockage n’a pas abouti. Réessayez.'))
    else if (outcome === 'indisponible') toast.error(tr('Le stockage de l’entreprise n’est pas activé.'))
  }, [])
}

/**
 * Fichiers d'un projet (1.0.2) : ceux de Setlines (panneau habituel), ou le dossier du projet chez
 * le stockage de l'entreprise, lu et écrit au nom de la personne. Rien n'est gardé ni copié : la
 * liste est relue à chaque ouverture. Le chemin d'un partage réseau se copie en un clic ; quand
 * l'organisation l'a activé (1.0.8), il s'ouvre aussi dans le panneau, avec les droits Windows.
 */
export function StoragePanel({ projectId }: { projectId: string }) {
  const [trail, setTrail] = useState<StorageEntry[]>([])
  const item = trail.length ? trail[trail.length - 1].ref : null
  const query = useQuery({
    queryKey: ['storage', projectId, item],
    queryFn: () => api.storage.get(projectId, item),
    staleTime: 0,
    gcTime: 0,
  })
  useStorageReturn()
  const data = query.data
  if (query.isError) return <p className="m-0 px-5 py-4 text-muted">{(query.error as Error).message}</p>
  if (!data) return <Loading lines={3} className="px-5 py-4" />
  return (
    <>
      {data.mode === 'setlines' ? (
        <FilesPanel projectId={projectId} />
      ) : (
        <SourceFiles projectId={projectId} data={data} trail={trail} setTrail={setTrail} />
      )}
      {data.network && data.smb_path && <NetworkFolder projectId={projectId} root={data.smb_path.replace(/\\+$/, '').split('\\').pop() || data.smb_path} />}
      <SambaPath projectId={projectId} data={data} />
      {data.mode === 'source' && data.earlier > 0 && (
        <Detail label={tr('Documents d’avant, gardés dans Setlines ({n})', { n: data.earlier })} defaultOpen={false}>
          <FilesPanel projectId={projectId} />
        </Detail>
      )}
    </>
  )
}

function SourceFiles({
  projectId,
  data,
  trail,
  setTrail,
}: {
  projectId: string
  data: StorageOut
  trail: StorageEntry[]
  setTrail: (t: StorageEntry[]) => void
}) {
  const qc = useQueryClient()
  const input = useRef<HTMLInputElement>(null)
  const [over, setOver] = useState(false)
  const [pasted, setPasted] = useState('')
  const [naming, setNaming] = useState<string | null>(null)
  const label = data.label ?? tr('Stockage')
  // Racine du fil d'Ariane : le nom du dossier relié
  const root = data.link?.name ?? tr('Documents')
  const item = trail.length ? trail[trail.length - 1].ref : null
  const set = (x: StorageOut) => qc.setQueryData(['storage', projectId, item], x)
  const onError = (e: Error) => notifyError(e)
  const reset = (x: StorageOut) => {
    setTrail([])
    qc.setQueryData(['storage', projectId, null], x)
  }
  const link = useMutation({ mutationFn: () => api.storage.link(projectId, pasted.trim()), onSuccess: (x) => { setPasted(''); reset(x) }, onError })
  const create = useMutation({ mutationFn: () => api.storage.create(projectId), onSuccess: reset, onError })
  const unlink = useMutation({ mutationFn: () => api.storage.unlink(projectId), onSuccess: reset, onError })
  const upload = useMutation({
    mutationFn: async (files: File[]) => {
      let last: StorageOut | null = null
      for (const f of files) last = await api.storage.upload(projectId, f, item)
      return last
    },
    onSuccess: (x) => x && set(x),
    onError,
  })
  const folder = useMutation({
    mutationFn: (name: string) => api.storage.newFolder(projectId, name, item),
    onSuccess: (x) => {
      setNaming(null)
      set(x)
    },
    onError,
  })
  // Dossier partagé avec les prestataires du projet (1.0.4) : sa référence stable chez la source
  const toVendors = useMutation({
    mutationFn: ({ e, shared }: { e: StorageEntry; shared: boolean }) => api.vendorFolders.set(projectId, { source_ref: e.ref, name: e.name, shared }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['storage', projectId] }),
    onError,
  })
  const connect = (
    <a href={api.storage.connectUrl(projectId)} className={linkButton('primary', 'sm')}>{tr('Relier mon compte {label}', { label })}</a>
  )
  const note = (text: string) => <p className="m-0 px-5 py-3 text-muted">{text}</p>

  if (data.state === 'unlinked') {
    const submit = (e: FormEvent) => {
      e.preventDefault()
      if (pasted.trim()) link.mutate()
    }
    return (
      <section aria-label={tr('Documents')} className="flex flex-col gap-3 border-b border-line px-5 py-4">
        <p className="m-0 text-muted">{tr('Les fichiers de l’organisation vivent dans {label}. Aucun dossier n’est encore relié à ce projet.', { label })}</p>
        {data.can_link ? (
          <>
            <div className="flex flex-wrap items-center gap-2">
              <Button size="sm" variant="secondary" busy={create.isPending} onClick={() => create.mutate()}>{tr('Nouveau dossier')}</Button>
              {connect}
            </div>
            <form onSubmit={submit} className="flex flex-wrap items-end gap-2">
              <div className="min-w-0 flex-1">
<Field label={tr('Ou relier un dossier existant')} hint={tr('Ouvrez le dossier dans {label}, puis collez l’adresse de la page.', { label })}>
                {(id, d) => <Input id={id} aria-describedby={d} inputMode="url" autoComplete="off" value={pasted} onChange={(e) => setPasted(e.target.value)} />}
              </Field>
</div>
              <Button type="submit" size="sm" variant="secondary" disabled={!pasted.trim()} title={tr('Collez d’abord l’adresse du dossier')} busy={link.isPending}>{tr('Enregistrer')}</Button>
            </form>
          </>
        ) : (
          <p className="m-0 text-muted">{tr('Le responsable du projet le crée ou le relie.')}</p>
        )}
      </section>
    )
  }
  // Prestataire (1.0.4) : sa racine n'est pas un dossier, mais la liste de ses dossiers partagés
  if (data.state !== 'ok' || (!data.folder && !data.vendor)) {
    const who = data.link?.author ?? tr('l’auteur du lien')
    const text = {
      connect: tr('Pour voir le dossier de ce projet, reliez votre compte {label} : Setlines l’ouvre ensuite avec votre identité, et seulement ce que {label} vous permet de voir.', { label }),
      denied: tr('Vous n’avez pas accès à ce dossier ; demandez-le à {who}.', { who }),
      missing: tr('Dossier introuvable dans {label} : déplacé, supprimé, ou plus partagé avec vous.', { label }),
      unavailable: tr('{label} ne répond pas. Réessayez dans un moment.', { label }),
      unlinked: '',
      ok: '',
    }[data.state]
    return (
      <section aria-label={tr('Documents')} className="flex flex-col gap-2 border-b border-line px-5 py-4">
        <p className="m-0 text-muted">{text}</p>
        <div className="flex flex-wrap gap-2">
          {data.state === 'connect' && connect}
          {data.state === 'unavailable' && <Button size="sm" variant="secondary" onClick={() => qc.invalidateQueries({ queryKey: ['storage', projectId] })}>{tr('Réessayer')}</Button>}
          {data.state === 'missing' && trail.length > 0 && <Button size="sm" variant="ghost" onClick={() => setTrail([])}>{tr('Ouvrir le dossier')}</Button>}
          {data.state === 'missing' && data.can_link && <UnlinkButton label={label} onConfirm={() => unlink.mutate()} />}
        </div>
      </section>
    )
  }

  const pick = (list: FileList | null) => {
    const chosen = [...(list ?? [])]
    if (chosen.length) upload.mutate(chosen)
  }
  const drop = (e: DragEvent) => {
    e.preventDefault()
    setOver(false)
    if (data.can_upload) pick(e.dataTransfer.files)
  }
  const here = data.folder
  return (
    <section
      aria-label={tr('Documents')}
      className="flex flex-col border-b border-line"
      onDragOver={(e) => {
        e.preventDefault()
        if (data.can_upload) setOver(true)
      }}
      onDragLeave={() => setOver(false)}
      onDrop={drop}
    >
      <div className="flex flex-wrap items-center justify-between gap-2 px-5 py-2.5">
        <nav aria-label={tr('Dossier courant')} className="flex min-w-0 flex-wrap items-center gap-1">
          <Button size="word" variant="link" onClick={() => setTrail([])}>
            {root}
          </Button>
          {trail.map((f, i) => (
            <span key={f.ref} className="flex items-center gap-1">
              <span aria-hidden className="text-muted">›</span>
              <Button size="word" variant="link" onClick={() => setTrail(trail.slice(0, i + 1))}>{f.name}</Button>
            </span>
          ))}
        </nav>
        <div className="flex flex-wrap gap-1.5">
          {here && <a href={here.url} target="_blank" rel="noopener noreferrer" className={linkButton('ghost', 'sm')}>{tr('Ouvrir dans {label}', { label })}</a>}
          {data.can_upload && (
            <>
              {!data.vendor && <Button size="sm" variant="ghost" onClick={() => setNaming('')}>{tr('Nouveau dossier')}</Button>}
              <Button size="sm" variant="secondary" busy={upload.isPending} aria-label={tr('Ajouter un fichier')} onClick={() => input.current?.click()}>{tr('Ajouter')}</Button>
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
            </>
          )}
          {data.can_link && trail.length === 0 && <UnlinkButton label={label} onConfirm={() => unlink.mutate()} />}
        </div>
      </div>
      {naming !== null && (
        <form
          className="flex flex-wrap items-end gap-2 px-5 pb-3"
          onSubmit={(e) => {
            e.preventDefault()
            if (naming.trim()) folder.mutate(naming.trim())
          }}
        >
          <div className="min-w-0 flex-1">
<Field label={tr('Nom du dossier')}>
            {(id, d) => <Input id={id} aria-describedby={d} autoFocus maxLength={120} value={naming} onChange={(e) => setNaming(e.target.value)} />}
          </Field>
</div>
          <Button type="submit" size="sm" variant="secondary" disabled={!naming.trim()} title={tr('Donnez d’abord un nom au dossier')} busy={folder.isPending}>{tr('Créer')}</Button>
          <Button size="sm" variant="ghost" onClick={() => setNaming(null)}>{tr('Annuler')}</Button>
        </form>
      )}
      {over && (
        <div className="mx-5 mb-3 rounded-ui-sm border-2 border-dashed border-accent bg-accent-soft px-4 py-5 text-center text-accent">{tr('Déposez les fichiers dans « {v} »', { v: here?.name ?? root })}</div>
      )}
      {data.vendor && !here && data.entries.length === 0 && (
        <EmptyState size="block" className="px-5">{tr('Aucun dossier de ce projet n’est partagé avec vous pour le moment.')}</EmptyState>
      )}
      {data.entries.length === 0 && !over && here && note(data.can_upload ? tr('Dossier vide. Glissez un fichier ici : il est déposé dans {label} à votre nom.', { label }) : tr('Dossier vide.'))}
      <ul className="m-0 flex list-none flex-col p-0">
        {data.entries.map((e) => (
          <li key={e.ref || e.name} className="flex items-center gap-3 border-t border-line px-5 py-2 hover:bg-sunken/60">
            {e.folder ? (
              <Button size="word" variant="link" className="min-w-0 flex-1 justify-start truncate" onClick={() => setTrail([...trail, e])}>
                <span aria-hidden>›</span>
                {e.name}
              </Button>
            ) : (
              <a href={e.url} target="_blank" rel="noopener noreferrer" className="min-w-0 flex-1 truncate text-accent hover:underline">{e.name}</a>
            )}
            <span className="shrink-0 text-[length:var(--sl-text-small)] text-muted">
              {e.folder ? '' : fileSize(e.size)}
              {e.modified ? ` · ${day(e.modified)}` : ''}
            </span>
            {e.vendors && !data.vendor && <Badge tone="calm">{tr('Prestataires')}</Badge>}
            {e.folder && data.can_link && (
              <ActionsButton
                label={tr('Actions sur le dossier {name}', { name: e.name })}
                actions={[
                  { heading: e.name },
                  e.vendors
                    ? { label: tr('Retirer aux prestataires du projet'), onSelect: () => toVendors.mutate({ e, shared: false }) }
                    : { label: tr('Partager avec les prestataires du projet'), onSelect: () => toVendors.mutate({ e, shared: true }) },
                ]}
              />
            )}
          </li>
        ))}
      </ul>
    </section>
  )
}

function UnlinkButton({ label, onConfirm }: { label: string; onConfirm: () => void }) {
  return (
    <Button
      size="sm"
      variant="ghost"
      aria-label={tr('Délier le dossier')}
      onClick={async () => {
        const ok = await askConfirm(
          tr('Délier le dossier de ce projet ?'),
          tr('Le dossier et ses fichiers restent dans {label}, intacts. Le projet n’affiche plus leur liste.', { label }),
          tr('Délier'),
        )
        if (ok) onConfirm()
      }}
    >
      {tr('Délier')}
    </Button>
  )
}

/** Chemin d'un partage réseau : gardé sur le projet, copié en un clic (un navigateur n'ouvre pas `file://`). */
function SambaPath({ projectId, data }: { projectId: string; data: StorageOut }) {
  const qc = useQueryClient()
  const [editing, setEditing] = useState<string | null>(null)
  const save = useMutation({
    mutationFn: (path: string | null) => api.storage.setSmb(projectId, path),
    onSuccess: () => {
      setEditing(null)
      qc.invalidateQueries({ queryKey: ['storage', projectId] })
    },
    onError: (e: Error) => notifyError(e),
  })
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(data.smb_path ?? '')
      toast.success(tr('Copié'))
    } catch {
      toast.error(tr('Copie refusée par le navigateur : sélectionnez le chemin à la main'))
    }
  }
  if (editing !== null) {
    return (
      <form
        className="flex flex-wrap items-end gap-2 border-b border-line px-5 py-3"
        onSubmit={(e) => {
          e.preventDefault()
          save.mutate(editing.trim() || null)
        }}
      >
        <div className="min-w-0 flex-1">
<Field label={tr('Partage réseau du projet')} hint={tr('Par exemple \\\\serveur\\partage\\dossier')}>
          {(id, d) => <Input id={id} aria-describedby={d} autoFocus autoComplete="off" maxLength={500} value={editing} onChange={(e) => setEditing(e.target.value)} />}
        </Field>
</div>
        <Button type="submit" size="sm" variant="secondary" busy={save.isPending}>{tr('Enregistrer')}</Button>
        <Button size="sm" variant="ghost" onClick={() => setEditing(null)}>{tr('Annuler')}</Button>
      </form>
    )
  }
  if (!data.smb_path) {
    return data.can_link ? (
      <div className="border-b border-line px-5 py-2">
        <Button size="sm" variant="link" aria-label={tr('Ajouter un partage réseau')} onClick={() => setEditing('')}>{tr('Ajouter')}</Button>
      </div>
    ) : null
  }
  return (
    <div className="flex flex-wrap items-center gap-2 border-b border-line px-5 py-2.5">
      <span className="text-muted">{tr('Partage réseau')}</span>
      <code className="min-w-0 break-all">{data.smb_path}</code>
      <Button size="sm" variant="secondary" aria-label={tr('Copier le chemin')} onClick={copy}>{tr('Copier')}</Button>
      {data.can_link && <Button size="sm" variant="ghost" onClick={() => setEditing(data.smb_path ?? '')}>{tr('Modifier')}</Button>}
    </div>
  )
}
