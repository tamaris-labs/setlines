import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { api, type AccountType, type Role, type SsoInput, type SsoProvider } from '../../api'
import { Button } from '../../components/ui/Button'
import { Field, Input, Select } from '../../components/ui/Field'
import { askConfirm } from '../../components/ui/confirm'
import { toast } from '../../components/ui/toast'
import { accountLabel, roleLabel } from '../../lib/access'
import { tr } from '../../lib/i18n'

/** Durée d'une session ouverte par le fournisseur, et comptes créés à la première connexion
 * (annuaire sans SCIM, 0.6.1) : réglages du formulaire du fournisseur. */
export function SsoSessionFields({ form, setForm }: { form: SsoInput; setForm: (f: SsoInput) => void }) {
  const people = useQuery({ queryKey: ['admin-people'], queryFn: api.admin.people, enabled: form.account_type === 'vendor' })
  const companies = [...new Map((people.data ?? []).filter((p) => p.company).map((p) => [p.company!.id, p.company!])).values()]
  return (
    <>
      <Field label={tr('Durée d’une session (heures)')} hint={tr('Au-delà, la personne repasse par le fournisseur : un compte désactivé dans l’annuaire est alors refusé.')}>
        {(id, d) => <Input id={id} aria-describedby={d} type="number" min={1} max={720} value={form.session_hours ?? 12} onChange={(e) => setForm({ ...form, session_hours: Number(e.target.value) || 12 })} />}
      </Field>
      {form.auto_create && (
        <Field label={tr('Comptes créés comme')} hint={tr('Un fournisseur par partenaire : ses personnes entrent en invités, ou en prestataires de leur entreprise.')}>
          {(id, d) => (
            <Select id={id} aria-describedby={d} value={form.account_type ?? 'member'} onChange={(e) => setForm({ ...form, account_type: e.target.value as AccountType, company_id: null })}>
              {(['member', 'guest', 'vendor'] as const).map((a) => <option key={a} value={a}>{accountLabel[a]}</option>)}
            </Select>
          )}
        </Field>
      )}
      {form.auto_create && form.account_type === 'vendor' && (
        <Field label={tr('Entreprise')}>
          {(id, d) => (
            <Select id={id} aria-describedby={d} value={form.company_id ?? ''} onChange={(e) => setForm({ ...form, company_id: e.target.value || null })}>
              <option value="">{tr('Choisir…')}</option>
              {companies.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
            </Select>
          )}
        </Field>
      )}
    </>
  )
}

/** Groupes de l'annuaire reliés à un rôle ou à une équipe, lus à chaque connexion (0.6.1). */
export function SsoGroups({ provider }: { provider: SsoProvider }) {
  const qc = useQueryClient()
  const key = ['sso-groups', provider.id]
  const groups = useQuery({ queryKey: key, queryFn: () => api.sso.groups(provider.id) })
  const teams = useQuery({ queryKey: ['directory'], queryFn: api.directory })
  const [form, setForm] = useState<{ group_id: string; label: string; role: Role | ''; team_id: string }>({ group_id: '', label: '', role: '', team_id: '' })
  const onError = (e: Error) => toast.error(e.message)
  const set = (rows: Awaited<ReturnType<typeof api.sso.groups>>) => qc.setQueryData(key, rows)
  const add = useMutation({
    mutationFn: (confirm_admin: boolean) =>
      api.sso.addGroup(provider.id, { group_id: form.group_id.trim(), label: form.label.trim(), role: form.role || null, team_id: form.team_id || null, confirm_admin }),
    onSuccess: (rows) => {
      set(rows)
      setForm({ group_id: '', label: '', role: '', team_id: '' })
    },
    onError,
  })
  const remove = useMutation({ mutationFn: (mapId: string) => api.sso.removeGroup(provider.id, mapId), onSuccess: set, onError })
  const submit = async (e: FormEvent) => {
    e.preventDefault()
    if (form.role === 'admin') {
      const ok = await askConfirm(
        tr('Donner l’administration de l’organisation à ce groupe ?'),
        tr('Toute personne du groupe « {label} » deviendra administratrice à sa prochaine connexion.', { label: form.label.trim() }),
        tr('Confirmer'),
      )
      if (!ok) return
    }
    add.mutate(form.role === 'admin')
  }
  return (
    <div className="flex w-full flex-col gap-2 rounded-ui-sm bg-sunken px-4 py-3">
      <p className="m-0 text-[length:var(--sl-text-small)] text-muted">
        {tr('Lus à chaque connexion (revendication « groups »). Seuls les groupes reliés ici comptent ; un groupe retiré dans l’annuaire retire ce qu’il donnait, jamais ce qui a été donné à la main.')}
      </p>
      <ul className="m-0 flex list-none flex-col gap-1 p-0">
        {(groups.data ?? []).map((g) => (
          <li key={g.id} className="flex flex-wrap items-center gap-2">
            <span className="font-semibold">{g.label}</span>
            <code className="font-data text-[length:var(--sl-text-small)] text-muted">{g.group_id}</code>
            <span className="flex-1 text-[length:var(--sl-text-small)]">{[g.role ? roleLabel[g.role] : null, g.team].filter(Boolean).join(' · ')}</span>
            <Button size="sm" variant="ghost" onClick={async () => (await askConfirm(tr('Détacher le groupe « {label} » ?', { label: g.label }), tr('Ce qu’il donnait sera retiré à chacun à sa prochaine connexion ; ce qui a été donné à la main reste.'), tr('Détacher'))) && remove.mutate(g.id)}>{tr('Détacher')}</Button>
          </li>
        ))}
        {groups.data?.length === 0 && <li className="text-muted">{tr('Aucun groupe relié : les rôles se donnent à la main.')}</li>}
      </ul>
      <form onSubmit={submit} className="grid gap-2 sm:grid-cols-2">
        <Field label={tr('Identifiant du groupe')} hint={tr('Entra ID : identifiant d’objet du groupe')}>
          {(id, d) => <Input id={id} aria-describedby={d} value={form.group_id} onChange={(e) => setForm({ ...form, group_id: e.target.value })} />}
        </Field>
        <Field label={tr('Nom affiché')}>
          {(id, d) => <Input id={id} aria-describedby={d} value={form.label} onChange={(e) => setForm({ ...form, label: e.target.value })} />}
        </Field>
        <Field label={tr('Rôle sur l’organisation')}>
          {(id, d) => (
            <Select id={id} aria-describedby={d} value={form.role} onChange={(e) => setForm({ ...form, role: e.target.value as Role | '' })}>
              <option value="">{tr('Aucun')}</option>
              {(['reader', 'contributor', 'manager', 'pilot', 'admin'] as const).map((r) => <option key={r} value={r}>{roleLabel[r]}</option>)}
            </Select>
          )}
        </Field>
        <Field label={tr('Équipe')}>
          {(id, d) => (
            <Select id={id} aria-describedby={d} value={form.team_id} onChange={(e) => setForm({ ...form, team_id: e.target.value })}>
              <option value="">{tr('Aucune')}</option>
              {(teams.data?.teams ?? []).map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}
            </Select>
          )}
        </Field>
        <div>
          <Button type="submit" size="sm" variant="secondary" disabled={add.isPending || !form.group_id.trim() || !form.label.trim() || (!form.role && !form.team_id)}>{tr('Relier le groupe')}</Button>
        </div>
      </form>
    </div>
  )
}
