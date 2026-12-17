import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'

import { api, type WorkItem } from '../../api'
import { day, pct } from '../../lib/format'
import { Button } from '../../components/ui/Button'
import { CodeMark } from '../../components/ui/CodeMark'
import { Dialog, DialogContent } from '../../components/ui/Dialog'
import { toast } from '../../components/ui/toast'
import { tr } from '../../lib/i18n'

const STEPS = [0, 25, 50, 75, 100]

/**
 * « Mettre à jour mes tâches » (rc.14, cadrage § 1) : sur place, sans quitter la fiche, les seules
 * tâches de la personne sur ce projet (les siennes ou celles de son équipe), leur pourcentage et
 * « Fait ». Même enregistrement que la fiche de tâche ; le planning reste à un lien.
 */
export function MyTasksPanel({ projectId, projectName, planningHref, open, onOpenChange }: { projectId: string; projectName: string; planningHref: string; open: boolean; onOpenChange: (open: boolean) => void }) {
  const qc = useQueryClient()
  const work = useQuery({ queryKey: ['me', 'work'], queryFn: api.work.mine, enabled: open })
  // Une tâche terminée sort de « Mon travail » : elle reste ici, « Faite », jusqu'à la fermeture
  const [finished, setFinished] = useState<WorkItem[]>([])
  const listed = (work.data ?? []).filter((w) => w.kind === 'task' && w.project_id === projectId && w.can_update && w.via !== 'votre projet')
  const tasks = [...listed.filter((t) => !finished.some((f) => f.id === t.id)), ...finished]
  const save = useMutation({
    mutationFn: ({ task, progress }: { task: WorkItem; progress: number }) =>
      api.plan.apply(projectId, { updates: [{ id: task.id, progress }], add_dependencies: [], remove_dependencies: [], label: tr('Avancement') }),
    onSuccess: (_, { task, progress }) => {
      if (progress >= 100) setFinished((f) => [...f.filter((x) => x.id !== task.id), { ...task, progress: 100 }])
      qc.invalidateQueries({ queryKey: ['me', 'work'] })
      qc.invalidateQueries({ queryKey: ['project', projectId] })
      qc.invalidateQueries({ queryKey: ['plan', projectId] })
      toast.success(`${task.title} : ${pct(progress)}`)
    },
    onError: (e: Error) => toast.error(e.message),
  })

  return (
    <Dialog
      open={open}
      onOpenChange={(o) => {
        if (!o) setFinished([])
        onOpenChange(o)
      }}
    >
      <DialogContent side title={tr('Mes tâches')} description={tr('Vos tâches sur {projectName}, et celles de votre équipe.', { projectName })}>
        {work.isPending ? (
          <p className="m-0 text-muted">{tr('Chargement…')}</p>
        ) : tasks.length === 0 ? (
          <p className="m-0 text-muted">{tr('Aucune tâche ne vous est confiée sur ce projet.')}</p>
        ) : (
          <ul className="m-0 flex list-none flex-col divide-y divide-line p-0">
            {tasks.map((t) => (
              <TaskRow key={t.id} task={t} busy={save.isPending} onSave={(progress) => save.mutate({ task: t, progress })} />
            ))}
          </ul>
        )}
        <a href={planningHref} className="mt-4 inline-block font-semibold text-accent" onClick={() => onOpenChange(false)}>{tr('Voir dans le planning')}</a>
      </DialogContent>
    </Dialog>
  )
}

function TaskRow({ task, busy, onSave }: { task: WorkItem; busy: boolean; onSave: (progress: number) => void }) {
  const [value, setValue] = useState(task.progress ?? 0)
  const done = (task.progress ?? 0) >= 100
  return (
    <li className="flex flex-col gap-2 py-3">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <span className="min-w-0 font-semibold"><CodeMark code={task.code} />{task.title}</span>
        <span className={task.late ? 'text-rough' : 'text-muted'}>
          {task.due ? `${task.late ? tr('en retard · ') : ''}fin ${day(task.due)}` : ''}
          {task.via !== 'vous' ? ` · ${task.via}` : ''}
        </span>
      </div>
      <div className="flex flex-wrap items-center gap-2">
        <label className="flex items-center gap-2">
          <span className="sr-only">{tr('Avancement de {title}', { title: task.title })}</span>
          <input
            type="range"
            min={0}
            max={100}
            step={5}
            list={`pas-${task.id}`}
            value={value}
            disabled={busy || done}
            onChange={(e) => setValue(Number(e.target.value))}
            onPointerUp={() => value !== task.progress && onSave(value)}
            onKeyUp={(e) => ['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(e.key) && value !== task.progress && onSave(value)}
            className="w-44"
          />
          <datalist id={`pas-${task.id}`}>
            {STEPS.map((s) => (
              <option key={s} value={s} />
            ))}
          </datalist>
          <span className="w-12 text-right font-data">{pct(value)}</span>
        </label>
        <Button
          size="sm"
          variant={done ? 'ghost' : 'secondary'}
          disabled={busy || done}
          onClick={() => {
            setValue(100)
            onSave(100)
          }}
        >
          {done ? tr('Faite') : tr('Fait')}
        </Button>
      </div>
    </li>
  )
}
