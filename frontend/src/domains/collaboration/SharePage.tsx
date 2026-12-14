import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useRef, useState, type DragEvent } from 'react'

import { api, ApiError } from '../../api'
import { Logo } from '../../components/Logo'
import { Button } from '../../components/ui/Button'
import { Card } from '../../components/ui/Card'
import { Input } from '../../components/ui/Field'
import { toast } from '../../components/ui/toast'
import { dateTime, day } from '../../lib/format'
import { breadcrumb, childrenOf } from '../../lib/files'
import { fileSize } from '../../lib/thread'
import { tr } from '../../lib/i18n'
import { DocumentLink } from '../../components/DocumentLink'

/**
 * Dossier partagé avec une personne extérieure, sans compte : le lien seul ne suffit pas, un
 * code envoyé à l'adresse du partage confirme qu'il s'agit bien d'elle.
 */
export function SharePage({ token }: { token: string }) {
  const info = useQuery({ queryKey: ['share', token], queryFn: () => api.publicShare.info(token), retry: false })
  const files = useQuery({ queryKey: ['share-files', token], queryFn: () => api.publicShare.files(token), retry: false })
  const opened = files.isSuccess
  const needsCode = files.isError && files.error instanceof ApiError && files.error.status === 401

  return (
    <main className="mx-auto flex min-h-screen max-w-3xl flex-col gap-6 px-4 py-10 lg:py-14">
      <header className="flex items-center gap-2.5 text-brand">
        <Logo size={24} />
        <span className="text-[length:var(--sl-card-title)] font-semibold tracking-tight text-ink">{tr('setlines')}</span>
      </header>
      {info.isPending && <p className="m-0 text-muted">{tr('Chargement…')}</p>}
      {info.isError && (
        <Card className="flex flex-col gap-2 p-6">
          <h1 className="m-0 text-[length:var(--sl-card-title)] font-display-style">{tr('Ce partage n’est plus disponible')}</h1>
          <p className="m-0 text-muted">{tr('Le lien a expiré ou a été révoqué. Demandez un nouveau lien à la personne qui vous l’a envoyé.')}</p>
        </Card>
      )}
      {info.data && (
        <>
          <div className="flex flex-col gap-1">
            <h1 className="m-0 text-[length:var(--sl-page-title)] leading-tight font-display-style">{info.data.folder}</h1>
            <p className="m-0 text-muted">{tr('Projet « {project} » · accès jusqu’au {day}', { project: info.data.project, day: day(info.data.expires_at, false) })}</p>
          </div>
          {needsCode && <CodeStep token={token} email={info.data.email} />}
          {opened && <Browser token={token} />}
        </>
      )}
    </main>
  )
}

function CodeStep({ token, email }: { token: string; email: string }) {
  const qc = useQueryClient()
  const [sent, setSent] = useState(false)
  const [code, setCode] = useState('')
  const ask = useMutation({
    mutationFn: () => api.publicShare.sendCode(token),
    onSuccess: (r) => {
      setSent(true)
      // Sans serveur de courriel (démonstration), le code est affiché pour pouvoir avancer
      if (r.code) setCode(r.code)
    },
    onError: (e: Error) => toast.error(e.message),
  })
  const verify = useMutation({
    mutationFn: () => api.publicShare.verify(token, code),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['share-files', token] }),
    onError: (e: Error) => toast.error(e instanceof ApiError && e.status === 401 ? tr('Code incorrect ou expiré') : e.message),
  })
  return (
    <Card className="flex flex-col gap-4 p-6">
      <div className="flex flex-col gap-1">
        <h2 className="m-0 text-[length:var(--sl-panel-title)] font-semibold">{tr('Confirmez que c’est bien vous')}</h2>
        <p className="m-0 text-muted">{tr('Ce dossier a été partagé avec {email}. Un code à six chiffres va être envoyé à cette adresse.', { email })}</p>
      </div>
      {!sent ? (
        <Button className="self-start" disabled={ask.isPending} onClick={() => ask.mutate()}>
          {ask.isPending ? tr('Envoi…') : tr('Recevoir le code')}
        </Button>
      ) : (
        <form
          className="flex flex-wrap items-end gap-2"
          onSubmit={(e) => {
            e.preventDefault()
            if (code.length === 6) verify.mutate()
          }}
        >
          <label className="flex flex-col gap-1">
            <span className="text-[length:var(--sl-text-small)] text-muted">{tr('Code reçu')}</span>
            <Input
              autoFocus
              inputMode="numeric"
              autoComplete="one-time-code"
              maxLength={6}
              value={code}
              onChange={(e) => setCode(e.target.value.replace(/\D/g, ''))}
              className="w-36 text-center font-mono text-[length:var(--sl-panel-title)] tracking-[0.3em]"
            />
          </label>
          <Button type="submit" disabled={code.length !== 6 || verify.isPending}>{tr('Ouvrir le dossier')}</Button>
          <Button type="button" variant="ghost" disabled={ask.isPending} onClick={() => ask.mutate()}>{tr('Renvoyer un code')}</Button>
        </form>
      )}
    </Card>
  )
}

function Browser({ token }: { token: string }) {
  const qc = useQueryClient()
  const query = useQuery({ queryKey: ['share-files', token], queryFn: () => api.publicShare.files(token) })
  const [folder, setFolder] = useState<string | null>(null)
  const [over, setOver] = useState(false)
  const input = useRef<HTMLInputElement>(null)
  const data = query.data
  const current = folder ?? data?.root ?? null
  const upload = useMutation({
    mutationFn: async (list: File[]) => {
      for (const f of list) await api.publicShare.upload(token, f, current)
      return list.length
    },
    onSuccess: (n) => {
      qc.invalidateQueries({ queryKey: ['share-files', token] })
      toast.success(n > 1 ? tr('{n} fichiers déposés', { n }) : tr('Fichier déposé'))
    },
    onError: (e: Error) => toast.error(e.message),
  })
  if (!data) return null
  const trail = breadcrumb(data.folders, current)
  const subfolders = childrenOf(data.folders, current)
  const files = data.files.filter((f) => f.folder_id === current)
  const pick = (list: FileList | null) => {
    const chosen = [...(list ?? [])]
    if (chosen.length) upload.mutate(chosen)
  }
  const drop = (e: DragEvent) => {
    e.preventDefault()
    setOver(false)
    if (data.can_upload) pick(e.dataTransfer.files)
  }
  return (
    <Card
      className="flex flex-col"
      onDragOver={(e: DragEvent) => {
        e.preventDefault()
        if (data.can_upload) setOver(true)
      }}
      onDragLeave={() => setOver(false)}
      onDrop={drop}
    >
      <div className="flex flex-wrap items-center justify-between gap-2 px-5 py-3">
        <nav aria-label={tr('Dossier courant')} className="flex flex-wrap items-center gap-1">
          {trail.map((f, i) => (
            <span key={f.id} className="flex items-center gap-1">
              {i > 0 && (
                <span aria-hidden className="text-muted">
                  ›
                </span>
              )}
              <button type="button" className={f.id === current ? 'px-1 font-semibold' : 'px-1 text-accent'} onClick={() => setFolder(f.id)}>
                {f.name}
              </button>
            </span>
          ))}
        </nav>
        {data.can_upload && (
          <>
            <Button size="sm" variant="secondary" disabled={upload.isPending} onClick={() => input.current?.click()}>
              {upload.isPending ? tr('Envoi…') : tr('Déposer un fichier')}
            </Button>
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
      </div>
      {over && <div className="mx-5 mb-3 rounded-ui-sm border-2 border-dashed border-accent bg-accent-soft px-4 py-5 text-center text-accent">{tr('Déposez les fichiers ici')}</div>}
      <ul className="m-0 flex list-none flex-col p-0">
        {subfolders.map((f) => (
          <li key={f.id} className="border-t border-line px-5 py-2.5">
            <button type="button" className="font-medium" onClick={() => setFolder(f.id)}>
              {f.name}
            </button>
          </li>
        ))}
        {files.map((a) => (
          <li key={a.id} className="flex flex-wrap items-center gap-x-3 gap-y-0.5 border-t border-line px-5 py-2.5">
            <DocumentLink url={a.url} filename={a.filename} className="min-w-0 flex-1 truncate font-medium">
              {a.filename}
            </DocumentLink>
            <span className="text-[length:var(--sl-text-small)] text-muted">
              {fileSize(a.size)} · {dateTime(a.created_at)}
            </span>
          </li>
        ))}
        {subfolders.length === 0 && files.length === 0 && (
          <li className="border-t border-line px-5 py-4 text-muted">{data.can_upload ? tr('Dossier vide. Glissez un fichier ici pour le déposer.') : tr('Dossier vide.')}</li>
        )}
      </ul>
      <p className="m-0 border-t border-line px-5 py-3 text-[length:var(--sl-text-small)] text-muted">{tr('Chaque ouverture, téléchargement et dépôt est enregistré et visible par l’équipe qui partage ce dossier.')}</p>
    </Card>
  )
}
