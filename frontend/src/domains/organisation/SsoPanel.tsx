import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { askConfirm } from '../../components/ui/confirm'
import { api, type SsoInput, type SsoKind, type SsoProvider } from '../../api'
import { Badge } from '../../components/ui/Badge'
import { Button } from '../../components/ui/Button'
import { Card, CardHeader } from '../../components/ui/Card'
import { Field, Input, Select } from '../../components/ui/Field'
import { toast } from '../../components/ui/toast'
import { tr } from '../../lib/i18n'
import { SsoGroups, SsoSessionFields } from './SsoGroups'

const ssoKinds: { kind: SsoKind; label: string; issuer: string; hint: string }[] = [
  {
    kind: 'entra',
    label: 'Microsoft',
    issuer: 'https://login.microsoftonline.com/<identifiant de l’annuaire>/v2.0',
    hint: tr('Inscrivez une application dans Entra ID (Inscriptions d’applications), ajoutez l’adresse de retour ci-dessous, créez un secret client.'),
  },
  {
    kind: 'proconnect',
    label: tr('ProConnect'),
    issuer: 'https://auth.proconnect.gouv.fr/api/v2',
    hint: tr('Pour les agents publics : demandez l’accès sur l’espace partenaires ProConnect, qui fournit l’émetteur, l’identifiant et le secret.'),
  },
  { kind: 'oidc', label: tr('Annuaire'), issuer: 'https://…', hint: tr('Tout fournisseur OpenID Connect : Keycloak, Okta, Google Workspace…') },
]

export function SsoPanel() {
  const qc = useQueryClient()
  const query = useQuery({ queryKey: ['sso-setup'], queryFn: api.sso.setup })
  const [editing, setEditing] = useState<SsoProvider | 'new' | null>(null)
  const [groupsOf, setGroupsOf] = useState<string | null>(null)
  const set = (s: Awaited<ReturnType<typeof api.sso.setup>>) => {
    qc.setQueryData(['sso-setup'], s)
    qc.invalidateQueries({ queryKey: ['sso-buttons'] })
  }
  const onError = (e: Error) => toast.error(e.message)
  const remove = useMutation({ mutationFn: api.sso.remove, onSuccess: set, onError })
  const check = useMutation({ mutationFn: api.sso.check, onSuccess: (r) => (r.ok ? toast.success(r.message) : toast.error(r.message)), onError })
  const s = query.data
  if (!s) return <p className="m-0 text-muted">{tr('Chargement…')}</p>

  return (
    <div className="grid gap-4 lg:grid-cols-[1.4fr_1fr] [&>*]:min-w-0">
      <Card>
        <CardHeader
          title={tr('Connexion unique')}
          subtitle={tr('Les personnes se connectent avec le compte de leur organisation. Les droits restent ceux de Setlines.')}
          actions={
            editing === null ? (
              <Button size="sm" variant="secondary" onClick={() => setEditing('new')}>{tr('Ajouter un fournisseur')}</Button>
            ) : undefined
          }
        />
        {editing !== null && <SsoForm provider={editing === 'new' ? null : editing} onSaved={(out) => { set(out); setEditing(null) }} onCancel={() => setEditing(null)} secretReady={s.secret_ready} />}
        {s.providers.length === 0 && editing === null && <p className="m-0 px-5 py-4 text-muted">{tr('Aucun fournisseur : connexion par lien envoyé par courriel.')}</p>}
        <ul className="m-0 flex list-none flex-col p-0">
          {s.providers.map((p) => (
            <li key={p.id} className="flex flex-wrap items-center gap-x-3 gap-y-2 border-b border-line px-5 py-3 last:border-b-0">
              <Badge tone={p.enabled ? 'calm' : 'neutral'}>{p.enabled ? tr('Active') : tr('Inactive')}</Badge>
              <span className="font-semibold">{p.label}</span>
              <span className="min-w-0 flex-1 truncate text-[length:var(--sl-text-small)] text-muted" title={p.issuer}>{p.issuer}</span>
              {p.auto_create && <Badge tone="accent">{tr('comptes créés · {allowed_domains}', { allowed_domains: p.allowed_domains })}</Badge>}
              {p.required && <Badge tone="swell">{tr('obligatoire · {allowed_domains}', { allowed_domains: p.allowed_domains })}</Badge>}
              <span className="flex gap-1.5">
                <Button size="sm" variant="ghost" onClick={() => check.mutate(p.id)}>{tr('Vérifier')}</Button>
                <Button size="sm" variant="ghost" aria-expanded={groupsOf === p.id} onClick={() => setGroupsOf(groupsOf === p.id ? null : p.id)}>{tr('Groupes')}</Button>
                <Button size="sm" variant="ghost" onClick={() => setEditing(p)}>{tr('Modifier')}</Button>
                <Button size="sm" variant="ghost" onClick={async () => (await askConfirm(tr('Retirer le fournisseur d’identité « {label} » ?', { label: p.label }), tr('Plus personne ne pourra se connecter par ce fournisseur ; les comptes restent. C’est définitif.'), tr('Retirer'))) && remove.mutate(p.id)}>{tr('Retirer')}</Button>
              </span>
              {groupsOf === p.id && <SsoGroups provider={p} />}
            </li>
          ))}
        </ul>
      </Card>
      <Card className="flex flex-col gap-3 px-5 py-4">
        <h2 className="m-0 text-[length:var(--sl-card-title)] font-display-style">{tr('À déclarer chez le fournisseur')}</h2>
        <span className="text-muted">{tr('Adresse de retour (redirect URI) :')}</span>
        <code className="rounded-ui-sm bg-sunken px-3 py-2 font-data text-[length:var(--sl-text-small)] break-all">{s.redirect_uri}</code>
        <ul className="m-0 flex flex-col gap-2 pl-5 text-muted">
          <li>{tr('La personne est reconnue par son adresse de courriel parmi les membres de l’organisation.')}</li>
          <li>{tr('Sans création automatique, une adresse inconnue est refusée : invitez d’abord la personne.')}</li>
          <li>{tr('Avec création automatique, limitée à vos domaines, le compte reçoit les droits par défaut : lecture des projets ouverts.')}</li>
          <li>{tr('Le lien de connexion par courriel reste disponible.')}</li>
          <li>{tr('Une session ouverte par le fournisseur dure 12 heures par défaut : une personne désactivée dans l’annuaire ne peut plus se reconnecter.')}</li>
        </ul>
      </Card>
    </div>
  )
}

function SsoForm({ provider, onSaved, onCancel, secretReady }: { provider: SsoProvider | null; onSaved: (s: Awaited<ReturnType<typeof api.sso.setup>>) => void; onCancel: () => void; secretReady: boolean }) {
  const [form, setForm] = useState<SsoInput>(
    provider
      ? { kind: provider.kind, label: provider.label, issuer: provider.issuer, client_id: provider.client_id, scopes: provider.scopes, allowed_domains: provider.allowed_domains, auto_create: provider.auto_create, trust_email: provider.trust_email, required: provider.required, enabled: provider.enabled, session_hours: provider.session_hours, account_type: provider.account_type, company_id: provider.company_id }
      : { kind: 'entra', label: 'Microsoft', issuer: '', client_id: '', auto_create: false, trust_email: false, required: false, enabled: false },
  )
  const [secret, setSecret] = useState('')
  const preset = ssoKinds.find((k) => k.kind === form.kind)!
  const save = useMutation({
    mutationFn: () => {
      const body = { ...form, client_secret: secret.trim() || undefined }
      return provider ? api.sso.update(provider.id, body) : api.sso.create(body)
    },
    onSuccess: (s) => {
      toast.success(tr('Connexion unique enregistrée'))
      onSaved(s)
    },
    onError: (e: Error) => toast.error(e.message),
  })
  const submit = (e: FormEvent) => {
    e.preventDefault()
    save.mutate()
  }
  return (
    <form onSubmit={submit} className="flex flex-col gap-3 border-b border-line px-5 py-4">
      <Field label={tr('Fournisseur')} hint={preset.hint}>
        {(id, d) => (
          <Select id={id} aria-describedby={d} value={form.kind} onChange={(e) => {
            const k = ssoKinds.find((x) => x.kind === e.target.value)!
            setForm({ ...form, kind: k.kind, label: provider ? form.label : k.label, scopes: null })
          }}>
            <option value="entra">{tr('Microsoft Entra ID')}</option>
            <option value="proconnect">{tr('ProConnect (agents publics)')}</option>
            <option value="oidc">{tr('Autre fournisseur OpenID Connect')}</option>
          </Select>
        )}
      </Field>
      <Field label={tr('Texte du bouton')} hint={tr('« Se connecter avec … »')}>
        {(id, d) => <Input id={id} aria-describedby={d} value={form.label} onChange={(e) => setForm({ ...form, label: e.target.value })} />}
      </Field>
      <Field label={tr('Émetteur (issuer)')}>
        {(id, d) => <Input id={id} aria-describedby={d} value={form.issuer} placeholder={preset.issuer} onChange={(e) => setForm({ ...form, issuer: e.target.value })} />}
      </Field>
      <Field label={tr('Identifiant du client (client ID)')}>
        {(id, d) => <Input id={id} aria-describedby={d} value={form.client_id} onChange={(e) => setForm({ ...form, client_id: e.target.value })} />}
      </Field>
      <Field label={tr('Secret du client')} hint={!secretReady ? tr('Le serveur n’a pas de clé de chiffrement (SETLINE_SECRET_KEY) : le secret ne peut pas être enregistré.') : provider?.has_secret ? tr('Enregistré, chiffré. Laissez vide pour le garder.') : tr('Chiffré en base, jamais réaffiché.')}>
        {(id, d) => <Input id={id} aria-describedby={d} type="password" autoComplete="off" value={secret} onChange={(e) => setSecret(e.target.value)} />}
      </Field>
      <label className="flex items-center gap-2">
        <input type="checkbox" checked={form.auto_create} onChange={(e) => setForm({ ...form, auto_create: e.target.checked })} />{tr('Créer le compte à la première connexion (lecture des projets ouverts)')}</label>
      <label className="flex items-center gap-2">
        <input type="checkbox" checked={Boolean(form.required)} onChange={(e) => setForm({ ...form, required: e.target.checked })} />{tr('Connexion unique obligatoire pour ces domaines (plus de lien par courriel ; la démonstration et la recette gardent les liens)')}</label>
      {(form.auto_create || form.required) && (
        <Field label={tr('Domaines acceptés')} hint={tr('Séparés par des virgules, par exemple mairie.fr, agglo.fr')}>
          {(id, d) => <Input id={id} aria-describedby={d} value={form.allowed_domains ?? ''} onChange={(e) => setForm({ ...form, allowed_domains: e.target.value })} />}
        </Field>
      )}
      {form.kind === 'oidc' && (
        <label className="flex items-center gap-2">
          <input type="checkbox" checked={Boolean(form.trust_email)} onChange={(e) => setForm({ ...form, trust_email: e.target.checked })} />{tr('Ce fournisseur garantit les adresses de courriel (annuaire interne qui n’envoie pas « email_verified »)')}</label>
      )}
      <SsoSessionFields form={form} setForm={setForm} />
      <label className="flex items-center gap-2">
        <input type="checkbox" checked={form.enabled} onChange={(e) => setForm({ ...form, enabled: e.target.checked })} />{tr('Proposer ce bouton sur la page de connexion')}</label>
      <div className="flex gap-2">
        <Button type="submit" variant="primary" disabled={save.isPending || !form.issuer || !form.client_id || form.label.length < 2}>{tr('Enregistrer la connexion')}</Button>
        <Button variant="ghost" onClick={onCancel}>{tr('Annuler')}</Button>
      </div>
    </form>
  )
}

