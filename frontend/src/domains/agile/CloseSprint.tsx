import { useState } from 'react'

import { api, type AgileData, type SprintItem } from '../../api'
import { Button } from '../../components/ui/Button'
import { RadioGroup } from '../../components/ui/Field'
import { FormShell } from '../../components/ui/FormShell'
import { tr } from '../../lib/i18n'

/** Sprints planifiés qui peuvent recevoir les stories non finies, du plus proche au plus lointain. */
export function carryTargets(sprints: SprintItem[], from: SprintItem): SprintItem[] {
  return sprints
    .filter((s) => s.kind === 'sprint' && s.status === 'planned' && s.id !== from.id)
    .sort((a, b) => a.start_date.localeCompare(b.start_date))
}

/**
 * Clore un sprint (P22, 0.1.20) : depuis son tableau ou la liste des sprints, en choisissant où
 * vont les stories non finies, au sprint suivant (proposé d'office) ou au backlog.
 */
export function CloseSprint({ data, sprint, run, variant = 'secondary' }: { data: AgileData; sprint: SprintItem; run: (fn: () => Promise<AgileData>) => void; variant?: 'secondary' | 'ghost' }) {
  const [open, setOpen] = useState(false)
  const left = data.stories.filter((s) => s.sprint_id === sprint.id && s.status !== 'done')
  const targets = carryTargets(data.sprints, sprint)
  const [to, setTo] = useState<string>('')
  const show = () => {
    setTo(targets[0]?.id ?? '')
    setOpen(true)
  }
  return (
    <>
      <Button size="sm" variant={variant} onClick={show}>{tr('Clore le sprint')}</Button>
      {open && (
        <FormShell
          variant="center"
          onClose={() => setOpen(false)}
          title={tr('Clore « {name} » ?', { name: sprint.name })}
          description={tr('Un sprint clos ne se rouvre pas ; ses points finis entrent dans la vélocité.')}
          onSubmit={async () => {
            // L'appel est attendu ici : un refus (sprint déjà clos) garde la fenêtre ouverte ; run
            // ne fait qu'appliquer la réponse
            const next = await api.agile.patchSprint(sprint.id, { status: 'closed', carry_to: to || null })
            run(() => Promise.resolve(next))
          }}
          submitLabel={tr('Clore le sprint')}
          dirty={false}
        >
          {left.length === 0 ? (
            <p className="m-0">{tr('Toutes ses stories sont finies.')}</p>
          ) : (
            <RadioGroup
              name="carry_to"
              label={left.length > 1 ? tr('{n} stories ne sont pas finies. Elles vont :', { n: left.length }) : tr('Une story n’est pas finie. Elle va :')}
              value={to}
              onChange={setTo}
              options={[
                ...targets.slice(0, 2).map((t) => ({ value: t.id, label: tr('au sprint « {name} »', { name: t.name }) })),
                { value: '', label: tr('en tête du backlog') },
              ]}
            />
          )}
        </FormShell>
      )}
    </>
  )
}
