import { localToday } from '../lib/format'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useMemo, useRef, useState } from 'react'

import { api, type Project } from '../api'
import { leaves } from '../lib/portfolio'
import { singleKeyShortcuts } from '../lib/preferences'
import { storePlan } from '../lib/planCache'
import { Combobox, type ComboOption } from './ui/Combobox'
import { Checkbox, Field, Input, Select } from './ui/Field'
import { FormGrid, FormShell } from './ui/FormShell'
import type { Issue } from '../lib/apiError'
import { useMe } from '../lib/session'
import { toast } from './ui/toast'
import { methodName } from '../lib/method'
import { ByDevice } from './ui/ByDevice'
import { tr } from '../lib/i18n'

/** Touche C hors d'un champ de saisie (lot BC). */
export function isCreateShortcut(e: KeyboardEvent): boolean {
  return e.key.toLowerCase() === 'c' && !e.shiftKey && isPlainKey(e)
}

/** Raccourci d'une touche : pas de modificateur, hors champ de saisie et hors fenêtre. */
export function isPlainKey(e: KeyboardEvent, altGr = false): boolean {
  // AltGr (Ctrl+Alt sous Windows) donne « [ » sur un clavier AZERTY
  if (e.metaKey || (!altGr && (e.ctrlKey || e.altKey))) return false
  // Raccourcis à une touche coupés dans les préférences (RGAA 12.10, 0.7.2)
  if (!singleKeyShortcuts()) return false
  const el = e.target as HTMLElement | null
  if (!el) return true
  return !(el.isContentEditable || ['INPUT', 'TEXTAREA', 'SELECT'].includes(el.tagName) || el.closest('[role="dialog"]'))
}

/**
 * Projet proposé à l'ouverture. Sur l'écran d'un projet, la tâche va dans ce projet ou nulle part :
 * jamais dans un autre choisi en silence (audit 0.1.9, B4). Ailleurs, rien d'office : « Choisir un
 * projet » (0.4.0, étude téléphone-action-et-listes § 2), le premier projet modifiable recevait
 * des tâches par mégarde. Un choix déjà fait dans la fenêtre est gardé.
 */
export function chosenProject(current: string, projectId: string | undefined, editable: readonly { id: string }[]): string {
  if (projectId) return editable.some((p) => p.id === projectId) ? projectId : ''
  return editable.some((p) => p.id === current) ? current : ''
}

/** Projets de la saisie rapide en choix à recherche : « Mes projets », puis par programme parent. */
function projectOptions(
  editable: readonly (Pick<Project, 'id' | 'name' | 'method'> & { manager?: string | null })[],
  programOf: Readonly<Record<string, string>> = {},
  myName?: string,
): ComboOption[] {
  const mine = (p: { manager?: string | null }) => Boolean(myName) && p.manager === myName
  const make = (p: (typeof editable)[number], group?: string): ComboOption => ({ id: p.id, label: p.name, hint: methodName(p.method), group })
  return [...editable.filter(mine).map((p) => make(p, tr('Mes projets'))), ...editable.filter((p) => !mine(p)).map((p) => make(p, programOf[p.id]))]
}

/** Liste des projets de la saisie rapide, avec « Choisir un projet » tant que rien n'est choisi. */
export function ProjectChoice({
  pid,
  editable,
  onChange,
  programOf,
  myName,
  field,
}: {
  /** Libellé, aide et erreur du `Field` qui l'entoure (0.7.2) */
  field?: { id: string; hint?: string; invalid: boolean }
  pid: string
  editable: readonly (Pick<Project, 'id' | 'name' | 'method'> & { manager?: string | null })[]
  onChange: (id: string) => void
  programOf?: Readonly<Record<string, string>>
  myName?: string
}) {
  const options = useMemo(() => projectOptions(editable, programOf, myName), [editable, programOf, myName])
  return <Combobox id={field?.id} aria-describedby={field?.hint} aria-invalid={field?.invalid} aria-label={tr('Projet')} value={pid} onChange={onChange} options={options} placeholder={tr('Choisir un projet')} recentKey="project" />
}

const placeLabel ={ scrum: tr('Story, au backlog'), kanban: tr('Carte, première colonne « à faire »'), waterfall: tr('Tâche du planning') } as const

/**
 * « Nouvelle tâche », la même fenêtre courte depuis n'importe quel écran : le titre d'abord ;
 * le projet est celui où l'on se trouve ; l'objet créé suit la méthode du projet (story en
 * Scrum, carte en Kanban, tâche dans une phase en cycle en V). « Créer encore » enchaîne.
 */
export function QuickCreate({ open, onOpenChange, projectId }: { open: boolean; onOpenChange: (o: boolean) => void; projectId?: string }) {
  const qc = useQueryClient()
  const projects = useQuery({ queryKey: ['projects'], queryFn: api.projects, enabled: open })
  const editable = useMemo(
    () =>
      (projects.data ?? [])
        .flatMap((p: Project) => [p, ...leaves(p)])
        .filter((p, i, all) => p.children.length === 0 && all.findIndex((x) => x.id === p.id) === i && p.access.can_edit),
    [projects.data],
  )
  // Programme parent de chaque projet : titre de groupe dans la liste à recherche
  const programOf = useMemo(() => {
    const map: Record<string, string> = {}
    for (const top of projects.data ?? []) if (top.children.length) for (const l of leaves(top)) map[l.id] = top.name
    return map
  }, [projects.data])
  const myName = useMe().data?.user.name
  const [pid, setPid] = useState('')
  const [title, setTitle] = useState('')
  const [phase, setPhase] = useState('')
  const [again, setAgain] = useState(true)
  useEffect(() => {
    if (!open) return
    // Sur l'écran d'un projet, la tâche va dans ce projet ou nulle part : jamais dans un autre
    // choisi en silence (audit 0.1.9, B4). Un programme n'a pas de tâches : on choisit.
    setPid((current) => chosenProject(current, projectId, editable))
  }, [open, projectId, editable])
  const project = editable.find((p) => p.id === pid)
  // Nom du champ dans le corps envoyé : une story a un title, une tâche un name (relecture 0.7.1)
  const titleField = project?.method === 'scrum' ? 'title' : 'name'
  const plan = useQuery({ queryKey: ['plan', pid], queryFn: () => api.plan.get(pid), enabled: open && Boolean(project) && project?.method !== 'scrum' })
  const phases = (plan.data?.tasks ?? []).filter((t) => t.kind === 'phase')
  const today = localToday()

  const validate = (): Issue[] => {
    const name = title.trim()
    return [
      ...(!project ? [{ field: 'project_id', text: tr('Choisissez un projet') }] : []),
      ...(!name ? [{ field: titleField, text: tr('Le titre est à renseigner') }] : []),
      ...(name && project?.method === 'scrum' && name.length < 3 ? [{ field: titleField, text: tr('Trois caractères au moins pour une story') }] : []),
    ]
  }

  const submit = async () => {
    const name = title.trim()
    if (!project) return
    if (project.method === 'scrum') {
      await api.agile.addStory(project.id, { title: name })
      qc.invalidateQueries({ queryKey: ['agile', project.id] })
    } else {
      const column = project.method === 'kanban' ? plan.data?.board_columns.find((c) => c.stage === 'todo')?.key : undefined
      const next = await api.plan.add(project.id, { name, kind: 'task', start_date: today, parent_id: phase || null, board_column: column })
      await storePlan(qc, project.id, next)
    }
    qc.invalidateQueries({ queryKey: ['project', project.id] })
    toast.success(tr('« {name} » créée dans {name2}', { name, name2: project.name }))
  }

  // « Créer encore » (panel PMO, 0.7.1) : le projet et le lot restent, le titre se vide, le
  // focus y revient ; sinon la fenêtre se ferme
  const done = () => {
    setTitle('')
    if (again) titleInput.current?.focus()
    else onOpenChange(false)
  }
  const titleInput = useRef<HTMLInputElement>(null)
  const ready = !projects.isPending && editable.length > 0

  return (
    <FormShell
      variant="center"
      open={open}
      onClose={() => onOpenChange(false)}
      title={tr('Nouvelle tâche')}
      description={<ByDevice pointer={tr('Touche C depuis n’importe quel écran. Entrée crée.')} touch={tr('Un titre, un projet : « Créer la tâche ».')} />}
      validate={validate}
      onSubmit={submit}
      onDone={done}
      submitLabel={ready ? tr('Créer la tâche') : undefined}
      extra={ready ? <Checkbox label={tr('Créer encore')} checked={again} onChange={setAgain} /> : undefined}
      dirty={Boolean(title.trim())}
    >
      {projects.isPending ? (
        <p className="m-0 text-muted">{tr('Chargement des projets…')}</p>
      ) : editable.length === 0 ? (
        <p className="m-0 text-muted">{tr('Aucun projet où vous pouvez créer des tâches : il faut en être responsable. Demandez-le au responsable du projet ou à l’administration.')}</p>
      ) : (
        <>
          <Field name={titleField} label={tr('Titre de la tâche')} required>
            {(id, hint, invalid) => (
              <Input ref={titleInput} id={id} aria-describedby={hint} aria-invalid={invalid} value={title} onChange={(e) => setTitle(e.target.value)} className="text-[length:var(--sl-panel-title)]" />
            )}
          </Field>
          <FormGrid>
            <Field name="project_id" label={tr('Projet')} hint={project ? placeLabel[project.method] : undefined} required>
              {(id, hint, invalid) => <ProjectChoice field={{ id, hint, invalid }} pid={pid} editable={editable} programOf={programOf} myName={myName} onChange={(id) => (setPid(id), setPhase(''))} />}
            </Field>
            {project?.method === 'waterfall' && phases.length > 0 && (
              <Field name="parent_id" label={tr('Lot (phase)')}>
                {(id) => (
                  <Select id={id} value={phase} onChange={(e) => setPhase(e.target.value)}>
                    <option value="">{tr('Hors lot')}</option>
                    {phases.map((p) => (
                      <option key={p.id} value={p.id}>
                        {p.name}
                      </option>
                    ))}
                  </Select>
                )}
              </Field>
            )}
          </FormGrid>
        </>
      )}
    </FormShell>
  )
}
