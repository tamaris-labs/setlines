import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useState, type FormEvent } from 'react'

import { api, type SourceInput, type SourceOut, type StorageKind } from '../../api'
import { notifyError } from '../../lib/apiError'
import { tr } from '../../lib/i18n'
import { Badge } from '../../components/ui/Badge'
import { Button } from '../../components/ui/Button'
import { Card, CardHeader } from '../../components/ui/Card'
import { Checkbox, Field, Input, RadioGroup } from '../../components/ui/Field'
import { toast } from '../../components/ui/toast'
import { ProMark, ProNote } from '../../components/ui/ProMark'

const empty: SourceInput = { kind: 'nextcloud', base_url: '', directory: null, client_id: '', client_secret: null, enabled: false }
const DRIVE = 'https://drive.google.com'
/** Stockages de la version Pro : marqués « Pro » dans la liste (1.1.1) */
const PRO_KINDS: StorageKind[] = ['graph', 'google']
const NAMES: Record<StorageKind, string> = { nextcloud: 'Nextcloud', owncloud: 'ownCloud', webdav: 'WebDAV', graph: 'Microsoft 365', google: 'Google Drive' }

/** Ce que l'administration fait chez la source, selon la source choisie */
function howTo(kind: StorageKind): string {
  if (kind === 'graph') return tr('Dans Entra ID, inscrivez une application dédiée à Setlines avec l’adresse de retour ci-dessous et les autorisations déléguées Files.ReadWrite.All, User.Read et offline_access, puis reportez l’annuaire, l’identifiant et le secret. Chacun relie ensuite son compte dans Mes sessions ou depuis un projet. Les fichiers déjà dans Setlines restent lisibles.')
  if (kind === 'google') return tr('Dans la console Google Cloud de l’organisation, créez un client OAuth de type application Web, réservé aux comptes internes, avec l’adresse de retour ci-dessous et l’accès à l’API Google Drive, puis reportez le domaine Google Workspace, l’identifiant et le secret. Chacun relie ensuite son compte dans Mes sessions ou depuis un projet. Les fichiers déjà dans Setlines restent lisibles.')
  if (kind === 'owncloud') return tr('Dans ownCloud, Paramètres › Administration › Sécurité, ajoutez un client OAuth 2.0 avec l’adresse de retour ci-dessous, puis reportez son identifiant et son secret. Chacun relie ensuite son compte dans Mes sessions ou depuis un projet. Les fichiers déjà dans Setlines restent lisibles.')
  if (kind === 'webdav') return tr('Indiquez l’adresse WebDAV du dossier commun, en https. Chacun y entre ensuite son identifiant et un mot de passe d’application dans Mes sessions : Setlines n’a aucun compte qui voit tout. Les fichiers déjà dans Setlines restent lisibles.')
  return tr('Dans Nextcloud, Administration › Sécurité, ajoutez un client OAuth 2.0 avec l’adresse de retour ci-dessous, puis reportez son identifiant et son secret. Chacun relie ensuite son compte dans Mes sessions ou depuis un projet. Les fichiers déjà dans Setlines restent lisibles.')
}

/**
 * Où vivent les fichiers des projets (administration, 1.0.2) : Setlines, ou le Nextcloud de
 * l'organisation ; SharePoint et OneDrive (Microsoft 365) en Pro depuis la 1.0.3 ; ownCloud et
 * serveur WebDAV depuis la 1.0.7. Chaque personne y relie son propre compte ; Setlines n'a aucun compte qui voit
 * tout. Revenir à Setlines n'efface rien.
 */
export function StorageSettingsPanel() {
  const qc = useQueryClient()
  const query = useQuery({ queryKey: ['storage-admin'], queryFn: api.storage.admin })
  const [form, setForm] = useState<SourceInput>(empty)
  const [root, setRoot] = useState('')
  useEffect(() => {
    const s = query.data
    if (s?.configured) setForm({ kind: s.kind ?? 'nextcloud', base_url: s.base_url ?? '', directory: s.directory, client_id: s.client_id ?? '', client_secret: null, enabled: s.enabled })
  }, [query.data])
  const onError = (e: Error) => notifyError(e)
  const done = (s: SourceOut) => {
    qc.setQueryData(['storage-admin'], s)
    qc.invalidateQueries({ queryKey: ['storage'] })
    qc.invalidateQueries({ queryKey: ['my-storage'] })
  }
  const save = useMutation({
    mutationFn: () => api.storage.save(form),
    onSuccess: (s) => {
      done(s)
      setForm({ ...form, client_secret: null })
      toast.success(s.enabled ? tr('Réglage enregistré') : tr('Fichiers des projets dans Setlines'))
    },
    onError,
  })
  const saveRoot = useMutation({
    mutationFn: () => api.storage.setRoot(root.trim()),
    onSuccess: (s) => {
      done(s)
      setRoot('')
      toast.success(tr('Réglage enregistré'))
    },
    onError,
  })
  const s = query.data
  const set = (patch: Partial<SourceInput>) => setForm({ ...form, ...patch })
  const graph = form.kind === 'graph'
  // Serveur WebDAV : ni client OAuth ni adresse de retour, chacun entre son identifiant
  const oauth = form.kind !== 'webdav'
  const google = form.kind === 'google'
  const name = NAMES[form.kind]
  const ready = form.base_url.trim() && (!oauth || form.client_id.trim()) && (!(graph || google) || form.directory?.trim()) && (!oauth || !form.enabled || form.client_secret || s?.has_secret)
  const active = s?.enabled && !s.unavailable
  const submit = (e: FormEvent) => {
    e.preventDefault()
    if (ready) save.mutate()
  }

  return (
    <Card>
      <CardHeader
        title={tr('Fichiers des projets')}
        subtitle={tr('Dans Setlines, ou dans le stockage de l’organisation : chaque projet y a son dossier, lu et écrit au nom de chaque personne.')}
        actions={<Badge tone={active ? 'calm' : 'neutral'}>{active && s?.kind ? NAMES[s.kind] : tr('Setlines')}</Badge>}
      />
      <p className="m-0 border-b border-line px-5 py-2.5 text-[length:var(--sl-text-small)] text-muted">
        {howTo(form.kind)}
      </p>
      {s?.unavailable && (
        <p className="m-0 border-b border-line px-5 py-2.5 text-[length:var(--sl-text-small)] text-danger">
          {tr('La licence n’ouvre plus Microsoft 365 : les fichiers des projets vivent dans Setlines. Rien n’a été effacé chez Microsoft 365.')}
        </p>
      )}
      {query.isError && <p className="m-0 border-b border-line px-5 py-2.5 text-[length:var(--sl-text-small)] text-danger">{(query.error as Error).message}</p>}
      <form onSubmit={submit} className="flex flex-col gap-3 px-5 py-4">
        {(s?.kinds?.length ?? 0) > 1 && (
          <RadioGroup
            label={tr('Stockage de l’organisation')}
            value={form.kind}
            options={(s?.kinds ?? []).map((k) => ({ value: k, label: PRO_KINDS.includes(k) ? <span className="inline-flex items-center gap-2">{NAMES[k]}<ProMark /></span> : NAMES[k] }))}
            onChange={(kind) => set({ kind, base_url: kind === 'google' ? DRIVE : form.base_url === DRIVE ? '' : form.base_url })}
          />
        )}
        {/* Sans licence, un mot à la place de Microsoft 365 et Google Drive (1.1.1) ; Setlines reste
            le stockage par défaut, sans entrée dans la liste */}
        {s && !PRO_KINDS.some((k) => s.kinds?.includes(k)) && <ProNote what={tr('Microsoft 365 et Google Drive')} />}
        <div className="grid gap-3 sm:grid-cols-2">
          {!google && (
          <Field label={graph ? tr('Adresse SharePoint de l’organisation') : oauth ? tr('Adresse du serveur {name}', { name }) : tr('Adresse WebDAV du dossier commun')}>
            {(id, d) => <Input id={id} aria-describedby={d} inputMode="url" autoComplete="off" placeholder={graph ? 'https://organisation.sharepoint.com' : oauth ? 'https://cloud.exemple.fr' : 'https://nas.exemple.fr/webdav/Projets'} value={form.base_url} onChange={(e) => set({ base_url: e.target.value })} />}
          </Field>
          )}
          {google && (
            <Field label={tr('Domaine Google Workspace')} hint={tr('Seuls les comptes de ce domaine se relient')}>
              {(id, d) => <Input id={id} aria-describedby={d} autoComplete="off" placeholder="mairie.fr" value={form.directory ?? ''} onChange={(e) => set({ directory: e.target.value || null })} />}
            </Field>
          )}
          {graph && (
            <Field label={tr('Annuaire Entra')} hint={tr('Son identifiant, ou un domaine vérifié de l’organisation')}>
              {(id, d) => <Input id={id} aria-describedby={d} autoComplete="off" value={form.directory ?? ''} onChange={(e) => set({ directory: e.target.value || null })} />}
            </Field>
          )}
          {oauth && (
            <>
              <Field label={tr('Adresse de retour à déclarer')}>
                {(id, d) => <Input id={id} aria-describedby={d} readOnly value={s?.callback_url ?? ''} />}
              </Field>
              <Field label={tr('Identifiant du client')}>
                {(id, d) => <Input id={id} aria-describedby={d} autoComplete="off" value={form.client_id} onChange={(e) => set({ client_id: e.target.value })} />}
              </Field>
              <Field label={tr('Secret du client')} hint={s?.has_secret ? tr('Enregistré : laissez vide pour le garder') : undefined}>
                {(id, d) => <Input id={id} aria-describedby={d} type="password" autoComplete="new-password" value={form.client_secret ?? ''} onChange={(e) => set({ client_secret: e.target.value || null })} />}
              </Field>
            </>
          )}
        </div>
        <Checkbox checked={form.enabled} onChange={(enabled) => set({ enabled })} label={tr('Ranger les fichiers des projets dans {name}', { name })} />
        <div className="flex flex-wrap items-center gap-2">
          <Button type="submit" variant="primary" disabled={!ready} title={oauth ? tr('Adresse, identifiant et secret du client sont nécessaires') : tr('L’adresse est nécessaire')} busy={save.isPending}>{tr('Enregistrer la connexion')}</Button>
          {s?.configured && (
            <span className="text-[length:var(--sl-text-small)] text-muted">
              {tr('{accounts} compte(s) relié(s) · {projects} projet(s) avec un dossier', { accounts: s.accounts, projects: s.linked_projects })}
            </span>
          )}
        </div>
      </form>
      {active && (
        <form
          className="flex flex-wrap items-end gap-2 border-t border-line px-5 py-4"
          onSubmit={(e) => {
            e.preventDefault()
            if (root.trim()) saveRoot.mutate()
          }}
        >
          <div className="min-w-0 flex-1">
            <Field
              label={s.root_name ? tr('Dossier racine des projets : {name}', { name: s.root_name }) : tr('Dossier racine des projets')}
              hint={tr('Chaque nouveau projet y reçoit son dossier, créé avec l’identité de qui crée le projet. Collez l’adresse du dossier ouvert dans {name} ; votre compte doit être relié.', { name: s.kind ? NAMES[s.kind] : name })}
            >
              {(id, d) => <Input id={id} aria-describedby={d} inputMode="url" autoComplete="off" value={root} onChange={(e) => setRoot(e.target.value)} />}
            </Field>
          </div>
          <Button type="submit" size="sm" variant="secondary" disabled={!root.trim()} title={tr('Collez d’abord l’adresse du dossier')} busy={saveRoot.isPending}>{tr('Enregistrer')}</Button>
        </form>
      )}
    </Card>
  )
}
