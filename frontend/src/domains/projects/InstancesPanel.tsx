import { localToday } from '../../lib/format'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { innerTabFor, target, targetsOf } from '../../lib/hashTarget'
import { useEffect, useRef, useState } from 'react'

import { api, type ActionItem, type DecisionOut, type MeetingKind, type ProjectDetail } from '../../api'
import { csvBlob, download } from '../../lib/download'
import { fileName, stem, toCsv } from '../../lib/exports'
import { decisionRows, frDate, kindLabel, kindMeaning, statusLabel } from '../../lib/instances'
import { hashParam, meetingPath, planPath } from '../../lib/router'
import { cn } from '../../lib/cn'
import { Badge } from '../../components/ui/Badge'
import { Button, SectionAction } from '../../components/ui/Button'
import { Card } from '../../components/ui/Card'
import { CodedName, CodeMark } from '../../components/ui/CodeMark'
import { Related } from '../../components/Related'
import { Checkbox, Field, Input, Textarea } from '../../components/ui/Field'
import { FormShell } from '../../components/ui/FormShell'
import { Segmented } from '../../components/ui/Tabs'
import { notifyWithUndo, toast } from '../../components/ui/toast'
import { tr } from '../../lib/i18n'
import { useHidden } from '../../lib/modules'
import { useMe } from '../../lib/session'
import { scrollBehavior } from '../../lib/motion'

const statusTone = { planned: 'accent', held: 'swell', closed: 'calm' } as const

/** Fiche projet : instances (séances), actions en cours et registre des décisions. */
export function InstancesPanel({ project }: { project: ProjectDetail }) {
  const edit = project.access.can_edit
  // Un lien vers une action ou une décision ouvre l'onglet qui la montre (rc.21.1, SG)
  const [tab, setTab] = useState<'meetings' | 'actions' | 'decisions'>(() => innerTabFor(window.location.hash, { action: 'actions', decision: 'decisions' } as const, 'meetings'))
  useEffect(() => {
    const follow = () => {
      const wanted = innerTabFor(window.location.hash, { action: 'actions', decision: 'decisions' } as const, null as never)
      if (wanted) setTab(wanted)
    }
    window.addEventListener('hashchange', follow)
    return () => window.removeEventListener('hashchange', follow)
  }, [])
  const [creating, setCreating] = useState(false)
  const ref = useRef<HTMLDivElement>(null)

  // Arrivée depuis une notification (« #/projets/…?onglet=instances ») : on montre le panneau
  // Une décision désignée par l'adresse (lot SJ, rc.19) ouvre le registre
  useEffect(() => {
    if (hashParam('decision')) {
      setTab('decisions')
      ref.current?.scrollIntoView({ behavior: scrollBehavior(), block: 'start' })
    } else if (hashParam('onglet') === 'instances') {
      setTab('actions')
      ref.current?.scrollIntoView({ behavior: scrollBehavior(), block: 'start' })
    }
  }, [])

  return (
    <div ref={ref} id="instances" className="scroll-mt-4">
    <Card className="flex flex-col">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line px-5 py-3">
        <h2 className="m-0 text-[length:var(--sl-panel-title)] font-display-style">{tr('Instances')}</h2>
        <div className="flex flex-wrap items-center gap-2">
          <Segmented
            label={tr('Instances')}
            value={tab}
            options={[
              ['meetings', tr('Séances')],
              ['actions', tr('Actions')],
              ['decisions', tr('Décisions')],
            ]}
            onChange={setTab}
          />
          {edit && tab === 'meetings' && <SectionAction word={tr('Séance')} full={tr('Nouvelle séance')} onClick={() => setCreating(true)} />}
        </div>
      </div>
      {tab === 'meetings' && <Meetings projectId={project.id} edit={edit} onCreate={() => setCreating(true)} />}
      {tab === 'actions' && <Actions projectId={project.id} edit={edit} />}
      {tab === 'decisions' && <Register project={project} edit={edit} />}
      {edit && creating && <NewMeeting project={project} onClose={() => setCreating(false)} />}
    </Card>
    </div>
  )
}

function Meetings({ projectId, edit, onCreate }: { projectId: string; edit: boolean; onCreate: () => void }) {
  const list = useQuery({ queryKey: ['meetings', projectId], queryFn: () => api.meetings.list(projectId) })
  const now = new Date().toISOString()
  const rows = list.data ?? []
  const upcoming = rows.filter((m) => m.status !== 'closed' && m.scheduled_at >= now.slice(0, 10)).reverse()
  const past = rows.filter((m) => !upcoming.includes(m))
  if (list.isPending) return <p className="m-0 px-5 py-4 text-muted">{tr('Chargement…')}</p>
  if (!rows.length)
    return (
      <div className="flex flex-col items-start gap-2 px-5 py-4">
        <p className="m-0 text-muted">{tr('Aucune séance. Copil, Coproj ou point d\'équipe : l\'ordre du jour et le support se préparent tout seuls à partir du projet.')}</p>
        {edit && (
          <Button size="sm" variant="secondary" onClick={onCreate}>{tr('Préparer une première séance')}</Button>
        )}
      </div>
    )
  const row = (m: (typeof rows)[number]) => (
    <a
      key={m.id}
      href={meetingPath(m.id)}
      className="flex flex-wrap items-center justify-between gap-2 border-t border-line px-5 py-3 text-ink no-underline first:border-t-0 hover:bg-sunken/60"
    >
      <span className="flex min-w-0 flex-col">
        <CodedName code={m.code} name={m.title} fixed className="font-semibold" />
        <span className={cn('text-[length:var(--sl-text-small)] text-muted', m.code && 'pl-[calc(var(--sl-code-width)+0.375rem)]')}>{tr('{frDate} · {decisions} décision{v} · {actions} action{v2}', { frDate: frDate(m.scheduled_at), decisions: m.decisions, v: m.decisions > 1 ? 's' : '', actions: m.actions, v2: m.actions > 1 ? 's' : '' })}</span>
      </span>
      <Badge tone={statusTone[m.status]}>{statusLabel[m.status]}</Badge>
    </a>
  )
  return (
    <div className="flex flex-col">
      {upcoming.length > 0 && <p className="m-0 px-5 pt-3 text-[length:var(--sl-text-min)] font-semibold tracking-wide text-muted uppercase">{tr('À venir')}</p>}
      {upcoming.map(row)}
      {past.length > 0 && <p className="m-0 border-t border-line px-5 pt-3 text-[length:var(--sl-text-min)] font-semibold tracking-wide text-muted uppercase">{tr('Passées')}</p>}
      {past.map(row)}
    </div>
  )
}

/** « Relié à » d'une ligne du registre (E32) : replié, ouvert d'emblée si l'adresse désigne la ligne. */
function Links({ kind, id }: { kind: 'action' | 'decision'; id: string }) {
  const [open, setOpen] = useState(() => targetsOf(window.location.hash).includes(`${kind}-${id}`))
  if (!open) {
    return (
      <button type="button" className="sl-link self-start text-[length:var(--sl-text-small)]" onClick={() => setOpen(true)}>
        {tr('Relié à')}
      </button>
    )
  }
  return <Related kind={kind} id={id} className="mt-1 flex flex-col gap-2 border-t border-line pt-2" />
}

function Actions({ projectId, edit }: { projectId: string; edit: boolean }) {
  const hidden = useHidden(useMe().data)
  const qc = useQueryClient()
  const list = useQuery({ queryKey: ['actions', projectId], queryFn: () => api.actions.list(projectId) })
  const [text, setText] = useState('')
  const [owner, setOwner] = useState('')
  const [due, setDue] = useState('')
  const refresh = () => {
    qc.invalidateQueries({ queryKey: ['actions'] })
    qc.invalidateQueries({ queryKey: ['me', 'actions'] })
    // « À traiter » de la synthèse compte les actions échues (audit A03)
    qc.invalidateQueries({ queryKey: ['project', projectId], exact: true })
  }
  const check = useMutation({
    mutationFn: (v: { a: ActionItem; done: boolean }) => api.actions.patch(v.a.id, { done: v.done }),
    onSuccess: (a, v) => {
      refresh()
      notifyWithUndo(`${v.done ? tr('Faite') : tr('Rouverte')} : ${a.text}`, () => check.mutate({ a, done: !v.done }))
    },
    onError: (e: Error) => toast.error(e.message),
  })
  const toTask = useMutation({
    mutationFn: (a: ActionItem) => api.actions.toTask(a.id),
    onSuccess: (a) => {
      refresh()
      qc.invalidateQueries({ queryKey: ['plan', projectId] })
      qc.invalidateQueries({ queryKey: ['project', projectId] })
      toast.success(tr('Tâche créée dans le planning : {text}', { text: a.text }))
    },
    onError: (e: Error) => toast.error(e.message),
  })
  const add = useMutation({
    mutationFn: () => api.actions.add(projectId, { text: text.trim(), owner_name: owner.trim() || null, due_date: due || null }),
    onSuccess: () => {
      setText('')
      setOwner('')
      setDue('')
      refresh()
    },
    onError: (e: Error) => toast.error(e.message),
  })
  const rows = list.data ?? []
  return (
    <div className="flex flex-col">
      {rows.length === 0 && <p className="m-0 px-5 py-4 text-muted">{tr('Aucune action.')}</p>}
      {rows.map((a) => (
        <div key={a.id} className={cn('flex items-start gap-3 border-t border-line px-5 py-2.5 first:border-t-0', a.done && 'text-muted')} {...target('action', a.id)}>
          <input
            type="checkbox"
            className="mt-1"
            aria-label={`${a.done ? tr('Rouvrir') : tr('Marquer faite')} : ${a.text}`}
            checked={a.done}
            disabled={!a.can_check}
            onChange={(e) => check.mutate({ a, done: e.target.checked })}
          />
          <span className="flex min-w-0 flex-1 flex-col">
            <span className={cn(a.done && 'line-through')}>
              {/* Risque survenu (rc.10) : l'action suit le problème */}
              {a.risk_id && <Badge tone="rough" className="mr-1.5" title={a.risk_label ?? undefined}>{a.risk_code ? tr('Problème {code}', { code: a.risk_code }) : tr('Problème')}</Badge>}
              <CodeMark code={a.code} className="mr-1.5" />
              {a.text}
            </span>
            <span className="text-[length:var(--sl-text-small)] text-muted">
              {a.owner ?? tr('Sans porteur')}
              {a.due_date && (
                <span className={cn(a.late && 'font-semibold text-rough')}> · {a.late ? tr('échue le ') : tr('pour le ')}{frDate(a.due_date, false)}</span>
              )}
              {a.meeting ? ` · ${a.meeting}` : ''}
            </span>
            <Links kind="action" id={a.id} />
          </span>
          {/* Décision du 29 octobre : l'action reste au registre ; elle peut devenir une tâche */}
          {a.task_id ? (
            !hidden.has('planning') && <a href={`${planPath(projectId)}?tache=${a.task_id}`} className="sl-link shrink-0 text-[length:var(--sl-text-small)]">{tr('Tâche du planning')}</a>
          ) : (
            edit &&
            !a.done && (
              <Button size="sm" variant="ghost" className="shrink-0" disabled={toTask.isPending} onClick={() => toTask.mutate(a)}>{tr('En faire une tâche')}</Button>
            )
          )}
        </div>
      ))}
      {edit && (
        <form
          className="flex flex-wrap items-end gap-2 border-t border-line px-5 py-3"
          onSubmit={(e) => {
            e.preventDefault()
            if (text.trim().length >= 3) add.mutate()
          }}
        >
          <Input aria-label={tr('Nouvelle action')} placeholder={tr('Nouvelle action…')} value={text} onChange={(e) => setText(e.target.value)} className="min-w-[200px] flex-1" />
          <Input aria-label={tr('Porteur')} placeholder={tr('Porteur')} value={owner} onChange={(e) => setOwner(e.target.value)} className="w-40" />
          <Input aria-label={tr('Échéance')} type="date" value={due} onChange={(e) => setDue(e.target.value)} className="w-40" />
          <Button size="sm" type="submit" disabled={text.trim().length < 3}>{tr('Ajouter')}</Button>
        </form>
      )}
    </div>
  )
}

function Register({ project, edit }: { project: ProjectDetail; edit: boolean }) {
  const qc = useQueryClient()
  const list = useQuery({ queryKey: ['decisions', project.id], queryFn: () => api.decisions.list(project.id) })
  const [replacing, setReplacing] = useState<DecisionOut | null>(null)
  const [adding, setAdding] = useState(false)
  const rows = list.data ?? []
  const exportCsv = async () => {
    try {
      await api.recordExport('decisions-csv', project.id)
      download(csvBlob(toCsv(decisionRows(rows))), `${fileName(stem('decisions'), project.name, localToday())}.csv`)
    } catch (e) {
      toast.error((e as Error).message)
    }
  }
  return (
    <div className="flex flex-col">
      <div className="flex flex-wrap items-center justify-between gap-2 px-5 pt-3">
        <p className="m-0 text-[length:var(--sl-text-small)] text-muted">{tr('Une décision ne se modifie pas après la séance : elle se remplace par une autre.')}</p>
        <div className="flex gap-2">
          {edit && (
            <Button size="sm" variant="secondary" onClick={() => setAdding(true)}>{tr('Décision hors instance')}</Button>
          )}
          <Button size="sm" variant="ghost" disabled={!rows.length} onClick={() => void exportCsv()}>{tr('Exporter (CSV)')}</Button>
        </div>
      </div>
      {rows.length === 0 && <p className="m-0 px-5 py-4 text-muted">{tr('Aucune décision au registre.')}</p>}
      <ol className="m-0 mt-2 flex list-none flex-col p-0">
        {rows.map((d) => (
          <li key={d.id} className={cn('flex flex-col gap-0.5 border-t border-line px-5 py-2.5', d.replaced && 'text-muted')} {...target('decision', d.id)}>
            <span className={cn(d.replaced && 'line-through')}>
              <CodeMark code={d.code} fixed className="mr-1.5" />
              {d.text}
            </span>
            <span className="flex flex-wrap items-center gap-2 text-[length:var(--sl-text-small)] text-muted">
              {frDate(d.decided_on)} · {d.meeting ?? tr('Hors instance')}
              {d.replaced && <Badge>{tr('Remplacée')}</Badge>}
              {d.replaces_id && <Badge tone="accent">{tr('Remplace une décision')}</Badge>}
              {edit && !d.replaced && d.locked && (
                <button type="button" className="sl-link" onClick={() => setReplacing(d)}>{tr('Remplacer')}</button>
              )}
            </span>
            <Links kind="decision" id={d.id} />
          </li>
        ))}
      </ol>
      {(adding || replacing) && (
        <DecisionDialog
          projectId={project.id}
          replacing={replacing}
          onClose={() => {
            setAdding(false)
            setReplacing(null)
            qc.invalidateQueries({ queryKey: ['decisions', project.id] })
          }}
        />
      )}
    </div>
  )
}

function DecisionDialog({ projectId, replacing, onClose }: { projectId: string; replacing: DecisionOut | null; onClose: () => void }) {
  const [text, setText] = useState('')
  const save = useMutation({
    mutationFn: () => api.decisions.add(projectId, text.trim(), replacing?.id),
    onSuccess: () => {
      toast.success(tr('Décision inscrite au registre'))
    },
  })
  return (
    <FormShell
      variant="side"
      onClose={onClose}
      title={replacing ? tr('Remplacer une décision') : tr('Décision hors instance')}
      description={replacing ? tr('« {text} » restera au registre, marquée « Remplacée ».', { text: replacing.text }) : tr('Prise par courrier, en arbitrage ou en réunion informelle : elle entre au registre, datée d’aujourd’hui.')}
      validate={() => (text.trim().length >= 3 ? [] : [{ field: 'text', text: tr('La décision est à écrire (trois caractères au moins)') }])}
      onSubmit={() => save.mutateAsync()}
      submitLabel={tr('Inscrire au registre')}
    >
      <Field name="text" label={tr('Décision')}>
        {(id, hint, invalid) => <Textarea id={id} aria-describedby={hint} aria-invalid={invalid} rows={3} value={text} onChange={(e) => setText(e.target.value)} />}
      </Field>
    </FormShell>
  )
}

function NewMeeting({ project, onClose }: { project: ProjectDetail; onClose: () => void }) {
  const qc = useQueryClient()
  const people = useQuery({ queryKey: ['directory'], queryFn: api.directory })
  const crew = useQuery({ queryKey: ['crew', project.id], queryFn: () => api.crew.get(project.id) })
  const [kind, setKind] = useState<MeetingKind>('copil')
  const nextWeek = new Date(Date.now() + 7 * 86_400_000)
  const [when, setWhen] = useState(`${nextWeek.toISOString().slice(0, 10)}T14:00`)
  const [location, setLocation] = useState('')
  const [chosen, setChosen] = useState<Set<string>>(new Set())
  const [guests, setGuests] = useState('')
  const crewIds = new Set(
    (crew.data?.members ?? []).filter((m) => m.user && m.account_type !== 'vendor').map((m) => m.user?.id as string),
  )
  const sorted = [...(people.data?.people ?? [])].sort((a, b) => Number(crewIds.has(b.id)) - Number(crewIds.has(a.id)) || a.name.localeCompare(b.name, 'fr'))
  // Par défaut : l'équipage du projet est invité
  useEffect(() => {
    if (crew.data && chosen.size === 0) setChosen(new Set(crewIds))
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [crew.data])
  const create = useMutation({
    mutationFn: () =>
      api.meetings.create(project.id, {
        kind,
        // L'heure saisie est celle du navigateur : on l'envoie avec son fuseau (FUN-004)
        scheduled_at: new Date(when).toISOString(),
        location: location.trim() || undefined,
        participant_ids: [...chosen],
        guests: guests.split(',').map((g) => g.trim()).filter(Boolean),
      }),
    onSuccess: (m) => {
      qc.invalidateQueries({ queryKey: ['meetings', project.id] })
      toast.success(tr('Séance créée : ordre du jour et support sont prêts'))
      window.location.hash = meetingPath(m.id)
    },
  })
  return (
    <FormShell
      variant="center"
      onClose={onClose}
      title={tr('Nouvelle séance')}
      description={kindMeaning[kind]}
      validate={() => (when ? [] : [{ field: 'scheduled_at', text: tr('La date et l’heure sont à renseigner') }])}
      onSubmit={() => create.mutateAsync()}
      submitLabel={tr('Créer la séance')}
    >
      <Segmented
        label={tr('Type de séance')}
        value={kind}
        options={(['copil', 'coproj', 'team'] as const).map((k) => [k, kindLabel[k]] as const)}
        onChange={setKind}
      />
      <div className="grid gap-3 sm:grid-cols-2">
        <Field name="scheduled_at" label={tr('Date et heure')}>{(id, hint, invalid) => <Input id={id} aria-describedby={hint} aria-invalid={invalid} type="datetime-local" value={when} onChange={(e) => setWhen(e.target.value)} />}</Field>
        <Field name="location" label={tr('Lieu')}>{(id) => <Input id={id} placeholder={tr('Salle du conseil, visio…')} value={location} onChange={(e) => setLocation(e.target.value)} />}</Field>
      </div>
      <fieldset className="m-0 flex flex-col gap-1 border-0 p-0">
        <legend className="mb-1 font-medium">{tr('Participants')}</legend>
        <div className="flex max-h-56 flex-col overflow-y-auto rounded-ui-sm border border-line px-3">
          {sorted.map((u) => (
            <Checkbox
              key={u.id}
              checked={chosen.has(u.id)}
              onChange={(on) =>
                setChosen((prev) => {
                  const next = new Set(prev)
                  if (on) next.add(u.id)
                  else next.delete(u.id)
                  return next
                })
              }
              label={
                <>
                  {u.name}
                  {crewIds.has(u.id) && <span className="text-[length:var(--sl-text-min)] text-muted"> · {tr('équipe')}</span>}
                </>
              }
            />
          ))}
        </div>
        <span className="text-[length:var(--sl-text-small)] text-muted">{tr('Chacun reçoit une invitation ; une personne sans accès au projet ne peut pas être invitée.')}</span>
      </fieldset>
      <Field name="guests" label={tr('Participants extérieurs')} hint={tr('Noms séparés par des virgules (élus, partenaires…)')}>
        {(id, hint) => <Input id={id} aria-describedby={hint} value={guests} onChange={(e) => setGuests(e.target.value)} />}
      </Field>
    </FormShell>
  )
}


