/**
 * Agile à l'échelle (0.6.6) : activer, régler ou couper l'option d'un programme (maquette
 * « Activer Agile à l'échelle sur un programme »). Ouvert depuis le menu « … » de la fiche du
 * programme (ProjectMenu), ou depuis l'onglet Incréments. Couper ne supprime rien.
 */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'

import { api, type ProjectDetail } from '../../api'
import { agileApi, type ScaleOut } from '../../api/agile'
import { Button } from '../../components/ui/Button'
import { askConfirm } from '../../components/ui/confirm'
import { FormShell } from '../../components/ui/FormShell'
import { notifyError } from '../../lib/apiError'
import { Checkbox, Field, Input, Select } from '../../components/ui/Field'
import { Menu, MenuContent, MenuItem, MenuTrigger } from '../../components/ui/Menu'
import { ActionsIcon } from '../../components/ui/PageActions'
import { toast } from '../../components/ui/toast'
import { day, localToday, nextMonday } from '../../lib/format'
import { tr } from '../../lib/i18n'
import { incrementEnd, teamMethod } from '../../lib/scale'
import { AttachProgram } from './AttachProgram'

export const scaleKey = (projectId: string, incrementId: string | null = null) => ['scale', projectId, incrementId]

/** Un projet qui a déjà son travail (planning, budget, avancement) ne devient pas programme. */
const ownWork = (p: ProjectDetail) => p.has_plan || Boolean(p.budget_planned) || Boolean(p.budget_committed) || Boolean(p.progress)

/**
 * Menu « … » d'un projet : « Agile à l'échelle » pour un programme (0.6.6), « Rattacher à un
 * programme… » pour qui modifie le projet (0.6.9, § 12.44), « Convertir en programme » pour un
 * projet (0.8.2 ; le serveur redit le motif d'un refus). Sans entrée, pas de menu.
 */
export function ProjectMenu({ project, scale, attach }: { project: ProjectDetail; scale: boolean; attach: boolean }) {
  const qc = useQueryClient()
  const [open, setOpen] = useState<'scale' | 'attach' | null>(null)
  const transform = useMutation({
    mutationFn: () => api.project.makeProgramme(project.id),
    onSuccess: (out) => {
      qc.setQueryData(['project', project.id], out)
      void qc.invalidateQueries()
      toast.success(tr('« {name} » est devenu un programme : ajoutez-lui ses projets', { name: out.name }))
    },
    onError: notifyError,
  })
  const toProgramme = attach && project.kind !== 'program'
  if (!scale && !attach) return null
  const askTransform = async () => {
    if (ownWork(project)) {
      toast.info(tr('« {name} » a déjà son planning, son budget ou son avancement : un programme ne fait sa synthèse que de ses sous-projets. Rattachez-le plutôt à un programme.', { name: project.name }))
      return
    }
    const ok = await askConfirm(
      tr('Convertir « {name} » en programme ?', { name: project.name }),
      tr('Il garde son nom, ses dates, son équipe et son portefeuille. Sa synthèse, son avancement et ses montants viendront ensuite de ses sous-projets.'),
      tr('Convertir'),
    )
    if (ok) transform.mutate()
  }
  const label = project.kind === 'program' ? tr('Autres actions du programme') : tr('Autres actions du projet')
  return (
    <>
      <Menu>
        <MenuTrigger asChild>
          <Button size="icon" variant="ghost" aria-label={label} title={label}>
            <ActionsIcon />
          </Button>
        </MenuTrigger>
        <MenuContent>
          {scale && <MenuItem onSelect={() => setOpen('scale')}>{project.agile_scale ? tr('Agile à l’échelle : régler…') : tr('Agile à l’échelle…')}</MenuItem>}
          {attach && <MenuItem onSelect={() => setOpen('attach')}>{tr('Rattacher à un programme…')}</MenuItem>}
          {toProgramme && <MenuItem onSelect={() => void askTransform()}>{tr('Convertir en programme…')}</MenuItem>}
        </MenuContent>
      </Menu>
      {open === 'scale' && <ScaleSettings project={project} open onOpenChange={(o) => setOpen(o ? 'scale' : null)} />}
      {open === 'attach' && <AttachProgram project={project} open onOpenChange={(o) => setOpen(o ? 'attach' : null)} />}
    </>
  )
}

type Form = { start: string; count: number; weeks: number; ip: boolean; excluded: Set<string> }

function initial(s: ScaleOut | undefined): Form {
  const off = (s?.off_cadence ?? []).filter((t) => t.method === 'scrum' || t.method === 'kanban').map((t) => t.id)
  return {
    start: s?.cadence_start ?? nextMonday(localToday()),
    count: s?.iteration_count ?? 5,
    weeks: s?.iteration_weeks ?? 2,
    ip: s?.ip_iteration ?? true,
    excluded: new Set(s?.enabled ? off : []),
  }
}

/** Panneau d'activation et de réglage ; sans option possible, il dit pourquoi, sans l'action. */
export function ScaleSettings({ project: p, open, onOpenChange }: { project: ProjectDetail; open: boolean; onOpenChange: (open: boolean) => void }) {
  const qc = useQueryClient()
  const scale = useQuery({ queryKey: scaleKey(p.id), queryFn: () => agileApi.scale.get(p.id) })
  const title = tr('Agile à l’échelle · {name}', { name: p.name })
  const close = () => onOpenChange(false)
  // Sans option possible, la fenêtre le dit, sans bouton plein
  const status = scale.isPending
    ? <p className="m-0 text-muted">{tr('Chargement…')}</p>
    : scale.data && !scale.data.available
      ? <p role="status" className="m-0">{tr(scale.data.reason ?? '')}</p>
      : scale.data && !scale.data.can_edit
        ? <p role="status" className="m-0">{tr('Seul le gestionnaire du programme règle cette option.')}</p>
        : null
  if (status)
    return (
      <FormShell variant="side" open={open} onClose={close} title={title}>
        {status}
      </FormShell>
    )
  return (
    <ScaleForm
      open={open}
      title={title}
      project={p}
      scale={scale.data}
      onDone={(out) => {
        qc.setQueryData(scaleKey(p.id), out)
        qc.invalidateQueries({ queryKey: ['scale', p.id] })
        qc.invalidateQueries({ queryKey: ['project', p.id] })
      }}
      onCancel={close}
    />
  )
}

function ScaleForm({ open, title, project: p, scale, onDone, onCancel }: { open: boolean; title: string; project: ProjectDetail; scale: ScaleOut | undefined; onDone: (s: ScaleOut) => void; onCancel: () => void }) {
  const [f, setF] = useState<Form>(() => initial(scale))
  const enabled = Boolean(scale?.enabled)
  const planned = enabled && Boolean(scale?.increments.length)
  const save = useMutation({
    mutationFn: (on: boolean) =>
      agileApi.scale.set(p.id, on ? { enabled: true, cadence_start: f.start, iteration_count: f.count, iteration_weeks: f.weeks, ip_iteration: f.ip, excluded: [...f.excluded] } : { enabled: false }),
    onSuccess: (out, on) => {
      toast.success(on ? (enabled ? tr('Cadence réglée') : tr('Agile à l’échelle activé')) : tr('Agile à l’échelle coupé'))
      onDone(out)
    },
  })
  const cut = async () => {
    if (await askConfirm(tr('Couper Agile à l’échelle ?'), tr('Le programme quitte la cadence commune ; ses incréments, ses sprints et ses stories restent. Vous pourrez la rétablir.'), tr('Couper l’option'))) {
      await save.mutateAsync(false).then(onCancel, notifyError)
    }
  }
  const children = p.children.filter((c) => !c.masked)
  const follows = children.filter((c) => c.method === 'scrum' || c.method === 'kanban')
  const outside = children.filter((c) => c.method !== 'scrum' && c.method !== 'kanban')
  const toggle = (id: string, on: boolean) =>
    setF((x) => {
      const excluded = new Set(x.excluded)
      if (on) excluded.delete(id)
      else excluded.add(id)
      return { ...x, excluded }
    })
  return (
    <FormShell
      variant="side"
      open={open}
      onClose={onCancel}
      title={title}
      validate={() => (f.start ? [] : [{ field: 'cadence_start', text: tr('La date de début est à renseigner') }])}
      onSubmit={() => save.mutateAsync(true)}
      onDone={onCancel}
      submitLabel={enabled ? tr('Enregistrer la cadence') : tr('Activer l’Agile à l’échelle')}
      danger={enabled ? { label: tr('Couper l’option'), onClick: () => void cut() } : undefined}
    >
      <p className="m-0">{tr('Les équipes de ce programme avancent sur un calendrier commun : des incréments de quelques mois, découpés en itérations. Sans cette option, rien ne change pour le programme.')}</p>
      <h3 className="m-0 text-[length:var(--sl-text-small)] font-semibold">{tr('Cadence')}</h3>
      <div className="grid grid-cols-2 gap-3 max-sm:grid-cols-1">
        <Field name="cadence_start" label={tr('Début du premier incrément')} hint={planned ? tr('Fixé : le premier incrément est planifié.') : undefined}>
          {(id, d, invalid) => <Input id={id} aria-describedby={d} aria-invalid={invalid} type="date" value={f.start} disabled={planned} onChange={(e) => setF({ ...f, start: e.target.value })} />}
        </Field>
        <Field label={tr('Itérations par incrément')}>
          {(id, d) => (
            <Select id={id} aria-describedby={d} value={f.count} onChange={(e) => setF({ ...f, count: Number(e.target.value) })}>
              {[4, 5, 6].map((n) => <option key={n} value={n}>{n}</option>)}
            </Select>
          )}
        </Field>
        <Field label={tr('Durée d’une itération')}>
          {(id, d) => (
            <Select id={id} aria-describedby={d} value={f.weeks} onChange={(e) => setF({ ...f, weeks: Number(e.target.value) })}>
              <option value={2}>{tr('2 semaines')}</option>
              <option value={3}>{tr('3 semaines')}</option>
            </Select>
          )}
        </Field>
        <div className="self-end">
          <Checkbox name="ip_iteration" checked={f.ip} onChange={(ip) => setF({ ...f, ip })} label={tr('Itération « innovation et planification » à la fin')} />
        </div>
      </div>
      {f.start && (
        <p className="m-0 text-[length:var(--sl-text-small)] text-muted">
          {tr('Premier incrément : {start} → {end}. Les suivants s’enchaînent avec ces réglages.', { start: day(f.start, false), end: day(incrementEnd(f.start, f.count, f.weeks, f.ip), false) })}
        </p>
      )}
      <fieldset className="m-0 flex flex-col gap-1 border-0 p-0">
        <legend className="mb-1.5 font-semibold">{tr('Projets du programme qui suivent la cadence')}</legend>
        {follows.map((c) => (
          <Checkbox
            key={c.id}
            checked={!f.excluded.has(c.id)}
            onChange={(on) => toggle(c.id, on)}
            label={<>{c.name} <span className="text-muted">· {c.method === 'kanban' ? tr('Kanban, sans sprint') : 'Scrum'}</span></>}
          />
        ))}
        {outside.map((c) => (
          <p key={c.id} className="m-0 flex min-h-[var(--sl-target-min)] items-center text-muted">
            {tr('{name} · {method} : reste hors cadence', { name: c.name, method: teamMethod(c.method) })}
          </p>
        ))}
        {children.length === 0 && <p className="m-0 text-muted">{tr('Ce programme n’a pas encore de projet.')}</p>}
      </fieldset>
      <p className="m-0 rounded-ui bg-sunken px-3 py-2.5 text-[length:var(--sl-text-small)]">
        {tr('Les sprints passés ne bougent pas. Un sprint à venir hors des dates d’une itération est signalé « non aligné », jamais déplacé d’office.')}
      </p>
    </FormShell>
  )
}
