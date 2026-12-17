import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Suspense, useEffect, useState } from 'react'
import { IconCheck } from '@tabler/icons-react'

import { api, type AssignmentOut } from '../api'
import { notifyError } from '../lib/apiError'
import { cn } from '../lib/cn'
import { day, pct } from '../lib/format'
import { storePlan } from '../lib/planCache'
import { planPath, projectPath } from '../lib/router'
import { LabelChips, LabelDialog } from './Marks'
import { DiscussButton } from './DiscussButton'
import { TaskCodeRefs } from './TaskCodeRefs'
import { TaskLines } from './TaskLines'
import { ThreadPanel } from './ThreadPanel'
import { TimePanel } from './TimePanel'
import { WorkThread } from './WorkThread'
import { Related } from './Related'
import { Button, linkButton } from './ui/Button'
import { RichText } from './ui/RichText'
import { RichTextEditor } from './ui/RichTextEditor'
import { Dialog, DialogContent } from './ui/Dialog'
import { Combobox } from './ui/Combobox'
import { Checkbox } from './ui/Field'
import { toast } from './ui/toast'
import { SavedMark } from './ui/SavedMark'
import { useMobile } from '../lib/breakpoint'
import { useDevLinksShown } from '../lib/connectors'
import { useHidden } from '../lib/modules'
import { useMe } from '../lib/session'
import { percentText, tr } from '../lib/i18n'
import { pro } from '../lib/extensions'

export interface SheetTask {
  id: string
  name: string
  projectId: string
  project?: string
  progress: number
  start?: string | null
  end?: string | null
  /** Pourquoi elle est à moi : « vous », une équipe, « votre entreprise » */
  via?: string
  /** Nature de l'élément : les temps ne se saisissent que sur une tâche (pas un jalon ni une story) */
  kind?: string
  /** Code court (1.2.0), devant le titre de la fiche */
  code?: string | null
  /** Faux : tâche à échéance seule (1.2.0) */
  has_start?: boolean
}

const STEPS = [0, 25, 50, 75, 100]
/** Part d'une personne sur une tâche (0.4.2), par pas de 5 % comme la quotité */
const SHARES = Array.from({ length: 20 }, (_, i) => 100 - i * 5)

/**
 * Fiche de tâche commune à Mon travail, au Gantt et au Kanban : avancement précis, échanges et
 * documents. Sur téléphone, c'est le seul moyen de donner un pourcentage (la colonne
 * d'avancement du Gantt y est masquée ; audit du 28 octobre, UI-003).
 */
export function TaskSheet({ task, canUpdate, canEdit = false, onClose, inPlanning = false }: { task: SheetTask | null; canUpdate: boolean; canEdit?: boolean; onClose: () => void; inPlanning?: boolean }) {
  const hidden = useHidden(useMe().data)
  const devLinks = useDevLinksShown()
  const qc = useQueryClient()
  const time = !useHidden(useMe().data).has('time')
  const [value, setValue] = useState(task?.progress ?? 0)
  // Avancement enregistré : la référence du bouton « Enregistrer » et de « Annuler »
  const [base, setBase] = useState(task?.progress ?? 0)
  useEffect(() => {
    setValue(task?.progress ?? 0)
    setBase(task?.progress ?? 0)
  }, [task?.id, task?.progress])
  // La tâche voyage avec la mutation : « Annuler » marche même après la fermeture de la fiche
  type Change = { projectId: string; id: string; name: string; progress: number; before: number }
  const save = useMutation({
    mutationFn: (v: Change) => api.plan.apply(v.projectId, { updates: [{ id: v.id, progress: v.progress }], add_dependencies: [], remove_dependencies: [], label: tr('Avancement') }),
    onSuccess: (_, v) => {
      qc.invalidateQueries({ queryKey: ['plan', v.projectId] })
      qc.invalidateQueries({ queryKey: ['me', 'work'] })
      qc.invalidateQueries({ queryKey: ['project', v.projectId] })
      qc.invalidateQueries({ queryKey: ['thread', v.id] })
      qc.invalidateQueries({ queryKey: ['time', v.id] })
      if (v.id === task?.id) {
        setBase(v.progress)
        setValue(v.progress)
      }
      // La fiche est une fenêtre : « Annuler » y est proposé sur place (une notification
      // derrière la fenêtre ne serait pas cliquable)
      setLast(v)
      toast.success(`${v.name} : ${pct(v.progress)}`)
    },
    onError: (e: Error) => toast.error(e.message),
  })
  const [last, setLast] = useState<{ projectId: string; id: string; name: string; progress: number; before: number } | null>(null)
  useEffect(() => setLast(null), [task?.id])
  const dirty = task !== null && value !== base
  const mobile = useMobile()
  const description = task ? [task.project, task.start && task.end ? (task.has_start === false ? tr('échéance le {day}', { day: day(task.end) }) : tr('du {day} au {day2}', { day: day(task.start, false), day2: day(task.end) })) : null, task.via ? tr('confiée à {via}', { via: task.via }) : null].filter(Boolean).join(' · ') : ''
  const progress = task && (
          <section aria-label={tr('Avancement')} className="flex flex-col gap-3 border-b border-line px-5 py-4 max-lg:px-4">
            <div className="flex items-baseline justify-between gap-3">
              <span className="font-semibold">{tr('Avancement')}</span>
              <span className="font-data text-[1.4em] font-semibold">{pct(value)}</span>
            </div>
            {canUpdate ? (
              <>
                <input
                  type="range"
                  min={0}
                  max={100}
                  step={1}
                  value={value}
                  aria-label={tr('Avancement en pourcentage')}
                  onChange={(e) => setValue(Number(e.target.value))}
                  className="w-full accent-[var(--sl-accent)]"
                />
                <div className="flex flex-wrap items-center gap-2">
                  {STEPS.map((s) => (
                    <button
                      key={s}
                      type="button"
                      onClick={() => setValue(s)}
                      aria-pressed={mobile ? value === s : undefined}
                      // Téléphone (lot DC, P1.3) : cinq gros boutons sur toute la largeur
                      className={cn('h-10 min-w-12 rounded-ui-sm border px-3 font-data max-lg:h-12 max-lg:min-w-0 max-lg:flex-1 max-lg:px-0 max-lg:whitespace-nowrap', value === s ? 'border-accent bg-accent-soft text-accent' : 'border-line-strong bg-surface text-ink hover:bg-sunken')}
                    >
                      {percentText(s)}
                    </button>
                  ))}
                  <label className="ml-auto flex items-center gap-2 text-muted max-lg:ml-0 max-lg:w-full max-lg:justify-end">{tr('Précis')}<input
                      type="number"
                      min={0}
                      max={100}
                      value={value}
                      onChange={(e) => setValue(Math.max(0, Math.min(100, Math.round(Number(e.target.value) || 0))))}
                      className="h-10 w-20 rounded-ui-sm border border-line-strong bg-surface px-2 text-right font-data text-ink"
                    />
                  </label>
                </div>
                <div className="flex flex-wrap items-center justify-end gap-2 max-lg:flex-col-reverse max-lg:items-stretch">
                  {last && last.id === task.id && !dirty && (
                    <span className="mr-auto text-[length:var(--sl-text-small)] text-muted" aria-live="polite">{tr('Enregistré : {before} % → {progress} %.', { before: last.before, progress: last.progress })}{' '}<button type="button" className="sl-link" disabled={save.isPending} onClick={() => save.mutate({ ...last, progress: last.before, before: last.progress })}>{tr('Annuler')}</button>
                    </span>
                  )}
                  <DiscussButton kind="task" id={task.id} />
                  {!inPlanning && (
                    !hidden.has('planning') && <a className={linkButton('ghost', 'sm')} href={`${planPath(task.projectId)}?tache=${task.id}`}>{tr('Voir dans le planning')}</a>
                  )}
                  {/* « Fait » en un appui (D-23, 11 novembre) : la tâche passe à 100 % sans autre geste */}
                  {base < 100 && (
                    <Button variant="secondary" className="gap-1.5 max-lg:justify-center" disabled={save.isPending} onClick={() => { setValue(100); save.mutate({ projectId: task.projectId, id: task.id, name: task.name, progress: 100, before: base }) }}>
                      <IconCheck size={18} aria-hidden="true" />
                      {tr('Fait')}
                    </Button>
                  )}
                  <Button variant="primary" className="max-lg:justify-center" disabled={!dirty} busy={save.isPending} onClick={() => save.mutate({ projectId: task.projectId, id: task.id, name: task.name, progress: value, before: base })}>
                    {tr('Enregistrer l’avancement')}
                  </Button>
                </div>
              </>
            ) : (
              <p className="m-0 text-[length:var(--sl-text-small)] text-muted">{tr('Vos droits sur ce projet permettent de lire cette tâche, pas d’en changer l’avancement.')}{' '}<a href={projectPath(task.projectId)}>{tr('Ouvrir le projet')}</a>{' '}
                <DiscussButton kind="task" id={task.id} className="ml-2" />
              </p>
            )}
          </section>
  )
  // Description (0.1.14) : sous le titre, avant le fil du travail ; c'est ce qu'on lit d'abord
  const about = task && <TaskDescription projectId={task.projectId} taskId={task.id} name={task.name} canEdit={canEdit} />
  const rest = task && (
    <>
          <TaskLabels projectId={task.projectId} taskId={task.id} name={task.name} canEdit={canEdit} />
          {(task.kind ?? 'task') === 'task' && <TaskAssignee projectId={task.projectId} taskId={task.id} name={task.name} canEdit={canEdit} />}
          {(task.kind ?? 'task') === 'task' && <TaskEffort projectId={task.projectId} taskId={task.id} name={task.name} canEdit={canEdit} />}
          {(task.kind ?? 'task') === 'task' && <TaskDeadlineOnly projectId={task.projectId} taskId={task.id} name={task.name} canEdit={canEdit} />}
          {(task.kind ?? 'task') !== 'phase' && <TaskExceptional projectId={task.projectId} taskId={task.id} name={task.name} canEdit={canEdit} />}
          {!hidden.has('skills') && (task.kind ?? 'task') === 'task' && <TaskSkill projectId={task.projectId} taskId={task.id} name={task.name} canEdit={canEdit} />}
          <div className="border-b border-line px-5 py-4">
            <TaskLines projectId={task.projectId} holder={{ task_id: task.id }} canUpdate={canUpdate} canDelete={canEdit} label={tr('Sous-tâches')} />
          </div>
          {/* Temps passés masqués (lot EA) : affichage seulement, la saisie reste permise par l'API */}
          {time && (task.kind ?? 'task') === 'task' && <TimePanel taskId={task.id} projectId={task.projectId} />}
          {/* Lien avec les outils de développement : seulement avec la gestion de projets (#560) */}
          {devLinks && (
            <div className="border-b border-line px-5 py-4 empty:hidden">
              <TaskCodeRefs taskId={task.id} />
            </div>
          )}
          {devLinks && pro.TaskJira && (
            <div className="border-b border-line px-5 py-4 empty:hidden">
              <Suspense fallback={null}>
                <pro.TaskJira taskId={task.id} projectId={task.projectId} />
              </Suspense>
            </div>
          )}
          <ThreadPanel kind="task" id={task.id} projectId={task.projectId} />
    </>
  )
  return (
    <Dialog open={Boolean(task)} onOpenChange={(o) => !o && onClose()}>
      {task && (
        // Une fiche d'objet s'ouvre comme la story et le risque (retour du propriétaire au
        // téléphone, 0.7.3) : plein écran sous 640 px, panneau à droite au-delà ; la feuille du
        // bas reste aux menus. Au téléphone et à la tablette, l'avancement vient d'abord (lot DC).
        <DialogContent
          title={task.name}
          code={task.code}
          description={description}
          side
          flush
        >
          {mobile && progress}
          <SavedMark mutationKey={['fiche', task.id]} className="px-5 pt-3 max-lg:px-4" />
          {about}
          <WorkThread taskId={task.id} />
          <Related kind="task" id={task.id} />
          {!mobile && progress}
          {rest}
        </DialogContent>
      )}
    </Dialog>
  )
}

/** Étiquettes de la tâche (lot CH) : lues dans le planning du projet, posées par le responsable. */
/**
 * Personne affectée (D3) : le responsable du projet choisit dans l'équipe du projet ; le
 * responsable de l'équipe à qui la tâche est confiée choisit parmi ses membres.
 */
function TaskAssignee({ projectId, taskId, name, canEdit }: { projectId: string; taskId: string; name: string; canEdit: boolean }) {
  const qc = useQueryClient()
  const plan = useQuery({ queryKey: ['plan', projectId], queryFn: () => api.plan.get(projectId) })
  const meId = useMe().data?.user.id
  const task = plan.data?.tasks.find((t) => t.id === taskId)
  // Un contributeur prend une tâche libre ou confie la sienne à qui a un rôle sur le projet (0.2.1, F2)
  const holder = !canEdit && Boolean(plan.data?.access.can_update_progress && !plan.data?.access.vendor_view) && Boolean(task && (!task.assignee_id || task.assignee_id === meId))
  const crew = useQuery({ queryKey: ['crew', projectId], queryFn: () => api.crew.get(projectId), enabled: canEdit })
  const [adding, setAdding] = useState(false)
  // Plusieurs personnes, chacune à un pourcentage (0.4.2) : le chef de projet donne la liste complète
  const share = useMutation({
    mutationKey: ['fiche', taskId],
    mutationFn: (list: AssignmentOut[]) => api.plan.apply(projectId, { updates: [{ id: taskId, assignments: list }], add_dependencies: [], remove_dependencies: [], label: tr('Affectation de « {name} »', { name }) }),
    onSuccess: (next) => {
      storePlan(qc, projectId, next)
      setAdding(false)
      qc.invalidateQueries({ queryKey: ['teams'] })
      qc.invalidateQueries({ queryKey: ['load-people'] })
    },
  })
  const save = useMutation({
    mutationKey: ['fiche', taskId],
    mutationFn: (who: string) =>
      api.plan.apply(projectId, { updates: [{ id: taskId, ...(who ? { assignee_id: who } : { unassign: true }) }], add_dependencies: [], remove_dependencies: [], label: tr('Affectation de « {name} »', { name }) }),
    onSuccess: (next) => {
      storePlan(qc, projectId, next)
      qc.invalidateQueries({ queryKey: ['teams'] })
      qc.invalidateQueries({ queryKey: ['me', 'work'] })
    },
  })
  if (!plan.data || !task) return null
  // Rôle personnel ou d'équipe : la liste vient du serveur, qui applique la même règle (0.2.1)
  const colleagues = plan.data.colleagues ?? []
  const fromCrew = canEdit ? [...new Map([...(crew.data?.members ?? []).filter((m) => m.user && m.role !== 'reader').map((m) => m.user!), ...colleagues].map((p) => [p.id, p])).values()] : []
  // Qui modifie le projet confie à tout membre de ses équipes (audit 0.1.18, P3)
  const fromTeam = canEdit ? Object.values(plan.data.assignable ?? {}).flat() : task.team_id ? plan.data.assignable?.[task.team_id] ?? [] : []
  const fromHolder = holder && task ? (task.assignee_id ? colleagues : colleagues.filter((p) => p.id === meId)) : []
  const options = [...new Map([...fromCrew, ...fromTeam, ...fromHolder].map((p) => [p.id, p])).values()]
  const current = task.assignee_id ?? ''
  const currentName = plan.data.people?.find((p) => p.id === current)?.name
  if (!options.length && !current) return null
  if (current && !options.some((p) => p.id === current)) options.push({ id: current, name: currentName ?? '…' })
  const shares = task.assignments ?? []
  const nameOf = (id: string) => plan.data?.people?.find((p) => p.id === id)?.name ?? options.find((p) => p.id === id)?.name ?? '…'
  const others = (taken: string[]) => options.filter((p) => !taken.includes(p.id)).map((p) => ({ id: p.id, label: p.name }))
  if (shares.length > 1)
    return (
      <section aria-label={tr('Affectée à')} className="flex flex-col gap-2 border-b border-line px-5 py-3">
        <span className="text-[length:var(--sl-text-small)] text-muted">{tr('Affectée à')}</span>
        <ul className="m-0 flex list-none flex-col gap-1.5 p-0">
          {shares.map((a) => (
            <li key={a.user_id} className="flex flex-wrap items-center gap-2">
              <span className="min-w-0 flex-1">
                {nameOf(a.user_id)}
                {a.user_id === task.assignee_id && <span className="text-muted">{' · '}{tr('responsable')}</span>}
              </span>
              {canEdit ? (
                <>
                  <select aria-label={tr('Affectation de {who} sur « {name} »', { who: nameOf(a.user_id), name })} className="min-h-[var(--sl-control-h)] rounded-ui-sm border border-line bg-surface px-2 text-ink" value={a.allocation_pct} disabled={share.isPending} onChange={(e) => share.mutate(shares.map((x) => (x.user_id === a.user_id ? { ...x, allocation_pct: Number(e.target.value) } : x)))}>
                    {SHARES.map((v) => (
                      <option key={v} value={v}>
                        {percentText(v)}
                      </option>
                    ))}
                  </select>
                  <Button size="sm" variant="ghost" disabled={share.isPending} aria-label={tr('Retirer {who}', { who: nameOf(a.user_id) })} onClick={() => share.mutate(shares.filter((x) => x.user_id !== a.user_id))}>
                    {tr('Retirer')}
                  </Button>
                </>
              ) : (
                <span className="font-data">{percentText(a.allocation_pct)}</span>
              )}
            </li>
          ))}
        </ul>
        <p className="m-0 text-[length:var(--sl-text-small)] text-muted">{tr('Le pourcentage est le temps que chacun donne à la tâche ; son effort se partage entre eux au prorata.')}</p>
        {canEdit && others(shares.map((a) => a.user_id)).length > 0 && (
          <Combobox aria-label={tr('Ajouter une personne à « {name} »', { name })} value="" disabled={share.isPending} onChange={(who) => who && share.mutate([...shares, { user_id: who, allocation_pct: 100 }])} options={[{ id: '', label: tr('Ajouter une personne') }, ...others(shares.map((a) => a.user_id))]} recentKey="person" className="w-auto min-w-48 self-start" />
        )}
      </section>
    )
  return (
    <section aria-label={tr('Affectée à')} className="flex flex-wrap items-center gap-2 border-b border-line px-5 py-3">
      <span className="text-[length:var(--sl-text-small)] text-muted">{tr('Affectée à')}</span>
      {canEdit || fromTeam.length || fromHolder.length ? (
        <Combobox
          aria-label={tr('Personne affectée à « {name} »', { name })}
          value={current}
          disabled={save.isPending}
          onChange={(who) => save.mutate(who)}
          options={[{ id: '', label: tr('Personne') }, ...options.map((p) => ({ id: p.id, label: p.name }))]}
          recentKey="person"
          className="w-auto min-w-48"
        />
      ) : (
        <span>{currentName}</span>
      )}
      {canEdit && current && others([current]).length > 0 &&
        (adding ? (
          <Combobox aria-label={tr('Ajouter une personne à « {name} »', { name })} value="" disabled={share.isPending} onChange={(who) => who && share.mutate([{ user_id: current, allocation_pct: 100 }, { user_id: who, allocation_pct: 100 }])} options={[{ id: '', label: tr('Ajouter une personne') }, ...others([current])]} recentKey="person" className="w-auto min-w-48" />
        ) : (
          <Button size="sm" variant="link" onClick={() => setAdding(true)}>
            {tr('Ajouter une personne')}
          </Button>
        ))}
    </section>
  )
}

/**
 * Charge prévue de la tâche en jours/homme (D4, audit responsable d'équipe) : elle remplace la
 * règle du tiers dans le plan de charge. Le responsable du projet la saisit ; les autres la lisent.
 */
function TaskEffort({ projectId, taskId, name, canEdit }: { projectId: string; taskId: string; name: string; canEdit: boolean }) {
  const qc = useQueryClient()
  const plan = useQuery({ queryKey: ['plan', projectId], queryFn: () => api.plan.get(projectId) })
  const effort = plan.data?.tasks.find((t) => t.id === taskId)?.effort ?? null
  const [draft, setDraft] = useState<string | null>(null)
  const save = useMutation({
    mutationKey: ['fiche', taskId],
    mutationFn: (value: number) => api.plan.apply(projectId, { updates: [{ id: taskId, effort: value }], add_dependencies: [], remove_dependencies: [], label: tr('Charge de « {name} »', { name }) }),
    onSuccess: (next) => {
      storePlan(qc, projectId, next)
      setDraft(null)
      qc.invalidateQueries({ queryKey: ['teams'] })
    },
  })
  if (!plan.data || (!canEdit && effort === null)) return null
  const value = draft ?? (effort === null ? '' : String(effort))
  const parsed = value.trim() === '' ? 0 : Number(value.replace(',', '.'))
  return (
    <section aria-label={tr('Charge prévue')} className="flex flex-wrap items-center gap-2 border-b border-line px-5 py-3">
      <span className="text-[length:var(--sl-text-small)] text-muted">{tr('Charge prévue')}</span>
      {canEdit ? (
        <>
          <input
            type="number"
            min={0}
            step={0.5}
            aria-label={tr('Charge prévue en jours/homme')}
            placeholder={tr('règle du tiers')}
            value={value}
            onChange={(e) => setDraft(e.target.value)}
            className="h-9 w-24 rounded-ui-sm border border-line-strong bg-surface px-2 text-right font-data text-ink"
          />
          <span className="text-muted">{tr('jours')}</span>
          <Button size="sm" variant="secondary" className="ml-auto" disabled={draft === null || Number.isNaN(parsed) || parsed < 0 || save.isPending} onClick={() => save.mutate(parsed)}>{tr('Enregistrer')}</Button>
        </>
      ) : (
        <span className="font-data">{tr('{n} jours', { n: effort })}</span>
      )}
    </section>
  )
}

/**
 * Tâche à échéance seule (1.2.0, mode Petite équipe) : sans date de début, elle tient sur son
 * échéance dans le planning et la charge. Qui modifie le planning coche la case ; décochée, la
 * tâche reprend une date de début, le jour de son échéance, à ajuster ensuite.
 */
function TaskDeadlineOnly({ projectId, taskId, name, canEdit }: { projectId: string; taskId: string; name: string; canEdit: boolean }) {
  const qc = useQueryClient()
  const plan = useQuery({ queryKey: ['plan', projectId], queryFn: () => api.plan.get(projectId) })
  const task = plan.data?.tasks.find((t) => t.id === taskId)
  const on = task?.has_start === false
  const save = useMutation({
    mutationKey: ['fiche', taskId],
    mutationFn: (deadlineOnly: boolean) =>
      api.plan.apply(projectId, {
        // Décochée : `has_start` vrai, le début reste sur l'échéance (un début égal à la fin seul
        // serait lu comme un déplacement de la tâche, qui la garde à échéance seule)
        updates: [{ id: taskId, has_start: !deadlineOnly }],
        add_dependencies: [],
        remove_dependencies: [],
        label: tr('Échéance de « {name} »', { name }),
      }),
    onSuccess: (next) => {
      storePlan(qc, projectId, next)
      qc.invalidateQueries({ queryKey: ['teams'] })
      qc.invalidateQueries({ queryKey: ['load'] })
    },
    onError: (e: Error) => notifyError(e),
  })
  if (!plan.data || !task || (!canEdit && !on)) return null
  return (
    <section aria-label={tr('Échéance seule')} className="flex flex-col gap-1 border-b border-line px-5 py-3">
      {canEdit ? (
        <Checkbox
          label={tr('Échéance seule, sans date de début')}
          checked={on}
          disabled={save.isPending}
          onChange={(checked) => save.mutate(checked)}
          hint={on ? tr('La tâche tient sur son échéance, le {day}.', { day: day(task.end_date) }) : tr('Cochée, la tâche ne garde que son échéance ; décochée ensuite, elle commence le jour de son échéance, à ajuster dans le planning.')}
        />
      ) : (
        <span className="text-[length:var(--sl-text-small)]">{tr('Échéance le {day}', { day: day(task.end_date) })}</span>
      )}
    </section>
  )
}

/**
 * Intervention exceptionnelle (1.1.8) : une tâche ou un jalon daté un week-end ou un jour de
 * fermeture garde ses dates et pèse hors capacité. Qui modifie le planning coche la case ; les
 * autres lisent la mention si elle est posée.
 */
function TaskExceptional({ projectId, taskId, name, canEdit }: { projectId: string; taskId: string; name: string; canEdit: boolean }) {
  const qc = useQueryClient()
  const plan = useQuery({ queryKey: ['plan', projectId], queryFn: () => api.plan.get(projectId) })
  const on = Boolean(plan.data?.tasks.find((t) => t.id === taskId)?.exceptional)
  const save = useMutation({
    mutationKey: ['fiche', taskId],
    mutationFn: (exceptional: boolean) => api.plan.apply(projectId, { updates: [{ id: taskId, exceptional }], add_dependencies: [], remove_dependencies: [], label: tr('Intervention exceptionnelle « {name} »', { name }) }),
    onSuccess: (next) => {
      storePlan(qc, projectId, next)
      qc.invalidateQueries({ queryKey: ['teams'] })
      qc.invalidateQueries({ queryKey: ['load'] })
    },
    onError: (e: Error) => notifyError(e),
  })
  if (!plan.data || (!canEdit && !on)) return null
  return (
    <section aria-label={tr('Intervention exceptionnelle')} className="flex flex-col gap-1 border-b border-line px-5 py-3">
      {canEdit ? (
        <Checkbox
          label={tr('Intervention exceptionnelle (jour non travaillé)')}
          checked={on}
          disabled={save.isPending}
          onChange={(checked) => save.mutate(checked)}
          hint={tr('Ses dates restent telles quelles, même un week-end ; sa charge est comptée hors capacité.')}
        />
      ) : (
        <>
          <span className="text-[length:var(--sl-text-small)]">{tr('Intervention exceptionnelle (jour non travaillé)')}</span>
          <span className="text-[length:var(--sl-text-min)] text-muted">{tr('Ses dates restent telles quelles, même un week-end ; sa charge est comptée hors capacité.')}</span>
        </>
      )}
    </section>
  )
}

function TaskLabels({ projectId, taskId, name, canEdit }: { projectId: string; taskId: string; name: string; canEdit: boolean }) {
  const qc = useQueryClient()
  const plan = useQuery({ queryKey: ['plan', projectId], queryFn: () => api.plan.get(projectId) })
  const [open, setOpen] = useState(false)
  const ids = plan.data?.tasks.find((t) => t.id === taskId)?.labels ?? []
  const save = useMutation({
    mutationKey: ['fiche', taskId],
    mutationFn: (labels: string[]) => api.plan.apply(projectId, { updates: [{ id: taskId, labels }], add_dependencies: [], remove_dependencies: [], label: tr('Étiquettes de « {name} »', { name }) }),
    onSuccess: (next) => storePlan(qc, projectId, next),
  })
  if (!ids.length && !canEdit) return null
  return (
    <section aria-label={tr('Étiquettes')} className="flex flex-wrap items-center gap-2 border-b border-line px-5 py-3">
      <span className="text-[length:var(--sl-text-small)] text-muted">{tr('Étiquettes')}</span>
      {ids.length ? <LabelChips ids={ids} /> : <span className="text-[length:var(--sl-text-small)] text-muted">{tr('aucune')}</span>}
      {canEdit && (
        <Button size="sm" variant="ghost" className="ml-auto" onClick={() => setOpen(true)}>{tr('Modifier')}</Button>
      )}
      {open && <LabelDialog title={`« ${name} »`} value={ids} onSave={(labels) => save.mutateAsync(labels)} onClose={() => setOpen(false)} />}
    </section>
  )
}

/** Description de la tâche (0.1.14) : ce qu'il faut faire, les précisions, les liens. */
function TaskDescription({ projectId, taskId, name, canEdit }: { projectId: string; taskId: string; name: string; canEdit: boolean }) {
  const qc = useQueryClient()
  const plan = useQuery({ queryKey: ['plan', projectId], queryFn: () => api.plan.get(projectId) })
  const text = plan.data?.tasks.find((t) => t.id === taskId)?.description ?? ''
  const [draft, setDraft] = useState<string | null>(null)
  useEffect(() => setDraft(null), [taskId])
  const save = useMutation({
    mutationKey: ['fiche', taskId],
    mutationFn: (description: string) => api.plan.apply(projectId, { updates: [{ id: taskId, description }], add_dependencies: [], remove_dependencies: [], label: tr('Description de « {name} »', { name }) }),
    onSuccess: (next) => {
      storePlan(qc, projectId, next)
      setDraft(null)
    },
  })
  if (!plan.data || (!canEdit && !text)) return null
  return (
    <section aria-label={tr('Description')} className="flex flex-col gap-2 border-b border-line px-5 py-3">
      <span className="flex items-center justify-between gap-2">
        <span className="text-[length:var(--sl-text-small)] text-muted">{tr('Description')}</span>
        {canEdit && draft === null && (
          <Button size="sm" variant="link" onClick={() => setDraft(text)}>{text ? tr('Modifier') : tr('Ajouter')}</Button>
        )}
      </span>
      {draft === null ? (
        text ? <RichText text={text} /> : <span className="text-muted italic">{tr('Ce qu’il faut faire, les précisions, les liens utiles.')}</span>
      ) : (
        <>
          <RichTextEditor
            autoFocus
            aria-label={tr('Description de la tâche')}
            rows={5}
            value={draft}
            onChange={setDraft}
            images={{ kind: 'task', id: taskId }}
          />
          <span className="flex justify-end gap-2">
            <Button size="sm" variant="ghost" onClick={() => setDraft(null)}>{tr('Annuler')}</Button>
            <Button size="sm" variant="secondary" disabled={save.isPending || draft.trim() === text.trim()} onClick={() => save.mutate(draft.trim())}>{tr('Enregistrer')}</Button>
          </span>
        </>
      )}
    </section>
  )
}

/**
 * Compétence demandée (0.4.3) : une seule par tâche, choisie dans la liste de l'organisation,
 * rangée par domaine. Aucune mise en correspondance automatique : elle sert à lire la capacité et
 * le besoin par compétence. Sans liste, rien ne s'affiche.
 */
function TaskSkill({ projectId, taskId, name, canEdit }: { projectId: string; taskId: string; name: string; canEdit: boolean }) {
  const qc = useQueryClient()
  const plan = useQuery({ queryKey: ['plan', projectId], queryFn: () => api.plan.get(projectId) })
  const skills = useQuery({ queryKey: ['skills'], queryFn: api.skills.list, staleTime: 60_000 })
  const current = plan.data?.tasks.find((t) => t.id === taskId)?.skill_id ?? ''
  const save = useMutation({
    mutationKey: ['fiche', taskId],
    mutationFn: (skill_id: string | null) => api.plan.apply(projectId, { updates: [{ id: taskId, skill_id }], add_dependencies: [], remove_dependencies: [], label: tr('Compétence de « {name} »', { name }) }),
    onSuccess: (next) => {
      storePlan(qc, projectId, next)
      qc.invalidateQueries({ queryKey: ['skills'] })
    },
  })
  const list = skills.data?.skills ?? []
  if (!plan.data || !list.length || (!canEdit && !current)) return null
  const byDomain = new Map<string, typeof list>()
  for (const s of list) byDomain.set(s.domain ?? '', [...(byDomain.get(s.domain ?? '') ?? []), s])
  const chosen = list.find((s) => s.id === current)
  return (
    <section aria-label={tr('Compétence demandée')} className="flex flex-wrap items-center gap-2 border-b border-line px-5 py-3">
      <span className="text-[length:var(--sl-text-small)] text-muted">{tr('Compétence demandée')}</span>
      {canEdit ? (
        <select
          aria-label={tr('Compétence demandée par « {name} »', { name })}
          className="min-h-[var(--sl-control-h)] rounded-ui-sm border border-line bg-surface px-2 text-ink"
          value={current}
          disabled={save.isPending}
          onChange={(e) => save.mutate(e.target.value || null)}
        >
          <option value="">{tr('Aucune')}</option>
          {[...byDomain.entries()].map(([domain, items]) =>
            domain ? (
              <optgroup key={domain} label={domain}>
                {items.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
              </optgroup>
            ) : (
              items.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)
            ),
          )}
        </select>
      ) : (
        <span>{chosen ? (chosen.domain ? `${chosen.domain} · ${chosen.name}` : chosen.name) : ''}</span>
      )}
    </section>
  )
}
