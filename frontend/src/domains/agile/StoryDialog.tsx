import { ThreadPanel } from '../../components/ThreadPanel'
import { useQuery } from '@tanstack/react-query'
import { useState, type ReactNode } from 'react'
import { api, type AgileData, type SprintItem, type StoryItem, type StoryKind } from '../../api'
import { TaskLines } from '../../components/TaskLines'
import { Badge } from '../../components/ui/Badge'
import { Button } from '../../components/ui/Button'
import { CodeMark, CopyCode } from '../../components/ui/CodeMark'
import { askConfirm } from '../../components/ui/confirm'
import { FormShell, mustSucceed } from '../../components/ui/FormShell'
import { EditableText } from '../../components/ui/Editable'
import { RichText } from '../../components/ui/RichText'
import { SavedMark } from '../../components/ui/SavedMark'
import { Combobox } from '../../components/ui/Combobox'
import { Input, Select } from '../../components/ui/Field'
import { crewPeople } from '../../lib/crew'
import { type Run, kindLabel, statusLabel } from '../../lib/agile'
import { cn } from '../../lib/cn'
import { frDate } from '../../lib/instances'
import { useMe } from '../../lib/session'
import { toast } from '../../components/ui/toast'
import { LabelChips, LabelDialog } from '../../components/Marks'
import { tr } from '../../lib/i18n'
import { Related } from '../../components/Related'

/** Fiche d'une story Scrum, en panneau latéral (feuille du bas au téléphone) ; sortie d'AgilePage (0.6.4). */
export function StoryDialog({ data, story, onClose, run }: { data: AgileData; story: StoryItem; onClose: () => void; run: Run }) {
  const me = useMe().data
  const edit = data.can_edit
  const contribute = data.can_contribute
  // Ce qu'il porte, un membre de l'équipe le décrit, l'étiquette et le date (D1)
  const carry = edit || (contribute && !!me && story.owner_id === me.user.id)
  const toggle = (key: 'dor_checked' | 'dod_checked', cid: string) => {
    const list = story[key]
    run(() => api.agile.patchStory(story.id, { [key]: list.includes(cid) ? list.filter((x) => x !== cid) : [...list, cid] }))
  }
  const description = `${statusLabel[story.status]}${story.owner ? ` · ${story.owner}` : ''}`
  // Titre une seule fois (0.6.9) : modifiable dans le corps, l'en-tête dit alors le type
  const heading = carry ? kindLabel[story.kind ?? 'story'] : story.title
  const fields = (
    <>
      {/* Code lisible de la story (0.8.4), copiable pour le citer ailleurs */}
      {story.code && (
        <div className="flex items-center gap-2">
          <CodeMark code={story.code} />
          <CopyCode code={story.code} />
        </div>
      )}
      {carry && (
        <EditableText label={tr('Titre')} value={story.title} onSave={(title) => title.trim().length >= 3 && run(() => api.agile.patchStory(story.id, { title }))} />
      )}
      <StoryLabels story={story} edit={carry} run={run} />
      {carry ? (
        <EditableText label={tr('Description')} multiline maxLength={10000} value={story.description ?? ''} placeholder={tr('En tant que…, je veux…, afin de…')} images={{ kind: 'story', id: story.id }} onSave={(description) => run(() => api.agile.patchStory(story.id, { description }))} />
      ) : (
        story.description && <RichText text={story.description} />
      )}
      <div className="grid grid-cols-2 gap-3 max-sm:grid-cols-1">
      <Stacked label={tr('Points')}>
        {edit ? (
            <Select aria-label={tr('Points')} value={story.points ?? ''} onChange={(e) => {
                const value = e.target.value
                run(() => api.agile.patchStory(story.id, { points: value === '' ? null : Number(value) }))
              }}>
              <option value="">—</option>
              {data.deck.map((v) => (
                <option key={v} value={v}>
                  {v}
                </option>
              ))}
            </Select>
        ) : (
          <span><Badge>{story.points ?? '—'}</Badge></span>
        )}
      </Stacked>
        {edit && (
          <Stacked label={tr('Sprint')}>
              <Select
                aria-label={tr('Sprint de la story')}
                value={story.sprint_id ?? ''}
                disabled={data.sprints.some((x) => x.id === story.sprint_id && x.status === 'closed')}
                onChange={(e) => {
                  const value = e.target.value
                  const target = data.sprints.find((x) => x.id === value) ?? null
                  run(() => assignStory(story, target))
                }}
              >
                <option value="">{tr('Backlog')}</option>
                {data.sprints
                  .filter((x) => x.kind === 'sprint' && (x.status !== 'closed' || x.id === story.sprint_id))
                  .map((x) => (
                    <option key={x.id} value={x.id}>
                      {x.name}
                      {x.status === 'active' ? tr(' (en cours)') : x.status === 'closed' ? tr(' (clos)') : ''}
                    </option>
                  ))}
              </Select>
          </Stacked>
        )}
      {carry && (
        <Stacked label={tr('Type')}>
            <Select aria-label={tr('Type d’élément')} value={story.kind ?? 'story'} onChange={(e) => {
                const value = e.target.value
                run(() => api.agile.patchStory(story.id, { kind: value as StoryKind }))
              }}>
              {(Object.keys(kindLabel) as StoryKind[]).map((k) => (
                <option key={k} value={k}>
                  {kindLabel[k]}
                </option>
              ))}
            </Select>
        </Stacked>
      )}
      </div>
      <EpicSelect data={data} story={story} edit={edit} run={run} />
      <FeatureSelect data={data} story={story} edit={edit} run={run} />
      <DueDate story={story} edit={carry} run={run} />
      {contribute && !carry && <p className="text-muted">{tr('Prenez-la pour la décrire, l’étiqueter ou la dater.')}</p>}
      {edit && <StoryOwner data={data} story={story} run={run} />}
      {contribute && story.status !== 'done' && <BlockedControl story={story} run={run} />}
      <Related kind="story" id={story.id} className="flex flex-col gap-2" />
      <div className="flex flex-wrap items-center gap-2">
        {contribute && story.owner_id !== me?.user.id && (
          <Button size="sm" variant="secondary" onClick={() => me && run(() => api.agile.patchStory(story.id, { owner_id: me.user.id }))}>{tr('Je la prends')}</Button>
        )}
        {contribute && story.owner_id === me?.user.id && (
          <Button size="sm" variant="ghost" onClick={() => run(() => api.agile.patchStory(story.id, { owner_id: null }))}>{tr('Je la laisse')}</Button>
        )}
      </div>
      <TaskLines projectId={data.project_id} holder={{ story_id: story.id }} canUpdate={contribute} canDelete={edit} />
      <Checklist title={tr('Définition du prêt')} items={data.definitions.dor} checked={story.dor_checked} disabled={!contribute} onToggle={(c) => toggle('dor_checked', c)} />
      <Checklist title={tr('Définition du fini')} items={data.definitions.dod} checked={story.dod_checked} disabled={!contribute} onToggle={(c) => toggle('dod_checked', c)} />
    </>
  )
  // Échanges et documents de la story (lot SL, rc.19) : comme sur une tâche, sections bord à bord
  const thread = <ThreadPanel kind="story" id={story.id} projectId={data.project_id} />
  const end = (
    <>
      {contribute && (
        <div className="flex flex-wrap gap-2">
          {(['todo', 'doing', 'done'] as const)
            .filter((x) => x !== story.status)
            .map((x) => (
              <Button key={x} size="sm" variant={x === 'done' ? 'primary' : 'secondary'} onClick={() => run(() => api.agile.patchStory(story.id, { status: x }))}>
                {statusLabel[x]}
              </Button>
            ))}
        </div>
      )}
    </>
  )
  const remove = async () => {
    const n = (await api.items.list(data.project_id, { story_id: story.id }).catch(() => [])).length
    if (n && !(await askConfirm(tr('Supprimer « {title} » ?', { title: story.title }), tr('La story et ses {n} tâche{v} seront supprimées.', { n, v: n > 1 ? 's' : '' }), undefined, { trash: true }))) return
    run(() => api.agile.deleteStory(story.id))
    onClose()
  }
  // Fiche enregistrée champ par champ (0.7.1) : la coque, sans bouton plein ni garde, « Fermer »
  // au pied ; panneau latéral, tout l'écran au téléphone (décision 14)
  return (
    <FormShell variant="side" onClose={onClose} title={heading} code={story.code} description={description} dirty={false} danger={edit ? { label: tr('Supprimer la story'), onClick: () => void remove() } : undefined}>
      {/* Où en est l'enregistrement (0.7.2) ; l'erreur, la page la notifie déjà */}
      <SavedMark mutationKey={['agile', data.project_id]} errors={false} />
      {fields}
      {thread}
      {end}
    </FormShell>
  )
}

/** Signaler un blocage (E25) : la raison s'affiche sur le tableau du sprint ; le responsable est prévenu. */
function BlockedControl({ story, run }: { story: StoryItem; run: Run }) {
  const [open, setOpen] = useState(false)
  const [reason, setReason] = useState('')
  if (story.blocked_reason) {
    return (
      <div className="flex flex-wrap items-center gap-2 rounded-ui-sm border border-rough/40 bg-rough/10 px-3 py-2">
        <span className="font-medium text-rough">{tr('Bloquée : {reason}', { reason: story.blocked_reason })}</span>
        <Button size="sm" variant="secondary" onClick={() => run(() => api.agile.patchStory(story.id, { blocked_reason: '' }))}>{tr('Lever le blocage')}</Button>
      </div>
    )
  }
  if (!open) {
    return (
      <span>
        <Button size="sm" variant="ghost" onClick={() => setOpen(true)}>{tr('Signaler un blocage')}</Button>
      </span>
    )
  }
  return (
    <form
      className="flex flex-wrap items-end gap-2"
      onSubmit={(e) => {
        e.preventDefault()
        if (!reason.trim()) return
        run(() => api.agile.patchStory(story.id, { blocked_reason: reason.trim() }))
        setOpen(false)
        setReason('')
      }}
    >
      <span className="min-w-56 flex-1">
        <Input aria-label={tr('Ce qui bloque')} placeholder={tr('Ce qui bloque, en quelques mots')} maxLength={300} value={reason} onChange={(e) => setReason(e.target.value)} autoFocus />
      </span>
      <Button size="sm" type="submit" disabled={!reason.trim()}>{tr('Signaler')}</Button>
      <Button size="sm" type="button" variant="ghost" onClick={() => setOpen(false)}>{tr('Annuler')}</Button>
    </form>
  )
}

/**
 * « Confiée à » (audit 0.1.18, P3 et D2) : qui modifie le projet confie la story à un membre du projet
 * ou de ses équipes ; les autres la prennent pour eux (« Je la prends »).
 */
function StoryOwner({ data, story, run }: { data: AgileData; story: StoryItem; run: Run }) {
  const crew = useQuery({ queryKey: ['crew', data.project_id], queryFn: () => api.crew.get(data.project_id) })
  const plan = useQuery({ queryKey: ['plan', data.project_id], queryFn: () => api.plan.get(data.project_id) })
  const people = crewPeople(crew.data?.members ?? [], plan.data?.assignable ?? {})
  if (story.owner_id && !people.some((p) => p.id === story.owner_id)) people.push({ id: story.owner_id, name: story.owner ?? '…' })
  return (
    <Stacked label={tr('Confiée à')}>
        <Combobox aria-label={tr('Personne à qui la story est confiée')} value={story.owner_id ?? ''} onChange={(v) => run(() => api.agile.patchStory(story.id, { owner_id: v || null }))} options={[{ id: '', label: tr('Personne') }, ...people.map((p) => ({ id: p.id, label: p.name }))]} recentKey="person" />
    </Stacked>
  )
}

function EpicSelect({ data, story, edit, run }: { data: AgileData; story: StoryItem; edit: boolean; run: Run }) {
  const epics = useQuery({ queryKey: ['epics', data.project_id], queryFn: () => api.items.epics(data.project_id) })
  const list = epics.data ?? []
  const current = list.find((e) => e.id === story.epic_id)
  if (!edit) return current ? <span className="text-muted">{tr('Épic : {name}', { name: current.name })}</span> : null
  return (
    <Stacked label={tr('Épic')}>
        <Select aria-label={tr('Épic de la story')} value={story.epic_id ?? ''} onChange={(e) => {
                const value = e.target.value
                run(() => api.agile.patchStory(story.id, { epic_id: value || null }))
              }}>
          <option value="">{tr('Sans épic')}</option>
          {list.map((e) => (
            <option key={e.id} value={e.id}>
              {e.name}
            </option>
          ))}
        </Select>
    </Stacked>
  )
}

/** Feature du programme (Agile à l'échelle, 0.6.7) : seulement pour un projet enfant d'un programme qui a l'option */
export function FeatureSelect({ data, story, edit, run }: { data: AgileData; story: StoryItem; edit: boolean; run: Run }) {
  const list = data.features ?? []
  if (list.length === 0) return null
  const current = list.find((f) => f.id === story.feature_id)
  if (!edit) return current ? <span className="text-muted">{tr('Feature : {name}', { name: current.name })}</span> : null
  return (
    <Stacked label={tr('Feature')}>
        <Select aria-label={tr('Feature du programme')} value={story.feature_id ?? ''} onChange={(e) => {
                const value = e.target.value
                run(() => api.agile.patchStory(story.id, { feature_id: value || null }))
              }}>
          <option value="">{tr('Sans feature')}</option>
          {list.map((f) => (
            <option key={f.id} value={f.id}>
              {f.enabler ? tr('{name} (catalyseur)', { name: f.name }) : f.name}
            </option>
          ))}
        </Select>
    </Stacked>
  )
}

/** Libellé au-dessus du champ, champ pleine largeur (0.6.9 : plus de libellé à côté ni de liste tronquée) */
function Stacked({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="flex min-w-0 flex-col gap-1.5">
      <span className="font-medium">{label}</span>
      {children}
    </div>
  )
}

function Checklist({ title, items, checked, disabled, onToggle }: { title: string; items: { id: string; text: string }[]; checked: string[]; disabled: boolean; onToggle: (id: string) => void }) {
  const done = items.filter((i) => checked.includes(i.id)).length
  return (
    <fieldset className="m-0 flex flex-col gap-1.5 rounded-ui-sm border border-line p-3">
      <legend className="px-1 font-semibold">
        {title}{' '}
        <span className={cn('font-normal', done === items.length ? 'text-ink' : 'text-muted')}>
          {done}/{items.length}
        </span>
      </legend>
      {items.map((i) => (
        <label key={i.id} className="flex items-start gap-2">
          <input type="checkbox" className="mt-1" checked={checked.includes(i.id)} disabled={disabled} onChange={() => onToggle(i.id)} />
          <span>{i.text}</span>
        </label>
      ))}
    </fieldset>
  )
}

// --- Backlog ---

/** Étiquettes d'une story (lot CH), posées par le responsable du backlog. */
function StoryLabels({ story, edit, run }: { story: StoryItem; edit: boolean; run: Run }) {
  const [open, setOpen] = useState(false)
  const ids = story.labels ?? []
  if (!ids.length && !edit) return null
  return (
    <div className="flex flex-wrap items-center gap-2">
      <span className="text-muted">{tr('Étiquettes')}</span>
      {ids.length ? <LabelChips ids={ids} /> : <span className="text-muted">{tr('aucune')}</span>}
      {edit && (
        <Button size="sm" variant="ghost" onClick={() => setOpen(true)}>{tr('Modifier')}</Button>
      )}
      {open && <LabelDialog title={`« ${story.title} »`} value={ids} onSave={(labels) => mustSucceed(run(() => api.agile.patchStory(story.id, { labels })))} onClose={() => setOpen(false)} />}
    </div>
  )
}

/** Échéance d'une story (D1) : posée par qui la porte ou par le responsable. */
function DueDate({ story, edit, run }: { story: StoryItem; edit: boolean; run: Run }) {
  if (!edit) return story.due_date ? <span className="text-muted">{tr('Échéance : {frDate}', { frDate: frDate(story.due_date) })}</span> : null
  return (
    <Stacked label={tr('Échéance')}>
        <Input aria-label={tr('Échéance de la story')} type="date" value={story.due_date ?? ''} onChange={(e) => {
                const value = e.target.value
                run(() => api.agile.patchStory(story.id, { due_date: value || null }))
              }} />
    </Stacked>
  )
}

/** Affecte une story à un sprint (ou la rend au backlog) et dit où elle est allée. */
export async function assignStory(story: StoryItem, sprint: SprintItem | null): Promise<AgileData> {
  const data = await api.agile.patchStory(story.id, { sprint_id: sprint?.id ?? null })
  toast.success(sprint ? tr('« {title} » ajoutée à {name}', { title: story.title, name: sprint.name }) : tr('« {title} » rendue au backlog', { title: story.title }))
  return data
}
