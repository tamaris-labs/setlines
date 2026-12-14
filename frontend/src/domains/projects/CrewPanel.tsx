import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'

import { api, type Crew, type CrewMember, type Invite, type ProjectDetail, type Role } from '../../api'
import { accountLabel, roleLabel, rolesFor, visibilityLabel, visibilityMeaning } from '../../lib/access'
import type { Issue } from '../../lib/apiError'
import { day } from '../../lib/format'
import { inMonths, useMe } from '../../lib/session'
import { DiscussButton } from '../../components/DiscussButton'
import { Badge } from '../../components/ui/Badge'
import { Button } from '../../components/ui/Button'
import { Card } from '../../components/ui/Card'
import { Combobox } from '../../components/ui/Combobox'
import { Checkbox, Field, Input, Select } from '../../components/ui/Field'
import { FormShell } from '../../components/ui/FormShell'
import { Segmented } from '../../components/ui/Tabs'
import { askConfirm } from '../../components/ui/confirm'
import { notifyWithUndo, toast } from '../../components/ui/toast'
import { tr } from '../../lib/i18n'

/** Équipage du projet (Crew) : qui a un rôle, d'où il vient, et les extérieurs invités. */
export function CrewPanel({ project }: { project: ProjectDetail }) {
  const qc = useQueryClient()
  const crew = useQuery({ queryKey: ['crew', project.id], queryFn: () => api.crew.get(project.id) })
  const [inviting, setInviting] = useState(false)
  const refresh = (next: Crew) => {
    qc.setQueryData(['crew', project.id], next)
    qc.invalidateQueries({ queryKey: ['activity', project.id] })
    // Le responsable affiché suit le rôle donné (C26) : la fiche et la liste se relisent
    qc.invalidateQueries({ queryKey: ['project', project.id] })
    qc.invalidateQueries({ queryKey: ['projects'] })
  }
  const restore = useMutation({
    mutationFn: (m: CrewMember) =>
      api.crew.add(project.id, m.user ? { user_id: m.user.id, role: m.role } : { team_id: m.team!.id, role: m.role }),
    onSuccess: (next, m) => {
      refresh(next)
      toast(tr('{v} remis dans l’équipe', { v: m.user?.name ?? m.team?.name }))
    },
    onError: (e: Error) => toast.error(e.message),
  })
  const remove = useMutation({
    mutationFn: (m: CrewMember) => api.crew.remove(project.id, m.assignment_id),
    onSuccess: (next, m) => {
      refresh(next)
      notifyWithUndo(tr('{v} retiré de l’équipe', { v: m.user?.name ?? m.team?.name }), () => restore.mutate(m))
    },
    onError: (e: Error) => toast.error(e.message),
  })
  /** Retirer un membre (B-39) : la confirmation nomme la personne, son rôle et ses tâches attribuées */
  const askRemove = async (m: CrewMember) => {
    let tasks: number | null = null
    if (m.user) {
      const id = m.user.id
      try {
        const plan = await qc.fetchQuery({ queryKey: ['plan', project.id], queryFn: () => api.plan.get(project.id) })
        tasks = plan.tasks.filter((t) => t.assignee_id === id).length
      } catch {
        tasks = null
      }
    }
    const ok = await askConfirm(
      m.user ? tr('Retirer {name} de l’équipe ?', { name: m.user.name }) : tr('Retirer l’équipe {name} ?', { name: m.team?.name }),
      removalText(m, project.name, tasks),
      tr('Retirer'),
    )
    if (ok) remove.mutate(m)
  }

  const data = crew.data
  const here = data?.members.filter((m) => m.source === 'Ce projet') ?? []
  const above = data?.members.filter((m) => m.source !== 'Ce projet') ?? []

  return (
    <Card className="flex flex-col">
      <div className="flex items-center justify-between gap-3 border-b border-line px-5 py-3">
        <h2 className="m-0 text-[length:var(--sl-panel-title)] font-display-style">{tr('Équipe et droits')}</h2>
        <span className="text-muted" title={visibilityMeaning[project.visibility]}>
          {visibilityLabel[project.visibility]}
        </span>
      </div>
      {crew.isPending && <p className="m-0 px-5 py-4 text-muted">{tr('Chargement…')}</p>}
      {crew.isError && <p className="m-0 px-5 py-4 text-muted">{(crew.error as Error).message}</p>}
      {data && (
        <>
          {here.length === 0 && <p className="m-0 px-5 py-3 text-muted">{tr('Personne n\'a encore de rôle propre à ce projet.')}</p>}
          {here.map((m) => (
            <MemberRow key={m.assignment_id} m={m} onRemove={() => void askRemove(m)} />
          ))}
          {above.length > 0 && (
            <details className="border-t border-line">
              <summary className="cursor-pointer px-5 py-2.5 text-muted">{tr('{length} rôle{v} hérité{v2} des niveaux supérieurs', { length: above.length, v: above.length > 1 ? 's' : '', v2: above.length > 1 ? 's' : '' })}</summary>
              {above.map((m) => (
                <MemberRow key={m.assignment_id} m={m} />
              ))}
            </details>
          )}
          {data.companies.length > 0 && (
            <div className="flex flex-col gap-1 border-t border-line px-5 py-3">
              <span className="text-[length:var(--sl-text-small)] text-muted">{tr('Tâches confiées')}</span>
              {data.companies.map((c) => (
                <span key={c.company.id}>{tr('{name} · {length} tâche{v}', { name: c.company.name, length: c.task_ids.length, v: c.task_ids.length > 1 ? 's' : '' })}</span>
              ))}
            </div>
          )}
          {data.can_manage && (
            <div className="flex flex-col gap-3 border-t border-line bg-sunken/40 px-5 py-3">
              <AddMember projectId={project.id} onDone={refresh} />
              <Button size="sm" onClick={() => setInviting(true)} className="self-start">{tr('Inviter un extérieur (partenaire, prestataire)')}</Button>
            </div>
          )}
          <InviteDialog project={project} open={inviting} onOpenChange={setInviting} onDone={refresh} />
        </>
      )}
    </Card>
  )
}

/**
 * Ce que perd un membre retiré (B-39, d'après `crew.remove_from_crew`) : son rôle sur ce projet,
 * donc l'accès s'il n'en a pas d'autre. Ses tâches attribuées ne bougent pas : elles restent à son nom.
 */
export function removalText(m: Pick<CrewMember, 'user' | 'team' | 'role'>, project: string, tasks: number | null): string {
  const role = roleLabel[m.role].toLowerCase()
  const access = m.user
    ? tr('{name} perd son rôle de {role} sur « {project} ». Sans autre accès (rôle hérité, visibilité du projet), le projet lui devient introuvable.', { name: m.user.name, role, project })
    : tr('Les membres de l’équipe {name} perdent leur rôle de {role} sur « {project} », sauf s’ils ont un autre accès.', { name: m.team?.name, role, project })
  const owned =
    tasks === null
      ? ''
      : tasks === 0
        ? tr('Aucune tâche ne lui est attribuée.')
        : tasks === 1
          ? tr('Une tâche attribuée reste à son nom : réattribuez-la si besoin.')
          : tr('{n} tâches attribuées restent à son nom : réattribuez-les si besoin.', { n: tasks })
  return [access, owned, tr('Vous pourrez annuler juste après.')].filter(Boolean).join(' ')
}

function MemberRow({ m, onRemove }: { m: CrewMember; onRemove?: () => void }) {
  const me = useMe().data
  const external = m.account_type === 'guest' || m.account_type === 'vendor'
  return (
    <div className="flex items-center gap-3 border-t border-line px-5 py-2.5 first:border-t-0">
      <div className="flex min-w-0 flex-1 flex-col gap-0.5">
        <span className="flex flex-wrap items-center gap-1.5">
          <span className="truncate font-medium">{m.user?.name ?? tr('Équipe {name}', { name: m.team?.name })}</span>
          {external && m.account_type && (
            <Badge tone={m.account_type === 'vendor' ? 'swell' : 'accent'}>
              {accountLabel[m.account_type]}
              {m.company ? ` · ${m.company.name}` : ''}
            </Badge>
          )}
        </span>
        <span className="text-[length:var(--sl-text-small)] text-muted">
          {m.business_referent ? tr('Référent métier') : roleLabel[m.role]}
          {m.source !== 'Ce projet' ? ` · ${m.source}` : ''}
          {m.expires_on ? tr(' · jusqu\'au {day}', { day: day(m.expires_on) }) : ''}
        </span>
      </div>
      {/* Discuter avec une personne (lot DK) : l'équipage n'est montré qu'à qui lit le projet,
          jamais à un prestataire ; le bouton ne s'affiche qu'en mode délégué, pour un membre */}
      {m.user && me?.user.id !== m.user.id && <DiscussButton kind="person" id={m.user.id} label={tr('Discuter')} />}
      {m.removable && onRemove && (
        <Button size="sm" variant="ghost" aria-label={tr('Retirer {v} de l’équipe', { v: m.user?.name ?? m.team?.name })} onClick={onRemove}>
          ×
        </Button>
      )}
    </div>
  )
}

const memberRoles: Role[] = ['reader', 'contributor', 'manager']

function AddMember({ projectId, onDone }: { projectId: string; onDone: (c: Crew) => void }) {
  const me = useMe()
  const directory = useQuery({ queryKey: ['directory'], queryFn: api.directory, enabled: Boolean(me.data?.is_member) })
  const [who, setWho] = useState('')
  const [role, setRole] = useState<Role>('contributor')
  const add = useMutation({
    mutationFn: () => {
      const [kind, id] = who.split(':')
      return api.crew.add(projectId, kind === 'team' ? { team_id: id, role } : { user_id: id, role })
    },
    onSuccess: (next) => {
      onDone(next)
      setWho('')
      toast(tr('Équipe mise à jour'))
    },
    onError: (e: Error) => toast.error(e.message),
  })
  if (!me.data?.is_member) return null
  const submit = (e: FormEvent) => {
    e.preventDefault()
    if (who) add.mutate()
  }
  return (
    <form onSubmit={submit} className="flex flex-wrap items-center gap-2">
      <Combobox
        aria-label={tr('Personne ou équipe')}
        value={who}
        onChange={setWho}
        placeholder={tr('Ajouter une personne ou une équipe…')}
        options={[
          ...(directory.data?.teams ?? []).map((t) => ({ id: `team:${t.id}`, label: tr('Équipe {name}', { name: t.name }), group: tr('Équipes') })),
          ...(directory.data?.people ?? []).map((u) => ({ id: `user:${u.id}`, label: u.name, hint: u.title ?? undefined, group: tr('Personnes') })),
        ]}
        recentKey="crew-member"
        className="min-w-44 flex-1"
      />
      <Select aria-label={tr('Rôle')} value={role} onChange={(e) => setRole(e.target.value as Role)} className="w-auto">
        {memberRoles.map((r) => (
          <option key={r} value={r}>
            {roleLabel[r]}
          </option>
        ))}
      </Select>
      <Button type="submit" size="sm" variant="primary" disabled={!who || add.isPending}>{tr('Ajouter la personne')}</Button>
    </form>
  )
}

const kinds = [
  ['vendor', tr('Prestataire')],
  ['guest', tr('Invité')],
] as const

function InviteDialog({
  project,
  open,
  onOpenChange,
  onDone,
}: {
  project: ProjectDetail
  open: boolean
  onOpenChange: (o: boolean) => void
  onDone: (c: Crew) => void
}) {
  const plan = useQuery({ queryKey: ['plan', project.id], queryFn: () => api.plan.get(project.id), enabled: open })
  const [form, setForm] = useState<Invite>({
    email: '',
    name: '',
    account_type: 'vendor',
    company_name: '',
    role: 'contributor',
    expires_on: inMonths(6),
    task_ids: [],
  })
  const [link, setLink] = useState<string | null>(null)
  const set = (patch: Partial<Invite>) => setForm((f) => ({ ...f, ...patch }))
  const invite = useMutation({
    mutationFn: () => api.crew.invite(project.id, form),
    onSuccess: (result) => {
      onDone(result.crew)
      toast(tr('Invitation envoyée à {name}', { name: form.name }))
      if (result.link) setLink(result.link)
      else onOpenChange(false)
    },
  })
  const tasks = (plan.data?.tasks ?? []).filter((t) => t.kind === 'task')
  const check = (): Issue[] => [
    ...(form.name.trim().length < 2 ? [{ field: 'name', text: tr('Le nom est à renseigner') }] : []),
    ...(!/\S+@\S+\.\S+/.test(form.email) ? [{ field: 'email', text: tr('Le courriel est à renseigner, sous la forme nom@domaine.fr') }] : []),
    ...(form.company_name.trim().length < 2 ? [{ field: 'company_name', text: tr('L’entreprise ou la structure est à renseigner') }] : []),
  ]
  const roles = rolesFor[form.account_type].filter((r) => r !== 'pilot' && r !== 'admin')
  const close = () => {
    onOpenChange(false)
    setLink(null)
  }
  const title = tr('Inviter un extérieur')
  const description = tr('Accès limité à « {name} », jusqu\'à une date de fin. Ni portefeuille, ni recherche globale, ni export.', { name: project.name })

  if (link)
    return (
      <FormShell
        variant="center"
        open={open}
        onClose={close}
        title={title}
        description={description}
        dirty={false}
        cancelLabel={tr('Terminer')}
        extra={
          <Button
            onClick={() => {
              void navigator.clipboard?.writeText(link)
              toast(tr('Lien copié'))
            }}
          >
            {tr('Copier le lien')}
          </Button>
        }
      >
        <p className="m-0">{tr('Démonstration : sans messagerie configurée, voici le lien de connexion qui serait envoyé à {name}.', { name: form.name })}</p>
        <Input readOnly value={link} onFocus={(e) => e.currentTarget.select()} aria-label={tr('Lien de connexion')} />
      </FormShell>
    )
  return (
    <FormShell
      variant="center"
      open={open}
      onClose={close}
      title={title}
      description={description}
      validate={check}
      onSubmit={() => invite.mutateAsync()}
      onDone={() => {}}
      submitLabel={tr('Inviter la personne')}
    >
      <Segmented
        label={tr('Type de compte')}
        value={form.account_type}
        options={kinds}
        onChange={(account_type) => set({ account_type, role: account_type === 'vendor' ? 'contributor' : 'reader', task_ids: [] })}
      />
      <p className="m-0 text-[length:var(--sl-text-small)] text-muted">
        {form.account_type === 'vendor'
          ? tr('Le prestataire voit les tâches confiées à son entreprise et les jalons ; jamais les budgets ni les risques.')
          : tr('Partenaire, AMO, élu, co-financeur : il peut aller jusqu’à Responsable du projet.')}
      </p>
      <div className="grid gap-3 sm:grid-cols-2">
        <Field name="name" label={tr('Nom')}>{(id, hint, invalid) => <Input id={id} aria-describedby={hint} aria-invalid={invalid} value={form.name} onChange={(e) => set({ name: e.target.value })} />}</Field>
        <Field name="email" label={tr('Courriel')}>{(id, hint, invalid) => <Input id={id} aria-describedby={hint} aria-invalid={invalid} type="email" value={form.email} onChange={(e) => set({ email: e.target.value })} />}</Field>
        <Field name="company_name" label={form.account_type === 'vendor' ? tr('Entreprise') : tr('Structure')}>
          {(id, hint, invalid) => <Input id={id} aria-describedby={hint} aria-invalid={invalid} value={form.company_name} onChange={(e) => set({ company_name: e.target.value })} />}
        </Field>
        <Field name="role" label={tr('Rôle sur ce projet')}>
          {(id) => (
            <Select id={id} value={form.role} onChange={(e) => set({ role: e.target.value as Role })}>
              {roles.map((r) => (
                <option key={r} value={r}>
                  {roleLabel[r]}
                </option>
              ))}
            </Select>
          )}
        </Field>
        <Field name="expires_on" label={tr('Fin d\'accès')} hint={tr('Obligatoire pour un extérieur')}>
          {(id, hint, invalid) => <Input id={id} aria-describedby={hint} aria-invalid={invalid} type="date" value={form.expires_on} onChange={(e) => set({ expires_on: e.target.value })} />}
        </Field>
      </div>
      {form.account_type === 'vendor' && tasks.length > 0 && (
        <fieldset className="m-0 flex flex-col gap-1 rounded-ui-sm border border-line p-3">
          <legend className="px-1 font-medium">{tr('Tâches confiées à cette entreprise')}</legend>
          {tasks.map((t) => (
            <Checkbox
              key={t.id}
              checked={form.task_ids.includes(t.id)}
              onChange={(on) => set({ task_ids: on ? [...form.task_ids, t.id] : form.task_ids.filter((x) => x !== t.id) })}
              label={
                <>
                  {t.name}
                  {t.company_id && <span className="text-[length:var(--sl-text-small)] text-muted"> {tr('(déjà confiée)')}</span>}
                </>
              }
            />
          ))}
        </fieldset>
      )}
    </FormShell>
  )
}
