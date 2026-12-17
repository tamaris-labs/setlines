import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useState, type DragEvent, type ReactNode } from 'react'
import { api, type Epic, type AgileData, type SprintItem, type StoryItem, type StoryKind, type StoryStatus } from '../../api'
import { SprintPlanningView, SprintTaskBoard } from './SprintPlanning'
import { CloseSprint } from './CloseSprint'
import { Rituals } from './Rituals'
import { BacklogImport } from './BacklogImport'
import { Sprints } from './Sprints'
import { QueryState } from '../../components/ui/QueryState'
import { ProjectSubHead } from '../../components/ProjectTabs'
import { Badge } from '../../components/ui/Badge'
import { Button } from '../../components/ui/Button'
import { CodedName, CodeMark } from '../../components/ui/CodeMark'
import { mustSucceed } from '../../components/ui/FormShell'
import { Card, CardHeader, cardBox, itemBox } from '../../components/ui/Card'
import { EditableText } from '../../components/ui/Editable'
import { RichText } from '../../components/ui/RichText'
import { Input, Select } from '../../components/ui/Field'
import { Menu, MenuContent, MenuItem, MenuTrigger } from '../../components/ui/Menu'
import { Segmented } from '../../components/ui/Tabs'
import { notifyWithUndo, toast } from '../../components/ui/toast'
import { backlogOf, boardOf, linePath, moveId, placeBefore, pointsOf, pts, type Run, stackedAreas, kindLabel, statusLabel, ticks, type Frame } from '../../lib/agile'
import { cn } from '../../lib/cn'
import { frDate } from '../../lib/instances'
import { hashParam, withStory } from '../../lib/router'
import { useMe } from '../../lib/session'
import { LabelChips, LabelDialog, LabelFilter } from '../../components/Marks'
import { ActionsButton, RowMenu, type Action } from '../../components/ui/ContextMenu'
import { ByDevice } from '../../components/ui/ByDevice'
import { DataTable } from '../../components/ui/DataTable'
import { Detail } from '../../components/ui/Detail'
import { tr } from '../../lib/i18n'
import { HelpFold } from '../../components/ui/HelpFold'
import { target } from '../../lib/hashTarget'
import { PersonFilter } from '../../components/PersonFilter'
import { Initials } from '../../components/ui/Initials'
import { keeps, peopleOf } from '../../lib/people'
import { StoryDialog, assignStory } from './StoryDialog'
import { viewOf, type View } from './views'


/** Backlog, sprints, Lull, rituels et métriques d'un projet agile — dans le même portefeuille. */
export function AgilePage({ id }: { id: string }) {
  const qc = useQueryClient()
  const query = useQuery({ queryKey: ['agile', id], queryFn: () => api.agile.get(id), retry: false })
  const project = useQuery({ queryKey: ['project', id], queryFn: () => api.project.get(id) })
  // rc.21.1 (SG) : « …/agile?sprint=… » (agenda, notifications) ouvre ce sprint : le tableau s'il
  // est en cours, sinon sa ligne dans « Planification » (à venir) ou « Rapports » (clos)
  const wantedSprint = hashParam('sprint')
  const [view, setView] = useState<View>(() => (hashParam('vue') || !wantedSprint ? viewOf(hashParam('vue')) : 'planning'))
  // La vue suit l'adresse (barre latérale, retour arrière) et l'adresse suit la vue choisie
  useEffect(() => {
    const sync = () => {
      setView(viewOf(hashParam('vue')))
      // Story demandée par l'adresse alors que la page est déjà ouverte (palette, lien collé)
      const asked = hashParam('story')
      if (asked) setOpenState(asked)
    }
    window.addEventListener('hashchange', sync)
    return () => window.removeEventListener('hashchange', sync)
  }, [])
  // Lien direct depuis Mon travail : « …/agile?story=… » ouvre la story
  const [open, setOpenState] = useState<string | null>(hashParam('story'))
  // L'adresse suit la story ouverte : lien à coller, rien qui la rouvre après fermeture (audit du 16/11)
  const setOpen = (story: string | null) => {
    setOpenState(story)
    window.history.replaceState(null, '', withStory(window.location.hash, story))
  }
  const data = query.data

  const apply = (next: AgileData) => {
    qc.setQueryData(['agile', id], next)
    qc.invalidateQueries({ queryKey: ['agile-metrics', id] })
    qc.invalidateQueries({ queryKey: ['plan', id] })
  }
  const run = useMutation({
    // La fiche d'une story montre où en est l'enregistrement (0.7.2, SavedMark)
    mutationKey: ['agile', id],
    mutationFn: (fn: () => Promise<AgileData>) => fn(),
    onSuccess: apply,
    onError: (e: Error) => toast.error(e.message),
  })
  const runStep: Run = (fn) => run.mutateAsync(fn).then(() => true, () => false)

  if (!data)
    return (
      <QueryState query={query} fallback={tr('Le tableau agile ne s’est pas chargé.')}>
        {() => null}
      </QueryState>
    )

  const current = data.sprints.find((s) => s.id === data.current_sprint_id) ?? null
  const story = data.stories.find((s) => s.id === open) ?? null
  if (wantedSprint && !hashParam('vue') && view === 'planning') {
    if (wantedSprint === current?.id) setView('sprint')
    else if (data.sprints.some((s) => s.id === wantedSprint && s.status === 'closed')) setView('reports')
  }

  return (
    <div className="flex flex-col gap-5">
      <ProjectSubHead
        id={id}
        name={data.project}
        project={project.data}
        active="travail"
        subtitle={
          <>{tr('Sprints et backlog · {v} · {v2}', { v: data.method === 'scrum' ? 'Scrum' : data.method === 'kanban' ? 'Kanban' : tr('Par phases'), v2: current ? tr('{name} jusqu\'au {frDate} · {points_done} / {points} points', { name: current.name, frDate: frDate(current.end_date), points_done: current.points_done, points: current.points }) : tr('pas de sprint en cours') })}</>
        }
      />
      {/* Les vues sont dans la barre latérale (ordinateur) ou sous le titre de la barre du haut
          (téléphone, rc.8) */}

      {view === 'sprint' && <SprintBoard data={data} sprint={current} run={runStep} onOpen={setOpen} />}
      {view === 'backlog' && (
        <>
          <Backlog data={data} run={runStep} onOpen={setOpen} />
          <details className={cardBox}>
            <summary className="cursor-pointer px-5 py-3 font-semibold">{tr('Définitions du prêt et du fini')}</summary>
            <Definitions data={data} run={runStep} />
          </details>
        </>
      )}
      {view === 'planning' && (
        <>
          <Sprints data={data} run={runStep} />
          <SprintPlanningView data={data} run={runStep} onOpen={setOpen} />
        </>
      )}
      {view === 'roadmap' && <Roadmap data={data} onOpen={setOpen} run={runStep} />}
      {view === 'reports' && (
        <>
          <Metrics data={data} />
          <Sprints data={data} run={runStep} scope="closed" />
        </>
      )}
      {view === 'rituals' && <Rituals data={data} onAccepted={apply} />}

      {story && <StoryDialog data={data} story={story} onClose={() => setOpen(null)} run={runStep} />}
    </div>
  )
}

// --- Sprint en cours ---

function SprintBoard({ data, sprint, run, onOpen }: { data: AgileData; sprint: SprintItem | null; run: Run; onOpen: (id: string) => void }) {
  const [dragged, setDragged] = useState<string | null>(null)
  const [over, setOver] = useState<StoryStatus | null>(null)
  const [mode, setMode] = useState<'tasks' | 'stories'>('tasks')
  // Qui fait quoi (D7, P31) : une personne, ou « Mes cartes »
  const me = useMe().data
  const [person, setPerson] = useState('')
  const lines = useQuery({
    queryKey: ['task-lines', data.project_id, { sprint_id: sprint?.id }],
    queryFn: () => api.items.list(data.project_id, { sprint_id: sprint!.id }),
    enabled: Boolean(sprint),
  })
  if (!sprint)
    return (
      // Audit du 16/11 : « Sprints et inter-sprints » n'est pas une entrée du menu ; le formulaire vient ici
      <div className="flex flex-col gap-4">
        <Card className="p-6 text-muted">{tr('Pas de sprint en cours : planifiez-le ci-dessous, puis démarrez-le ; les stories prêtes du backlog s’y glissent.')}</Card>
        <Sprints data={data} run={run} />
      </div>
    )
  const inSprint = data.stories.filter((s) => s.sprint_id === sprint.id)
  const people = peopleOf([
    ...inSprint.map((s) => ({ id: s.owner_id, name: s.owner })),
    ...(lines.data ?? []).map((w) => ({ id: w.assignee_id, name: w.assignee_name })),
  ])
  const board = boardOf(data.stories.filter((s) => keeps(person, s.owner_id)), sprint.id)
  const move = (s: StoryItem, to: StoryStatus) => {
    if (s.status === to || !data.can_contribute) return
    run(async () => {
      const next = await api.agile.patchStory(s.id, { status: to })
      notifyWithUndo(`« ${s.title} » : ${statusLabel[to].toLowerCase()}`, () => run(() => api.agile.patchStory(s.id, { status: s.status })), 'agile-undo')
      return next
    })
  }
  const drop = (e: DragEvent, to: StoryStatus) => {
    e.preventDefault()
    const s = data.stories.find((x) => x.id === dragged)
    if (s) move(s, to)
    setDragged(null)
    setOver(null)
  }
  const days = Math.max(1, (Date.parse(sprint.end_date) - Date.parse(sprint.start_date)) / 86_400_000 + 1)
  const elapsed = Math.min(days, Math.max(0, (Date.now() - Date.parse(sprint.start_date)) / 86_400_000))
  return (
    <div className="flex flex-col gap-4">
      <Card className="flex flex-wrap items-center gap-x-6 gap-y-2 p-4">
        <span className="font-semibold" {...target('sprint', sprint.id)}><CodeMark code={sprint.code} />{sprint.name}</span>
        {sprint.goal && <span className="text-muted">{tr('Objectif : {goal}', { goal: sprint.goal })}</span>}
        <span className="ml-auto flex items-center gap-3 text-[length:var(--sl-text-small)]">
          <span>{tr('{points_done} / {points} points finis', { points_done: sprint.points_done, points: sprint.points })}</span>
          <span className="h-2 w-40 overflow-hidden rounded-full bg-sunken" title={tr('Points finis')}>
            <span className="block h-full bg-calm" style={{ width: `${sprint.points ? (100 * sprint.points_done) / sprint.points : 0}%` }} />
          </span>
          <span className="text-muted">{tr('jour {ceil} / {days}', { ceil: Math.ceil(elapsed), days })}</span>
          {/* P22 (0.1.20) : clore depuis le tableau, en choisissant où vont les stories non finies */}
          {data.can_edit && sprint.kind === 'sprint' && sprint.status === 'active' && <CloseSprint data={data} sprint={sprint} run={run} variant="ghost" />}
        </span>
      </Card>
      <div className="flex flex-wrap items-center gap-3">
        <Segmented
          label={tr('Tableau du sprint')}
          value={mode}
          options={[
            ['tasks', tr('Par tâches')],
            ['stories', tr('Par stories')],
          ]}
          onChange={setMode}
        />
        <PersonFilter people={people} meId={me?.user.id} value={person} onChange={setPerson} />
      </div>
      {mode === 'tasks' && <SprintTaskBoard data={data} sprint={sprint} onOpen={onOpen} person={person} />}
      {mode === 'stories' && (
      <>
      <div className="-mx-4 flex snap-x gap-3 overflow-x-auto px-4 pb-2 lg:mx-0 lg:grid lg:grid-cols-3 lg:px-0">
        {(['todo', 'doing', 'done'] as const).map((col) => (
          <section
            key={col}
            aria-label={tr('{statusLabel}, {length} stories', { statusLabel: statusLabel[col], length: board[col].length })}
            onDragOver={(e) => {
              if (!dragged) return
              e.preventDefault()
              setOver(col)
            }}
            onDragLeave={() => setOver(null)}
            onDrop={(e) => drop(e, col)}
            className={cn('flex w-[min(300px,82vw)] shrink-0 snap-start flex-col gap-2 rounded-ui bg-sunken p-2.5 lg:w-auto', over === col && 'ring-2 ring-accent/50')}
          >
            <h2 className="m-0 flex justify-between px-1.5 pt-1 text-[length:var(--sl-text)] font-semibold">
              {statusLabel[col]}
              <span className="font-data font-normal text-muted">{tr('{pointsOf} pts', { pointsOf: pointsOf(board[col]) })}</span>
            </h2>
            <ul className="m-0 flex min-h-16 list-none flex-col gap-2 p-0">
              {board[col].map((s) => (
                <li
                  key={s.id}
                  draggable={data.can_contribute}
                  onDragStart={(e) => {
                    e.dataTransfer.setData('text/plain', s.id)
                    setDragged(s.id)
                  }}
                  onDragEnd={() => setDragged(null)}
                >
                  <StoryCard data={data} s={s} onOpen={() => onOpen(s.id)} onMove={data.can_contribute ? (to) => move(s, to) : undefined} />
                </li>
              ))}
            </ul>
          </section>
        ))}
      </div>
      <HelpFold id="agile-tableau">
        <ByDevice pointer={tr('Glissez une story d\'une colonne à l\'autre, ou ouvrez-la')} touch={tr('Ouvrez une story (appui long ou « … » : ses actions)')} />{' '}{tr('pour cocher ses critères : elle ne passe « Fini » que si ses tâches sont finies et la définition du fini respectée.')}</HelpFold>
      </>
      )}
    </div>
  )
}

function StoryCard({ data, s, onOpen, onMove }: { data: AgileData; s: StoryItem; onOpen: () => void; onMove?: (to: StoryStatus) => void }) {
  const dod = data.definitions.dod.length
  return (
    <div className={`flex flex-col gap-2 ${itemBox} p-3 transition-shadow hover:shadow-pop`}>
      <span className="flex items-start justify-between gap-2">
        <span className="flex flex-col items-start gap-1">
          <button type="button" onClick={onOpen} className="text-left font-semibold leading-snug hover:text-accent">
            <CodeMark code={s.code} fixed className="mr-1.5 font-normal" />
            {s.title}
          </button>
          <LabelChips ids={s.labels} />
          {s.blocked_reason && (
            <span className="rounded-ui-sm bg-rough/12 px-1.5 text-[length:var(--sl-text-min)] font-medium text-rough" title={s.blocked_reason}>
              {tr('Bloquée : {reason}', { reason: s.blocked_reason })}
            </span>
          )}
        </span>
        {onMove && (
          <Menu>
            <MenuTrigger asChild>
              <button type="button" aria-label={tr('Déplacer {title}', { title: s.title })} className="-mt-1 -mr-1 inline-flex min-h-11 min-w-11 items-center justify-center rounded-ui-xs px-1.5 text-muted hover:bg-sunken">
                ⋯
              </button>
            </MenuTrigger>
            <MenuContent>
              {(['todo', 'doing', 'done'] as const)
                .filter((x) => x !== s.status)
                .map((x) => (
                  <MenuItem key={x} onSelect={() => onMove(x)}>{tr('Passer « {statusLabel} »', { statusLabel: statusLabel[x] })}</MenuItem>
                ))}
            </MenuContent>
          </Menu>
        )}
      </span>
      <span className="flex flex-wrap items-center gap-1.5 text-[length:var(--sl-text-small)]">
        {s.kind && s.kind !== 'story' && <Badge>{kindLabel[s.kind]}</Badge>}
        <Badge tone={s.points === null ? 'swell' : 'neutral'}>{s.points === null ? tr('à estimer') : pts(s.points)}</Badge>
        {s.status !== 'done' && <span className="text-muted">{tr('fini : {length}/{dod}', { length: s.dod_checked.length, dod })}</span>}
        {s.owner && <span className="flex items-center gap-1 text-muted"><Initials name={s.owner} size={18} />{s.owner}</span>}
        {s.due_date && s.status !== 'done' && <span className="text-muted">· {tr('pour le {frDate}', { frDate: frDate(s.due_date) })}</span>}
      </span>
    </div>
  )
}

function Backlog({ data, run, onOpen }: { data: AgileData; run: Run; onOpen: (id: string) => void }) {
  const [title, setTitle] = useState('')
  const [points, setPoints] = useState('')
  const [newKind, setNewKind] = useState<StoryKind>('story')
  const [epicName, setEpicName] = useState('')
  const [dragged, setDragged] = useState<string | null>(null)
  const [overId, setOverId] = useState<string | null>(null)
  const [labelFilter, setLabelFilter] = useState('')
  const [labelling, setLabelling] = useState<StoryItem | null>(null)
  const backlog = backlogOf(data.stories)
  const listed = labelFilter ? backlog.filter((s) => s.labels?.includes(labelFilter)) : backlog
  const ids = backlog.map((s) => s.id)
  const targets = data.sprints.filter((s) => s.kind === 'sprint' && s.status !== 'closed')
  const qc = useQueryClient()
  const epics = useQuery({ queryKey: ['epics', data.project_id], queryFn: () => api.items.epics(data.project_id) })
  const setEpics = (e: Epic[]) => qc.setQueryData(['epics', data.project_id], e)
  const poker = useMutation({
    mutationFn: (sid: string) => api.agile.startPoker(sid),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['poker', data.project_id] })
      toast.success(tr('Tour de planning poker ouvert : rendez-vous dans « Rituels »'))
    },
    onError: (e: Error) => toast.error(e.message),
  })
  const groups: { epic: Epic | null; stories: StoryItem[] }[] = [
    ...(epics.data ?? []).map((e) => ({ epic: e, stories: listed.filter((s) => s.epic_id === e.id) })),
    { epic: null, stories: listed.filter((s) => !s.epic_id || !(epics.data ?? []).some((e) => e.id === s.epic_id)) },
  ].filter((g) => g.epic !== null || g.stories.length > 0)
  // Glisser-déposer (lot CF) : ranger par priorité, changer d'épic
  const dropOn = (target: StoryItem | null, epicId: string | null) => {
    const src = backlog.find((x) => x.id === dragged)
    setDragged(null)
    setOverId(null)
    if (!src || src.id === target?.id) return
    run(async () => {
      if ((src.epic_id ?? null) !== epicId) await api.agile.patchStory(src.id, { epic_id: epicId })
      return api.agile.order(data.project_id, placeBefore(ids, src.id, target?.id ?? null))
    })
  }
  const storyActions = (s: StoryItem, i: number): Action[] => [
    { heading: s.title },
    { label: tr('Ouvrir la story'), onSelect: () => onOpen(s.id) },
    ...(data.can_edit && targets.length
      ? (['separator', { heading: tr('Vers un sprint') }, ...targets.map((t) => ({ label: t.name, onSelect: () => run(() => assignStory(s, t)) }))] as Action[])
      : []),
    ...(data.can_edit
      ? ([
          'separator',
          { label: tr('Monter'), disabled: i === 0, onSelect: () => run(() => api.agile.order(data.project_id, moveId(ids, s.id, -1))) },
          { label: tr('Descendre'), disabled: i === ids.length - 1, onSelect: () => run(() => api.agile.order(data.project_id, moveId(ids, s.id, 1))) },
          { label: tr('Étiquettes…'), onSelect: () => setLabelling(s) },
        ] as Action[])
      : []),
    ...(data.can_contribute ? [{ label: tr('Estimer en planning poker'), onSelect: () => poker.mutate(s.id) }] : []),
  ]
  const row = (s: StoryItem) => {
    const i = ids.indexOf(s.id)
    return (
      <RowMenu key={s.id} actions={storyActions(s, i)}>
      <li
        tabIndex={data.can_edit ? 0 : undefined}
        aria-keyshortcuts={data.can_edit ? tr('Alt+ArrowUp Alt+ArrowDown') : undefined}
        onKeyDown={(e) => {
          // Clavier (lot CR) : Alt+↑ / Alt+↓ change la priorité, comme le glisser-déposer
          if (!data.can_edit || !e.altKey || e.target !== e.currentTarget) return
          if (e.key !== 'ArrowUp' && e.key !== 'ArrowDown') return
          e.preventDefault()
          const dir = e.key === 'ArrowUp' ? -1 : 1
          if ((dir < 0 && i === 0) || (dir > 0 && i === ids.length - 1)) return
          run(() => api.agile.order(data.project_id, moveId(ids, s.id, dir)))
          requestAnimationFrame(() => (e.currentTarget as HTMLElement | null)?.focus())
        }}
        draggable={data.can_edit}
        onDragStart={(e) => {
          e.dataTransfer.effectAllowed = 'move'
          e.dataTransfer.setData('text/plain', s.id)
          setDragged(s.id)
        }}
        onDragEnd={() => {
          setDragged(null)
          setOverId(null)
        }}
        onDragOver={(e) => {
          if (!dragged || !data.can_edit) return
          e.preventDefault()
          e.stopPropagation()
          setOverId(s.id)
        }}
        onDrop={(e) => {
          e.preventDefault()
          e.stopPropagation()
          dropOn(s, s.epic_id && (epics.data ?? []).some((x) => x.id === s.epic_id) ? s.epic_id : null)
        }}
        className={cn('flex flex-wrap items-center gap-2 border-b border-line px-5 py-2 last:border-0', dragged === s.id && 'opacity-40', overId === s.id && 'shadow-[inset_0_2px_0_var(--sl-accent)]')}
      >
        <span className="w-6 font-data text-muted">{i + 1}</span>
        {/* Au téléphone (rc.8), le titre prend toute la ligne ; points, état et actions passent dessous */}
        <button type="button" className="min-w-0 flex-1 text-left hover:text-accent max-lg:basis-[calc(100%-2rem)]" onClick={() => onOpen(s.id)}>
          <CodeMark code={s.code} fixed className="mr-1.5" />
          {s.title}
        </button>
        <span aria-hidden="true" className="w-6 lg:hidden" />
        <LabelChips ids={s.labels} />
        {s.kind && s.kind !== 'story' && <Badge tone={s.kind === 'bug' ? 'rough' : 'neutral'}>{kindLabel[s.kind]}</Badge>}
        <Badge tone={s.points === null ? 'swell' : 'neutral'}>{s.points === null ? tr('à estimer') : pts(s.points)}</Badge>
        {s.ready ? <Badge tone="calm">{tr('Prête')}</Badge> : <Badge>{tr('Pas prête')}</Badge>}
        {data.can_contribute && (
          <Button size="sm" variant="ghost" onClick={() => poker.mutate(s.id)} title={tr('Estimer en planning poker')}>{tr('Poker')}</Button>
        )}
        {data.can_edit && targets.length > 0 && (
          <span className="w-44">
            <Select
              aria-label={tr('Sprint pour {title}', { title: s.title })}
              value=""
              onChange={(e) => {
                // Lire la valeur tout de suite : le sélecteur contrôlé revient à « » avant
                // l'exécution de la mutation (cause du refus 422, FUN-001)
                const target = targets.find((t) => t.id === e.target.value)
                if (target) run(() => assignStory(s, target))
              }}
            >
              <option value="">{tr('Vers un sprint…')}</option>
              {targets.map((t) => (
                <option key={t.id} value={t.id}>
                  {t.name}
                </option>
              ))}
            </Select>
          </span>
        )}
        {/* Monter, descendre, étiquettes, poker : dans le menu (clic droit, appui long ou « … ») */}
        <ActionsButton actions={storyActions(s, i)} label={tr('Actions sur {title}', { title: s.title })} />
      </li>
      </RowMenu>
    )
  }
  return (
    <div className="grid gap-4">
      <Card className="min-w-0">
        {labelling && <LabelDialog title={`« ${labelling.title} »`} value={labelling.labels ?? []} onSave={(labels) => mustSucceed(run(() => api.agile.patchStory(labelling.id, { labels })))} onClose={() => setLabelling(null)} />}
        <CardHeader
          title={tr('Backlog · {length} stories · {pointsOf} points', { length: backlog.length, pointsOf: pointsOf(backlog) })}
          subtitle={
            <>
              {/* Au téléphone (rc.8), l'explication cède la place à la liste */}
              <span className="max-lg:hidden">{tr('Par épic, puis par priorité : la première est la prochaine à faire. « Prête » = définition du prêt respectée.')}<ByDevice pointer={tr(' Au clavier : Alt+↑ et Alt+↓ changent la priorité.')} />
              </span>
            </>
          }
          actions={<><BacklogImport data={data} /><LabelFilter value={labelFilter} onChange={setLabelFilter} /></>}
        />
        {(data.can_edit || data.can_contribute) && (
          <form
            className="flex flex-wrap gap-2 border-b border-line px-5 py-3"
            onSubmit={(e) => {
              e.preventDefault()
              if (title.trim().length < 3) return
              run(() => api.agile.addStory(data.project_id, { title: title.trim(), points: points === '' ? null : Number(points), kind: newKind }))
              setTitle('')
              setPoints('')
              setNewKind('story')
            }}
          >
            <Input aria-label={tr('Nouvelle story')} placeholder={tr('En tant que…, je veux…')} value={title} onChange={(e) => setTitle(e.target.value)} className="min-w-[220px] flex-1" />
            <span className="w-40">
              <Select aria-label={tr('Type de la nouvelle story')} value={newKind} onChange={(e) => setNewKind(e.target.value as StoryKind)}>
                {(Object.keys(kindLabel) as StoryKind[]).map((k) => (
                  <option key={k} value={k}>
                    {kindLabel[k]}
                  </option>
                ))}
              </Select>
            </span>
            {data.can_edit && (
            <span className="w-28">
              <Select aria-label={tr('Points de la nouvelle story')} value={points} onChange={(e) => setPoints(e.target.value)}>
                <option value="">{tr('Points…')}</option>
                {data.deck.map((v) => (
                  <option key={v} value={v}>
                    {v}
                  </option>
                ))}
              </Select>
            </span>
            )}
            <Button type="submit" size="sm" disabled={title.trim().length < 3}>{tr('Ajouter')}</Button>
          </form>
        )}
        {groups.map((g) => (
          <section key={g.epic?.id ?? 'none'} aria-label={g.epic ? tr('Épic {name}', { name: g.epic.name }) : tr('Sans épic')}>
            <h3
              onDragOver={(e) => {
                if (!dragged || !data.can_edit) return
                e.preventDefault()
                setOverId(`epic:${g.epic?.id ?? 'none'}`)
              }}
              onDrop={(e) => {
                e.preventDefault()
                dropOn(g.stories[0] ?? null, g.epic?.id ?? null)
              }}
              className={cn('m-0 flex items-baseline gap-2 border-b border-line bg-sunken px-5 py-1.5 text-[length:var(--sl-text-small)] font-semibold', overId === `epic:${g.epic?.id ?? 'none'}` && 'bg-accent-soft')}
            >
              <span className={cn('h-2 w-2 shrink-0 rounded-full', g.epic ? 'bg-accent' : 'bg-line-strong')} aria-hidden="true" />
              {g.epic ? <CodedName code={g.epic.code} name={g.epic.name} /> : tr('Sans épic')}
              <span className="font-data font-normal text-muted">{tr('{length} · {pointsOf} pts', { length: g.stories.length, pointsOf: pointsOf(g.stories) })}</span>
            </h3>
            {/* Objectif de l'épic (0.1.14) : une ou deux phrases sous son nom */}
            {g.epic && (data.can_edit ? (
              <div className="border-b border-line px-5 py-1.5 text-[length:var(--sl-text-small)]">
                <EditableText label={tr('Objectif de l’épic')} multiline maxLength={10000} value={g.epic.description ?? ''} placeholder={tr('Objectif de l’épic…')} images={{ kind: 'epic', id: g.epic.id }} onSave={(description) => void api.items.patchEpic(g.epic!.id, { description }).then(setEpics).catch((e: Error) => toast.error(e.message))} />
              </div>
            ) : g.epic.description ? (
              <RichText text={g.epic.description} className="border-b border-line px-5 py-1.5 text-[length:var(--sl-text-small)] text-muted" />
            ) : null)}
            <ol className="m-0 flex list-none flex-col p-0">
              {g.stories.map(row)}
              {g.epic && !g.stories.length && <li className="px-5 py-2 text-muted">{tr('Aucune story au backlog : glissez-en une ici.')}</li>}
            </ol>
          </section>
        ))}
        {!backlog.length && <p className="m-0 px-5 py-4 text-muted">{tr('Backlog vide.')}</p>}
        {data.can_edit && (
          <form
            className="flex gap-2 px-5 py-3"
            onSubmit={async (e) => {
              e.preventDefault()
              if (!epicName.trim()) return
              try {
                setEpics(await api.items.addEpic(data.project_id, epicName.trim()))
                setEpicName('')
              } catch (err) {
                toast.error((err as Error).message)
              }
            }}
          >
            <Input aria-label={tr('Nouvel épic')} placeholder={tr('Nouvel épic (grand ensemble de stories)')} value={epicName} onChange={(e) => setEpicName(e.target.value)} className="flex-1" />
            <Button type="submit" size="sm" variant="secondary" disabled={!epicName.trim()}>{tr('Créer l’épic')}</Button>
          </form>
        )}
      </Card>
    </div>
  )
}

/**
 * Feuille de route Scrum : le « Gantt » d'un projet Scrum se lit en sprints, pas en jours.
 * Une ligne par épic, une colonne par sprint, les stories dans leur sprint ; le backlog à droite.
 */
function Roadmap({ data, onOpen, run }: { data: AgileData; onOpen: (id: string) => void; run: Run }) {
  const [dragged, setDragged] = useState<string | null>(null)
  const epics = useQuery({ queryKey: ['epics', data.project_id], queryFn: () => api.items.epics(data.project_id) })
  const sprints = data.sprints.filter((s) => s.kind === 'sprint').sort((a, b) => a.start_date.localeCompare(b.start_date))
  const rows: { id: string; code?: string | null; name: string; match: (s: StoryItem) => boolean }[] = [
    ...(epics.data ?? []).map((e) => ({ id: e.id, code: e.code, name: e.name, match: (s: StoryItem) => s.epic_id === e.id })),
    { id: 'none', name: tr('Sans épic'), match: (s: StoryItem) => !s.epic_id || !(epics.data ?? []).some((e) => e.id === s.epic_id) },
  ]
  const cols: { id: string; code?: string | null; label: string; sub: string; current: boolean; closed: boolean; has: (s: StoryItem) => boolean }[] = [
    ...sprints.map((sp) => ({
      id: sp.id, code: sp.code,
      label: sp.name,
      sub: `${frDate(sp.start_date)} → ${frDate(sp.end_date)}`,
      current: sp.id === data.current_sprint_id,
      closed: sp.status === 'closed',
      has: (s: StoryItem) => s.sprint_id === sp.id,
    })),
    { id: 'backlog', label: tr('Backlog'), sub: tr('à planifier'), current: false, closed: false, has: (s: StoryItem) => !s.sprint_id || !sprints.some((sp) => sp.id === s.sprint_id) },
  ]
  const tone: Record<StoryStatus, string> = { todo: 'border-line bg-surface', doing: 'border-accent/50 bg-accent-soft', done: 'border-calm/40 bg-calm/10 text-muted' }
  return (
    <Card role="region" tabIndex={0} aria-label={tr('Épics par sprint, défilant')} className="min-w-0 overflow-x-auto">
      <CardHeader title={tr('Feuille de route')} subtitle={tr('Épics par sprint : ce qui est livré, en cours et à venir. Glissez une story d\'un sprint à l\'autre, ou vers le backlog.')} />
      <table className="w-full min-w-[720px] table-fixed border-collapse text-[length:var(--sl-text-small)]">
        <caption className="sr-only">{tr('Épics par sprint')}</caption>
        <thead>
          <tr>
            <th className="sticky left-0 w-44 bg-surface px-3 py-2 text-left font-normal text-muted">{tr('Épic')}</th>
            {cols.map((c) => (
              <th key={c.id} className={cn('w-52 min-w-52 border-l border-line px-2 py-2 text-left font-normal', c.current && 'bg-accent-soft')}>
                <span className={cn('block font-semibold', c.closed && 'text-muted')}>
                  <CodeMark code={c.code} />{c.label}
                  {c.current ? tr(' · en cours') : ''}
                </span>
                <span className="text-[length:var(--sl-text-small)] text-muted">{c.sub}</span>
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => {
            const stories = data.stories.filter(r.match)
            if (r.id === 'none' && !stories.length) return null
            return (
              <tr key={r.id} className="border-t border-line align-top">
                <th className="sticky left-0 bg-surface px-3 py-2 text-left font-semibold">
                  <CodeMark code={r.code} />{r.name}
                  <span className="block text-[length:var(--sl-text-min)] font-normal text-muted">{tr('{pointsOf} / {pointsOf2} pts finis', { pointsOf: pointsOf(stories.filter((s) => s.status === 'done')), pointsOf2: pointsOf(stories) })}</span>
                </th>
                {cols.map((c) => (
                  <td
                    key={c.id}
                    onDragOver={(e) => {
                      if (dragged && data.can_edit && !c.closed) e.preventDefault()
                    }}
                    onDrop={(e) => {
                      e.preventDefault()
                      const s = data.stories.find((x) => x.id === dragged)
                      setDragged(null)
                      if (!s || c.closed) return
                      const to = c.id === 'backlog' ? null : c.id
                      if ((s.sprint_id ?? null) !== to) run(() => api.agile.patchStory(s.id, { sprint_id: to }))
                    }}
                    className={cn('border-l border-line px-1.5 py-1.5', c.current && 'bg-accent-soft/40')}
                  >
                    <span className="flex flex-col gap-1">
                      {stories.filter(c.has).map((s) => (
                        <button
                          key={s.id}
                          type="button"
                          draggable={data.can_edit && s.status !== 'done'}
                          onDragStart={(e) => {
                            e.dataTransfer.setData('text/plain', s.id)
                            setDragged(s.id)
                          }}
                          onDragEnd={() => setDragged(null)}
                          onClick={() => onOpen(s.id)}
                          className={cn('truncate rounded-ui-xs border px-1.5 py-0.5 text-left hover:border-accent', tone[s.status], dragged === s.id && 'opacity-40')}
                          title={s.code ? `${s.code} ${s.title}` : s.title}
                        >
                          <CodeMark code={s.code} />{s.title}
                          {s.points !== null && <span className="ml-1 font-data text-muted">{s.points}</span>}
                        </button>
                      ))}
                    </span>
                  </td>
                ))}
              </tr>
            )
          })}
        </tbody>
      </table>
    </Card>
  )
}

// --- Métriques ---

export const FRAME: Frame = { width: 560, height: 220, pad: { top: 12, right: 12, bottom: 26, left: 34 } }

/** Valeurs d'un graphique en tableau : première colonne, l'abscisse ; puis une colonne par série */
export interface ChartValues {
  columns: string[]
  rows: (string | number | null)[][]
  /** Clé stable de chaque ligne (date ISO…) ; à défaut, la première colonne */
  keys?: string[]
}

/**
 * Graphique d'une analyse (burndown, burnup, vélocité, flux, courbe en S). Accessibilité (RGAA 1.1,
 * 1.6 et 3.1, 0.9.1) : l'image porte le nom du graphique, et « Voir les valeurs » ouvre le tableau
 * de ses données, lisible sans la couleur et par un lecteur d'écran.
 */
export function Chart({ title, values, max, labels, children, legend, bars = false }: { title: string; values: ChartValues; max: number; labels: string[]; children: ReactNode; legend: [string, string][]; bars?: boolean }) {
  const { width, height, pad } = FRAME
  const y = (v: number) => height - pad.bottom - ((height - pad.top - pad.bottom) * v) / (max || 1)
  const step = Math.max(1, Math.ceil(labels.length / 6))
  // Clé des lignes de « Voir les valeurs » (0.9.2) : tirée des données, jamais de la position ;
  // une abscisse répétée (deux sprints du même nom) reçoit un suffixe
  const keyOf = new Map<ChartValues['rows'][number], string>()
  const seen = new Map<string, number>()
  values.rows.forEach((row, i) => {
    const base = values.keys?.[i] ?? String(row[0])
    const n = seen.get(base) ?? 0
    seen.set(base, n + 1)
    keyOf.set(row, n ? `${base}~${n}` : base)
  })
  return (
    <figure className="m-0 flex flex-col gap-2">
      <svg viewBox={`0 0 ${width} ${height}`} className="w-full" role="img" aria-label={title}>
        {ticks(max).map((t) => (
          <g key={t}>
            <line x1={pad.left} x2={width - pad.right} y1={y(t)} y2={y(t)} stroke="var(--sl-line)" />
            <text x={pad.left - 6} y={y(t) + 4} textAnchor="end" fontSize="11" fill="var(--sl-muted)">
              {t}
            </text>
          </g>
        ))}
        {labels.map((l, i) =>
          i % step === 0 ? (
            <text key={i} x={bars ? pad.left + ((width - pad.left - pad.right) * (i + 0.5)) / Math.max(labels.length, 1) : pad.left + ((width - pad.left - pad.right) * i) / Math.max(labels.length - 1, 1)} y={height - 8} textAnchor="middle" fontSize="11" fill="var(--sl-muted)">
              {l}
            </text>
          ) : null,
        )}
        {children}
      </svg>
      <figcaption className="flex flex-wrap gap-4 text-[length:var(--sl-text-small)] text-muted">
        {legend.map(([color, label]) => (
          <span key={label} className="flex items-center gap-1.5">
            <span className="inline-block h-2.5 w-2.5 rounded-sm" style={{ background: color }} />
            {label}
          </span>
        ))}
      </figcaption>
      <Detail label={tr('Voir les valeurs')} defaultOpen={false} bare className="text-[length:var(--sl-text-small)]">
        <DataTable
          caption={title}
          captionHidden
          density="compact"
          phone="scroll"
          columns={values.columns.map((header, i) => ({ key: String(i), header, cell: (row: (string | number | null)[]) => row[i] ?? '—', align: i ? ('end' as const) : ('start' as const) }))}
          rows={values.rows}
          rowKey={(row) => keyOf.get(row) ?? String(row[0])}
          empty={tr('Aucune valeur.')}
        />
      </Detail>
    </figure>
  )
}

export const short = (iso: string) => frDate(iso, false).replace(/\.$/, '')

function Metrics({ data }: { data: AgileData }) {
  const sprints = data.sprints.filter((s) => s.kind === 'sprint' && s.status !== 'planned')
  const [sprintId, setSprintId] = useState(data.current_sprint_id ?? sprints[sprints.length - 1]?.id ?? '')
  const project = useQuery({ queryKey: ['agile-metrics', data.project_id], queryFn: () => api.agile.metrics(data.project_id) })
  const sprint = useQuery({ queryKey: ['agile-metrics', data.project_id, sprintId], queryFn: () => api.agile.sprintMetrics(sprintId), enabled: Boolean(sprintId) })
  const [unit, setUnit] = useState<'points' | 'hours'>('points')
  const hasHours = (sprint.data?.burndown_hours.length ?? 0) > 0
  const bd = (unit === 'hours' && hasHours ? sprint.data?.burndown_hours : sprint.data?.burndown) ?? []
  const bu = sprint.data?.burnup ?? []
  const v = project.data?.velocity
  const cfd = project.data?.cumulative_flow ?? []
  const flow = project.data?.flow_times
  const bdMax = Math.max(1, ...bd.map((r) => r.ideal))
  const buMax = Math.max(1, ...bu.map((r) => r.scope ?? 0))
  const vMax = Math.max(1, ...(v?.sprints ?? []).map((s) => Math.max(s.committed, s.done)))
  const areas = stackedAreas(cfd, FRAME)
  const cfdMax = Math.max(1, ...cfd.map((r) => r.todo + r.doing + r.done))
  return (
    <div className="grid gap-5 lg:grid-cols-2 [&>*]:min-w-0">
      <Card className="flex flex-col gap-3 p-5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="m-0 text-[length:var(--sl-panel-title)] font-display-style">{tr('Burndown')}</h2>
          {hasHours && (
            <Segmented
              label={tr('Unité du burndown')}
              value={unit}
              options={[
                ['points', tr('Points')],
                ['hours', tr('Heures')],
              ]}
              onChange={setUnit}
            />
          )}
          <span className="w-44">
            <Select aria-label={tr('Sprint')} value={sprintId} onChange={(e) => setSprintId(e.target.value)}>
              {sprints.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.name}
                </option>
              ))}
            </Select>
          </span>
        </div>
        <Chart title={tr('Burndown')} values={{ columns: [tr('Date'), tr('Idéal'), unit === 'hours' && hasHours ? tr('Heures restantes') : tr('Points restants')], rows: bd.map((r) => [short(r.date), r.ideal, r.remaining]), keys: bd.map((r) => r.date) }} max={bdMax} labels={bd.map((r) => short(r.date))} legend={[['var(--sl-line-strong)', tr('Idéal')], ['var(--sl-accent)', unit === 'hours' && hasHours ? tr('Heures restantes') : tr('Points restants')]]}>
          <path d={linePath(bd.map((r) => r.ideal), FRAME, bdMax)} fill="none" stroke="var(--sl-line-strong)" strokeWidth="2" strokeDasharray="5 4" />
          <path d={linePath(bd.map((r) => r.remaining), FRAME, bdMax)} fill="none" stroke="var(--sl-accent)" strokeWidth="2.5" />
        </Chart>
      </Card>
      <Card className="flex flex-col gap-3 p-5">
        <h2 className="m-0 text-[length:var(--sl-panel-title)] font-display-style">{tr('Burnup')}</h2>
        <Chart title={tr('Burnup')} values={{ columns: [tr('Date'), tr('Périmètre'), tr('Points finis')], rows: bu.map((r) => [short(r.date), r.scope, r.done]), keys: bu.map((r) => r.date) }} max={buMax} labels={bu.map((r) => short(r.date))} legend={[['var(--sl-swell)', tr('Périmètre')], ['var(--sl-calm)', tr('Points finis')]]}>
          <path d={linePath(bu.map((r) => r.scope), FRAME, buMax)} fill="none" stroke="var(--sl-swell)" strokeWidth="2" />
          <path d={linePath(bu.map((r) => r.done), FRAME, buMax)} fill="none" stroke="var(--sl-calm)" strokeWidth="2.5" />
        </Chart>
      </Card>
      <Card className="flex flex-col gap-3 p-5">
        <h2 className="m-0 text-[length:var(--sl-panel-title)] font-display-style">{tr('Vélocité {v}', { v: v?.average !== null && v?.average !== undefined ? tr('· {average} pts en moyenne', { average: v.average }) : '' })}</h2>
        <Chart bars title={tr('Vélocité')} values={{ columns: [tr('Sprint'), tr('Engagés'), tr('Finis')], rows: (v?.sprints ?? []).map((s) => [s.name, s.committed, s.done]) }} max={vMax} labels={(v?.sprints ?? []).map((s) => s.name.replace('Sprint ', 'S'))} legend={[['var(--sl-line-strong)', tr('Engagés')], ['var(--sl-accent)', tr('Finis')]]}>
          {(v?.sprints ?? []).map((s, i, all) => {
            const { width, height, pad } = FRAME
            const slot = (width - pad.left - pad.right) / Math.max(all.length, 1)
            const cx = pad.left + slot * (i + 0.5)
            const h = (val: number) => ((height - pad.top - pad.bottom) * val) / vMax
            return (
              <g key={s.name}>
                <rect x={cx - 18} y={height - pad.bottom - h(s.committed)} width={16} height={h(s.committed)} rx={3} fill="var(--sl-line-strong)" />
                <rect x={cx + 2} y={height - pad.bottom - h(s.done)} width={16} height={h(s.done)} rx={3} fill="var(--sl-accent)" />
              </g>
            )
          })}
        </Chart>
        {v && v.excluded.length > 0 && <p className="m-0 text-[length:var(--sl-text-small)] text-muted">{tr('Hors vélocité : {join}.', { join: v.excluded.join(', ') })}</p>}
      </Card>
      <Card className="flex flex-col gap-3 p-5">
        <h2 className="m-0 text-[length:var(--sl-panel-title)] font-display-style">{tr('Flux cumulé')}</h2>
        <Chart title={tr('Flux cumulé')} values={{ columns: [tr('Date'), tr('Fini'), tr('En cours'), tr('À faire')], rows: cfd.map((r) => [short(r.date), r.done, r.doing, r.todo]), keys: cfd.map((r) => r.date) }} max={cfdMax} labels={cfd.map((r) => short(r.date))} legend={[['var(--sl-calm)', tr('Fini')], ['var(--sl-accent)', tr('En cours')], ['var(--sl-line-strong)', tr('À faire')]]}>
          <path d={areas.done} fill="var(--sl-calm)" opacity="0.55" />
          <path d={areas.doing} fill="var(--sl-accent)" opacity="0.5" />
          <path d={areas.todo} fill="var(--sl-line-strong)" opacity="0.6" />
        </Chart>
        {/* Moins de 5 stories finies : pas de statistique (audit du 16/11 : « 0 j » sur une story) */}
        {flow && flow.lead.count < 5 && (
          <p className="m-0 text-muted">{tr('Délai de traversée et temps de cycle : pas assez de stories finies ({count} sur 5).', { count: flow.lead.count })}</p>
        )}
        {flow && flow.lead.count >= 5 && (
          <dl className="m-0 grid grid-cols-2 gap-3">
            <div className="rounded-ui-sm bg-sunken p-3">
              <dt className="text-[length:var(--sl-text-small)] text-muted">{tr('Délai de traversée (création → fini)')}</dt>
              <dd className="m-0 font-data text-[length:var(--sl-card-title)] font-semibold">{flow.lead.average ?? '—'} j</dd>
              <dd className="m-0 text-[length:var(--sl-text-min)] text-muted">{tr('85 % en moins de {v} j · {count} stories', { v: flow.lead.p85 ?? '—', count: flow.lead.count })}</dd>
            </div>
            <div className="rounded-ui-sm bg-sunken p-3">
              <dt className="text-[length:var(--sl-text-small)] text-muted">{tr('Temps de cycle (démarrage → fini)')}</dt>
              <dd className="m-0 font-data text-[length:var(--sl-card-title)] font-semibold">{flow.cycle.average ?? '—'} j</dd>
              <dd className="m-0 text-[length:var(--sl-text-min)] text-muted">{tr('85 % en moins de {v} j', { v: flow.cycle.p85 ?? '—' })}</dd>
            </div>
          </dl>
        )}
      </Card>
    </div>
  )
}

// --- Définitions ---

function Definitions({ data, run }: { data: AgileData; run: Run }) {
  const [dor, setDor] = useState(data.definitions.dor)
  const [dod, setDod] = useState(data.definitions.dod)
  const dirty = JSON.stringify([dor, dod]) !== JSON.stringify([data.definitions.dor, data.definitions.dod])
  const editor = (title: string, hint: string, items: typeof dor, set: (v: typeof dor) => void) => (
    <Card className="flex flex-col">
      <CardHeader title={title} subtitle={hint} />
      <ul className="m-0 flex list-none flex-col gap-2 p-4">
        {items.map((c, i) => (
          <li key={c.id} className="flex gap-2">
            {data.can_edit ? (
              <>
                <Input aria-label={tr('Critère {v}', { v: i + 1 })} value={c.text} onChange={(e) => set(items.map((x, j) => (j === i ? { ...x, text: e.target.value } : x)))} className="min-w-0 flex-1" />
                <Button size="sm" variant="ghost" aria-label={tr('Retirer {text}', { text: c.text })} onClick={() => set(items.filter((_, j) => j !== i))}>
                  ×
                </Button>
              </>
            ) : (
              <span>• {c.text}</span>
            )}
          </li>
        ))}
        {data.can_edit && (
          <li>
            <Button size="sm" variant="secondary" onClick={() => set([...items, { id: `c${Date.now().toString(36)}`, text: 'Nouveau critère' }])}>{tr('Ajouter un critère')}</Button>
          </li>
        )}
      </ul>
    </Card>
  )
  return (
    <div className="flex flex-col gap-4">
      <div className="grid gap-4 lg:grid-cols-2 [&>*]:min-w-0">
        {editor(tr('Définition du prêt'), tr('Une story peut entrer dans un sprint quand…'), dor, setDor)}
        {editor(tr('Définition du fini'), tr('Une story ne passe « Fini » que si tout est coché.'), dod, setDod)}
      </div>
      {data.can_edit && dirty && (
        <div className="flex justify-end gap-2">
          <Button
            variant="ghost"
            onClick={() => {
              setDor(data.definitions.dor)
              setDod(data.definitions.dod)
            }}
          >{tr('Annuler')}</Button>
          <Button onClick={() => run(() => api.agile.definitions(data.project_id, { dor: dor.filter((c) => c.text.trim().length >= 2), dod: dod.filter((c) => c.text.trim().length >= 2) }))}>{tr('Enregistrer')}</Button>
        </div>
      )}
    </div>
  )
}
