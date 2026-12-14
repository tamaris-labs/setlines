import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'

import { api, type Person, type Role } from '../../api'
import { Badge } from '../../components/ui/Badge'
import { Button } from '../../components/ui/Button'
import { Card, CardHeader } from '../../components/ui/Card'
import { FormShell } from '../../components/ui/FormShell'
import type { Issue } from '../../lib/apiError'
import { Field, Input, Select } from '../../components/ui/Field'
import { Menu, MenuContent, MenuItem, MenuTrigger } from '../../components/ui/Menu'
import { Segmented } from '../../components/ui/Tabs'
import { askConfirm, askMessage, askTyped } from '../../components/ui/confirm'
import { notifyError } from '../../lib/apiError'
import { notifyWithUndo, toast } from '../../components/ui/toast'
import { accountLabel, atLeast, roleLabel } from '../../lib/access'
import { cn } from '../../lib/cn'
import { dateTime, day } from '../../lib/format'
import { useMe } from '../../lib/session'
import { QueryState } from '../../components/ui/QueryState'
import { ScreenHeader } from '../../components/ui/ScreenHeader'
import { HandoverDialog } from './HandoverDialog'
import { BulkImportDialog } from '../../components/BulkImport'
import { Metric, Metrics } from '../../components/ui/Metrics'
import { SecondFactorGate } from '../../components/SecondFactorCard'
import { tr } from '../../lib/i18n'
import { useScrollFade } from '../../lib/scrollFade'
import { useMobile } from '../../lib/breakpoint'
import { AccessDenied } from '../../components/AccessDenied'
import { replaceQueryData } from '../../lib/queries'

const seatLabel: Record<Person['seat'], string> = {
  paid: tr('Siège facturé'),
  reader: tr('Lecteur gratuit'),
  guest: tr('Invité'),
  vendor: tr('Prestataire'),
  inactive: tr('Inactif'),
}
const tenantRoles: Role[] = ['admin', 'pilot', 'manager', 'contributor', 'reader']
const tabs = [
  ['people', tr('Personnes')],
  ['journal', tr('Journal')],
] as const

function Seat({ label, value, note, warn }: { label: string; value: string; note: string; warn?: boolean }) {
  return <Metric label={label} value={value} note={note} noteClass={warn ? 'text-rough' : undefined} />
}

/** Administration de l'organisation : personnes, rôles, sièges et journal (section 8 bis). */
export function CrewPage() {
  const me = useMe().data
  const qc = useQueryClient()
  const [tab, setTab] = useState<'people' | 'journal'>('people')
  const [importing, setImporting] = useState(false)
  // Tableau plus large que le téléphone : un fondu dit qu'il continue (0.3.0, lot 1)
  const fade = useScrollFade<HTMLDivElement>()
  const mobile = useMobile()
  const people = useQuery({ queryKey: ['admin', 'people'], queryFn: api.admin.people, enabled: Boolean(me?.is_admin && !me?.second_factor_due) })
  const seats = useQuery({ queryKey: ['admin', 'seats'], queryFn: api.admin.seats, enabled: Boolean(me?.is_admin && !me?.second_factor_due) })
  const journal = useQuery({ queryKey: ['admin', 'activity'], queryFn: api.admin.activity, enabled: tab === 'journal' && Boolean(me?.is_admin && !me?.second_factor_due) })
  // Dernier import de personnes, encore annulable (0.2.6)
  // Dossier réseau (1.0.8) : le nom Windows se règle quand le serveur est réglé pour
  const network = useQuery({ queryKey: ['network-admin'], queryFn: api.network.admin, enabled: Boolean(me?.is_admin && !me?.second_factor_due) })
  const askWindowsName = async (p: Person) => {
    const current = p.kerberos_name
    const name = await askMessage(
      tr('Nom Windows de {name}', { name: p.user.name }),
      current
        ? tr('Actuel : {current}. Seul un ticket Windows à ce nom ouvre le partage réseau en son nom ; laissez vide pour le retirer.', { current })
        : tr('Seul un ticket Windows à ce nom ouvre le partage réseau en son nom. Sans nom, son adresse sert, si c’est son nom Windows.'),
      tr('Enregistrer'),
      { label: tr('Nom Windows'), placeholder: `identifiant@${network.data?.realm ?? 'AD.EXEMPLE.FR'}` },
    )
    if (name === null) return
    try {
      await api.network.setName(p.membership_id, name || null)
      qc.invalidateQueries({ queryKey: ['admin', 'people'] })
      qc.invalidateQueries({ queryKey: ['network-admin'] })
      toast.success(name ? tr('Nom Windows enregistré') : tr('Nom Windows retiré'))
    } catch (e) {
      notifyError(e)
    }
  }
  const lastImport = useQuery({ queryKey: ['admin', 'people-import'], queryFn: api.peopleImport.last, enabled: Boolean(me?.is_admin && !me?.second_factor_due) })
  const undoImport = useMutation({
    mutationFn: (id: string) => api.peopleImport.undo(id),
    onSuccess: (out) => {
      toast.success(tr('Import annulé : {removed} accès retirés, {deactivated} désactivés, {restored} personnes rétablies', { removed: out.removed, deactivated: out.deactivated, restored: out.restored }))
      qc.invalidateQueries({ queryKey: ['admin'] })
    },
    onError: (e: Error) => toast.error(e.message),
  })
  const update = (next: Person[]) => {
    // #160 : la liste demandée à l'ouverture pouvait revenir après l'ajout et l'effacer
    void replaceQueryData(qc, ['admin', 'people'], next)
    qc.invalidateQueries({ queryKey: ['admin', 'seats'] })
    qc.invalidateQueries({ queryKey: ['admin', 'activity'] })
  }
  const patch = useMutation({
    mutationFn: ({ person, body }: { person: Person; body: Parameters<typeof api.admin.patch>[1] }) =>
      api.admin.patch(person.membership_id, body),
    onSuccess: (next, v) => {
      update(next)
      toast(tr('Droits mis à jour'))
      // Après une désactivation, ce qui reste à son nom est proposé (0.6.1) ; la fenêtre se ferme
      if (v.body.active === false) setHanding(v.person)
    },
    onError: (e: Error) => toast.error(e.message),
  })
  const [erasing, setErasing] = useState<Person | null>(null)
  const [handing, setHanding] = useState<Person | null>(null)
  const revoke = useMutation({
    mutationFn: (person: Person) => api.security.revokePerson(person.membership_id),
    onSuccess: (_, person) => toast.success(tr('Sessions de {name} fermées', { name: person.user.name })),
    onError: (e: Error) => toast.error(e.message),
  })
  /** Fermer toutes les sessions d'une personne (B-39) : la confirmation la nomme */
  const askRevoke = async (person: Person) => {
    const ok = await askConfirm(
      tr('Fermer toutes les sessions de {name} ?', { name: person.user.name }),
      tr('{name} devra se reconnecter sur tous ses appareils ; une saisie non enregistrée est perdue. Ses droits ne changent pas.', { name: person.user.name }),
      tr('Fermer les sessions'),
    )
    if (ok) revoke.mutate(person)
  }
  /**
   * Changer un rôle ou désactiver un compte (B-39). Retirer un accès à une autre personne : une
   * confirmation qui la nomme, puis « Annuler ». Retirer son propre accès : le nom de
   * l'organisation à ressaisir en minuscules.
   */
  const change = async (person: Person, body: Parameters<typeof api.admin.patch>[1]) => {
    const self = person.user.id === me?.user.id
    const before: Parameters<typeof api.admin.patch>[1] =
      body.active !== undefined ? { active: person.active } : person.tenant_role ? { tenant_role: person.tenant_role } : { clear_tenant_role: true }
    const lowers =
      body.active === false || ((body.clear_tenant_role || body.tenant_role) && person.tenant_role && !atLeast(body.tenant_role, person.tenant_role))
    if (lowers && self) {
      const ok = await askTyped(
        tr('Retirer votre propre rôle ?'),
        tr('Vous passez de {from} à {to} sur toute l’organisation : vous perdez sans doute l’accès à cet écran, et seul un autre administrateur pourra vous le rendre.', {
          from: roleLabel[person.tenant_role!].toLowerCase(),
          to: body.tenant_role ? roleLabel[body.tenant_role].toLowerCase() : tr('aucun rôle d’organisation'),
        }),
        me!.tenant,
        tr('Retirer mon rôle'),
      )
      if (ok) patch.mutate({ person, body })
      return
    }
    if (lowers) {
      const ok = await askConfirm(
        body.active === false ? tr('Retirer l’accès de {name} ?', { name: person.user.name }) : tr('Baisser le rôle de {name} ?', { name: person.user.name }),
        body.active === false
          ? tr('{name} ne peut plus se connecter ni voir aucun projet ; ses tâches et ses échanges restent à son nom. Vous pourrez annuler juste après.', { name: person.user.name })
          : tr('{name} passe de {from} à {to} sur toute l’organisation : les projets ouverts par ce rôle lui deviennent introuvables, sauf rôle donné sur le projet. Vous pourrez annuler juste après.', {
              name: person.user.name,
              from: roleLabel[person.tenant_role!].toLowerCase(),
              to: body.tenant_role ? roleLabel[body.tenant_role].toLowerCase() : tr('aucun rôle d’organisation'),
            }),
        body.active === false ? tr('Retirer l’accès') : tr('Baisser le rôle'),
      )
      if (ok) patch.mutate({ person, body }, { onSuccess: () => notifyWithUndo(tr('Droits de {name} mis à jour', { name: person.user.name }), () => patch.mutate({ person, body: before })) })
      return
    }
    patch.mutate({ person, body })
  }

  // Rôle et autres actions : mêmes contrôles au tableau (ordinateur) et à la liste (téléphone)
  const roleSelect = (p: Person, className: string) =>
    p.account_type === 'member' ? (
      <Select
        // Le nom accessible commence par le libellé visible (téléphone) ou l'en-tête de colonne (WCAG 2.5.3, 0.9.2)
        aria-label={tr('Rôle sur l\'organisation : {name}', { name: p.user.name })}
        value={p.tenant_role ?? ''}
        className={className}
        onChange={(e) => void change(p, e.target.value ? { tenant_role: e.target.value as Role } : { clear_tenant_role: true })}
      >
        <option value="">{tr('Aucun : projet par projet')}</option>
        {tenantRoles.map((r) => (
          <option key={r} value={r}>
            {roleLabel[r]}
          </option>
        ))}
      </Select>
    ) : (
      <span className="text-muted">{tr('Projet par projet')}</span>
    )
  const moreMenu = (p: Person, withAccess: boolean) => (
    <Menu>
      <MenuTrigger asChild>
        <Button size="sm" variant="ghost" className="min-h-11 min-w-11 justify-center" aria-label={tr('Autres actions pour {name}', { name: p.user.name })}>
          ⋯
        </Button>
      </MenuTrigger>
      <MenuContent>
        {/* Au téléphone, une seule action visible par ligne : l'accès passe au menu */}
        {withAccess && p.user.id !== me?.user.id && <MenuItem onSelect={() => void change(p, { active: !p.active })}>{p.active ? tr('Retirer l’accès') : tr('Rendre l’accès')}</MenuItem>}
        <MenuItem onSelect={() => setHanding(p)}>{tr('Ce qui reste à son nom…')}</MenuItem>
        {p.user.id !== me?.user.id && <MenuItem onSelect={() => void askRevoke(p)}>{tr('Fermer ses sessions (tous ses appareils)')}</MenuItem>}
        {network.data?.server_ready && p.account_type !== 'guest' && p.account_type !== 'vendor' && <MenuItem onSelect={() => void askWindowsName(p)}>{tr('Nom Windows…')}</MenuItem>}
        <MenuItem onSelect={() => window.location.assign(api.privacy.personExportUrl(p.membership_id))}>{tr('Exporter ses données (RGPD)')}</MenuItem>
        {p.user.id !== me?.user.id && <MenuItem onSelect={() => setErasing(p)}>{tr('Effacer ses données…')}</MenuItem>}
      </MenuContent>
    </Menu>
  )
  if (!me?.is_admin) return <AccessDenied message={tr('Cet écran est réservé à l\'administrateur de l\'organisation.')} />
  if (me.second_factor_due) return <SecondFactorGate title={tr('Équipe et droits')} />
  const s = seats.data

  return (
    <div className="flex flex-col gap-6">
      <ScreenHeader
        title={tr('Équipe et droits')}
        note={me.tenant}
        secondary={[
        { label: tr('Importer des personnes'), onSelect: () => setImporting(true), group: 'import' as const },
        ...(lastImport.data?.undoable
          ? [
              {
                label: tr('Annuler le dernier import'),
                onSelect: async () => {
                  const entry = lastImport.data!
                  if (await askConfirm(tr('Annuler le dernier import ?'), tr('{summary}, le {date} par {author}. Les personnes ajoutées perdent leur accès (désactivées si elles se sont déjà connectées) ; les personnes mises à jour retrouvent leur rôle, leur fonction et leurs équipes d’avant.', { summary: entry.summary, date: dateTime(entry.created_at), author: entry.author ?? '' }), tr('Annuler l’import'))) undoImport.mutate(entry.id)
                },
              },
            ]
          : []),
        ]}
        inline={1}
      >
        <p className="m-0 max-w-3xl text-muted">{tr('Personnes, invités et rôles sur toute l\'organisation. Les rôles sur un projet se donnent depuis sa fiche.')}</p>
      </ScreenHeader>
      <BulkImportDialog kind="people" open={importing} onOpenChange={setImporting} />

      <Metrics label={tr('Sièges')}>
        <Seat label={tr('Sièges')} value={s ? String(s.paid) : '…'} note={tr('Membres qui contribuent : facturés')} />
        <Seat label={tr('Lecteurs')} value={s ? String(s.readers) : '…'} note={tr('Gratuits et illimités')} />
        <Seat
          label={tr('Invités')}
          value={s ? `${s.guests} / ${s.guest_quota}` : '…'}
          note={s && s.guests > s.guest_quota ? tr('Au-delà du quota inclus') : tr('Inclus selon les sièges')}
          warn={Boolean(s && s.guests > s.guest_quota)}
        />
        <Seat
          label={tr('Prestataires')}
          value={s ? `${s.vendors} / ${s.vendor_quota}` : '…'}
          note={s && s.vendors > s.vendor_quota ? tr('Au-delà du quota inclus') : tr('Gratuits dans le quota')}
          warn={Boolean(s && s.vendors > s.vendor_quota)}
        />
      </Metrics>

      <div className="self-start">
        <Segmented label={tr('Vue')} value={tab} options={tabs} onChange={setTab} />
      </div>

      {tab === 'people' ? (
        <Card className="overflow-hidden">
          <CardHeader title={tr('{n} personnes', { n: people.data?.length ?? '…' })} subtitle={tr('Repasser quelqu\'un en Lecteur libère son siège')} />
          {mobile ? (
            // Au téléphone, une ligne par personne, à plat (revue des parcours 0.9.2, C10) : le tableau
            // de six colonnes coupait le rôle ; motif des lignes denses de DataTable
            <ul className="sl-table sl-table-rows m-0 flex list-none flex-col p-0 px-4" aria-label={tr('Personnes')}>
              {people.data?.map((p) => (
                <li key={p.membership_id} className={cn('sl-table-line', !p.active && 'text-muted')}>
                  {/* Le menu ⋯ à droite du nom : pas de ligne pour lui seul */}
                  <div className="flex items-start justify-between gap-2">
                    <div className="sl-table-line-title flex min-w-0 flex-col">
                      <span>{p.user.name}{!p.active && p.seat !== 'inactive' && <> <Badge tone="neutral">{tr('Inactif')}</Badge></>}</span>
                      <span className="text-[length:var(--sl-text-small)] text-muted">{p.user.title ?? p.user.email}</span>
                    </div>
                    {moreMenu(p, true)}
                  </div>
                  <div className="sl-table-line-values flex flex-wrap items-center gap-2">
                    {p.account_type !== 'member' && (
                      <Badge tone={p.account_type === 'vendor' ? 'swell' : 'accent'}>
                        {accountLabel[p.account_type]}
                        {p.company ? ` · ${p.company.name}` : ''}
                      </Badge>
                    )}
                    <Badge tone={p.seat === 'paid' ? 'accent' : 'neutral'} className="whitespace-nowrap">{seatLabel[p.seat]}</Badge>
                    {p.invited && <Badge tone="swell" className="whitespace-nowrap">{tr('Invitation envoyée')}</Badge>}
                    {p.expires_on && <span className="text-muted">{tr('Accès jusqu\'au {day}', { day: day(p.expires_on) })}</span>}
                  </div>
                  <span className="text-[length:var(--sl-text-small)] text-muted">
                    {tr('Rôle le plus élevé : {role}', { role: p.highest_role ? roleLabel[p.highest_role] : tr('Lecteur') })}
                    {p.projects > 0 && <> · {tr('{n} projet{v}', { n: p.projects, v: p.projects > 1 ? 's' : '' })}</>}
                  </span>
                  {p.account_type === 'member' ? (
                    <div className="flex flex-col gap-1">
                      {/* Libellé visible, repris en tête du nom accessible, qui garde le nom de la personne */}
                      <span aria-hidden="true" className="text-[length:var(--sl-text-small)] text-muted">{tr('Rôle sur l\'organisation')}</span>
                      {roleSelect(p, 'w-full')}
                    </div>
                  ) : (
                    roleSelect(p, '')
                  )}
                  {!p.active && (
                    <div>
                      <Button size="sm" variant="secondary" onClick={() => setHanding(p)}>{tr('À reprendre')}</Button>
                    </div>
                  )}
                </li>
              ))}
            </ul>
          ) : (
          <div ref={fade} role="region" tabIndex={0} aria-label={tr('Personnes, défilant')} className="overflow-x-auto">
            <table className="sl-table w-full min-w-[820px] border-collapse">
              <caption className="sr-only">{tr('Personnes')}</caption>
              <thead>
                <tr className="text-left text-[length:var(--sl-text-min)] tracking-wide text-muted uppercase">
                  <th className="border-t border-line px-5 py-2.5 font-normal">{tr('Personne')}</th>
                  <th className="border-t border-line px-3 py-2.5 font-normal">{tr('Compte')}</th>
                  <th className="border-t border-line px-3 py-2.5 font-normal">{tr('Rôle sur l\'organisation')}</th>
                  <th className="border-t border-line px-3 py-2.5 font-normal">{tr('Rôle le plus élevé')}</th>
                  <th className="border-t border-line px-3 py-2.5 font-normal">{tr('Siège')}</th>
                  <th className="border-t border-line px-5 py-2.5 font-normal">{tr('Accès')}</th>
                </tr>
              </thead>
              <tbody>
                {people.data?.map((p) => (
                  <tr key={p.membership_id} className={cn(!p.active && 'text-muted')}>
                    <td className="border-t border-line px-5 py-2.5">
                      <div className="flex flex-col">
                        <span className="font-medium whitespace-nowrap">{p.user.name}{!p.active && p.seat !== 'inactive' && <> <Badge tone="neutral">{tr('Inactif')}</Badge></>}</span>
                        <span className="text-[length:var(--sl-text-small)] text-muted">{p.user.title ?? p.user.email}</span>
                      </div>
                    </td>
                    <td className="border-t border-line px-3 py-2.5">
                      {p.account_type === 'member' ? (
                        accountLabel.member
                      ) : (
                        <Badge tone={p.account_type === 'vendor' ? 'swell' : 'accent'}>
                          {accountLabel[p.account_type]}
                          {p.company ? ` · ${p.company.name}` : ''}
                        </Badge>
                      )}
                    </td>
                    <td className="border-t border-line px-3 py-2.5">
                      {roleSelect(p, 'w-auto min-w-48')}
                    </td>
                    <td className="border-t border-line px-3 py-2.5">
                      {p.highest_role ? roleLabel[p.highest_role] : tr('Lecteur')}
                      {p.projects > 0 && <span className="block text-[length:var(--sl-text-small)] text-muted">{tr('{n} projet{v}', { n: p.projects, v: p.projects > 1 ? 's' : '' })}</span>}
                    </td>
                    <td className="border-t border-line px-3 py-2.5">
                      <Badge tone={p.seat === 'paid' ? 'accent' : 'neutral'} className="whitespace-nowrap">{seatLabel[p.seat]}</Badge>
                    {p.invited && <Badge tone="swell" className="whitespace-nowrap">{tr('Invitation envoyée')}</Badge>}
                    </td>
                    <td className="border-t border-line px-5 py-2.5">
                      <div className="flex items-center gap-2">
                        {p.expires_on && <span className="text-[length:var(--sl-text-small)] text-muted">{tr('jusqu\'au {day}', { day: day(p.expires_on) })}</span>}
                        {!p.active && <Button size="sm" variant="secondary" onClick={() => setHanding(p)}>{tr('À reprendre')}</Button>}
                        <Button
                          size="sm"
                          variant="ghost"
                          disabled={p.user.id === me.user.id}
                          onClick={() => void change(p, { active: !p.active })}
                        >
                          {p.active ? tr('Retirer l’accès') : tr('Rendre l’accès')}
                        </Button>
                        {moreMenu(p, false)}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          )}
          <AddMember onDone={update} />
        </Card>
      ) : (
        <Card className="overflow-hidden">
          <CardHeader title={tr('Journal de l\'organisation')} subtitle={tr('Modifications, connexions, invitations et changements de droits')} />
          <QueryState
            query={journal}
            shape="list"
            fallback={tr('Le journal ne s’est pas chargé.')}
          >
          {(entries) => entries.map((e) => (
            <div key={e.id} className="flex flex-col gap-0.5 border-t border-line px-5 py-2.5">
              <span>{e.summary}</span>
              <span className="text-[length:var(--sl-text-small)] text-muted">
                {dateTime(e.created_at)}
                {e.author ? ` · ${e.author}` : ''}
                {e.account_type && e.account_type !== 'member' ? ` (${accountLabel[e.account_type].toLowerCase()})` : ''}
                {e.project_name ? ` · ${e.project_name}` : ''}
              </span>
            </div>
          ))
          }
          </QueryState>
        </Card>
      )}
      {handing && <HandoverDialog person={handing} people={people.data ?? []} onClose={() => setHanding(null)} />}
      <EraseDialog
        person={erasing}
        onClose={() => setErasing(null)}
        onDone={() => {
          qc.invalidateQueries({ queryKey: ['admin'] })
          setErasing(null)
        }}
      />
    </div>
  )
}

/** Droit à l'effacement : définitif ; le nom devient « Personne supprimée » partout. */
function EraseDialog({ person, onClose, onDone }: { person: Person | null; onClose: () => void; onDone: () => void }) {
  const [typed, setTyped] = useState('')
  const erase = useMutation({
    mutationFn: () => api.privacy.erase(person!.membership_id, typed),
    onSuccess: (r) => {
      toast.success(tr('Données de {erased} effacées', { erased: r.erased }))
      setTyped('')
    },
  })
  const validate = (): Issue[] =>
    typed === person?.user.name ? [] : [{ field: 'typed', text: tr('Le nom est à retaper tel qu’il est écrit ci-dessus') }]
  return (
    <FormShell
      variant="center"
      open={!!person}
      onClose={onClose}
      title={tr('Effacer {name}', { name: person?.user.name ?? '' })}
      description={tr('Définitif. Son compte, ses accès et ses notifications disparaissent ; son nom est remplacé par « Personne supprimée » dans les projets, échanges et comptes rendus. Le journal des connexions est conservé un an pour la sécurité. Exportez d’abord ses données si la personne les demande.')}
      validate={validate}
      // Confirmation : le nom tapé (l'envoi le refuse sinon)
      onSubmit={() => erase.mutateAsync()}
      onDone={onDone}
      submitLabel={tr('Effacer les données de la personne')}
      destructive
    >
      <Field name="typed" label={tr('Tapez « {name} » pour confirmer', { name: person?.user.name ?? '' })} required>
        {(id, hint, invalid) => <Input id={id} aria-describedby={hint} aria-invalid={invalid} aria-required value={typed} autoComplete="off" onChange={(e) => setTyped(e.target.value)} />}
      </Field>
    </FormShell>
  )
}

function AddMember({ onDone }: { onDone: (p: Person[]) => void }) {
  const [name, setName] = useState('')
  const [email, setEmail] = useState('')
  const [role, setRole] = useState<Role | ''>('')
  const add = useMutation({
    mutationFn: () => api.admin.addMember({ name: name.trim(), email: email.trim(), tenant_role: role || null }),
    onSuccess: (next) => {
      onDone(next)
      toast(tr('{trim} ajouté ; un lien de connexion lui est envoyé', { trim: name.trim() }))
      setName('')
      setEmail('')
      setRole('')
    },
    onError: (e: Error) => toast.error(e.message),
  })
  const valid = name.trim().length >= 2 && /\S+@\S+\.\S+/.test(email)
  const submit = (e: FormEvent) => {
    e.preventDefault()
    if (valid) add.mutate()
  }
  return (
    <form onSubmit={submit} className="flex flex-wrap items-center gap-2 border-t border-line bg-sunken/40 px-5 py-3">
      <Input aria-label={tr('Nom du nouveau membre')} placeholder={tr('Nom')} value={name} onChange={(e) => setName(e.target.value)} className="min-w-40 flex-1" />
      <Input aria-label={tr('Courriel du nouveau membre')} placeholder={tr('Courriel')} type="email" value={email} onChange={(e) => setEmail(e.target.value)} className="min-w-48 flex-1" />
      <Select aria-label={tr('Rôle sur toute l\'organisation')} value={role} onChange={(e) => setRole(e.target.value as Role | '')} className="w-auto min-w-56">
        <option value="">{tr('Lecteur (gratuit)')}</option>
        {tenantRoles.map((r) => (
          <option key={r} value={r}>{r === 'reader' ? tr('Lecture de direction : toute l’organisation, montants compris') : tr('{roleLabel} sur toute l\'organisation', { roleLabel: roleLabel[r] })}</option>
        ))}
      </Select>
      <Button type="submit" size="sm" variant="primary" disabled={!valid || add.isPending}>{tr('Ajouter un membre')}</Button>
    </form>
  )
}
