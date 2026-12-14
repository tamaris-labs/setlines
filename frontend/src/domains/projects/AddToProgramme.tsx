/**
 * « + » d'un programme (0.8.2, retour du 04/12) : lui ajouter un projet, nouveau ou existant.
 * Nouveau : l'écran Nouveau projet, prérempli « Sous-projet de ». Existant : le serveur propose
 * les projets que la personne modifie et qui peuvent s'y rattacher ; il redit le motif d'un refus.
 */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { IconPlus } from '@tabler/icons-react'

import { api, type ProjectDetail } from '../../api'
import { Button } from '../../components/ui/Button'
import { EmptyState } from '../../components/ui/EmptyState'
import { Field, Select } from '../../components/ui/Field'
import { FormShell } from '../../components/ui/FormShell'
import { Menu, MenuContent, MenuItem, MenuTrigger } from '../../components/ui/Menu'
import { QueryState } from '../../components/ui/QueryState'
import { toast } from '../../components/ui/toast'
import { tr } from '../../lib/i18n'

/** Adresse de Nouveau projet préremplie sous ce programme. */
const newInProgramme = (programmeId: string) => `#/nouveau?parent=${programmeId}`

export function AddToProgramme({ programme }: { programme: ProjectDetail }) {
  const [existing, setExisting] = useState(false)
  const label = tr('Ajouter un projet au programme')
  return (
    <>
      <Menu>
        <MenuTrigger asChild>
          <Button size="icon" variant="ghost" aria-label={label} title={label}>
            <IconPlus size={18} aria-hidden="true" />
          </Button>
        </MenuTrigger>
        <MenuContent>
          <MenuItem onSelect={() => (window.location.hash = newInProgramme(programme.id))}>{tr('Nouveau projet dans ce programme')}</MenuItem>
          <MenuItem onSelect={() => setExisting(true)}>{tr('Ajouter un projet existant…')}</MenuItem>
        </MenuContent>
      </Menu>
      {existing && <AddExisting programme={programme} onClose={() => setExisting(false)} />}
    </>
  )
}

function AddExisting({ programme: g, onClose }: { programme: ProjectDetail; onClose: () => void }) {
  const qc = useQueryClient()
  const options = useQuery({ queryKey: ['attachable', g.id], queryFn: () => api.project.attachable(g.id) })
  const [chosen, setChosen] = useState('')
  const attach = useMutation({
    mutationFn: () => api.project.attach(chosen, g.id),
    onSuccess: () => {
      void qc.invalidateQueries()
      toast.success(tr('Projet rattaché au programme'))
    },
  })
  const projects = options.data ?? []
  return (
    <FormShell
      variant="center"
      open
      onClose={onClose}
      title={tr('Ajouter un projet existant à « {name} »', { name: g.name })}
      validate={() => (chosen ? [] : [{ field: 'project_id', text: tr('Choisissez un projet') }])}
      onSubmit={() => attach.mutateAsync()}
      submitLabel={projects.length > 0 ? tr('Rattacher au programme') : undefined}
    >
      <QueryState
        query={options}
        isEmpty={(list) => list.length === 0}
        empty={<EmptyState size="block">{tr('Aucun des projets que vous modifiez ne peut rejoindre ce programme.')}</EmptyState>}
        fallback={tr('La liste des projets n’a pas pu être chargée.')}
      >
        {() => (
        <>
          <Field name="project_id" label={tr('Projet')}>
            {(id, d, invalid) => (
              <Select id={id} aria-describedby={d} aria-invalid={invalid} value={chosen} onChange={(e) => setChosen(e.target.value)}>
                <option value="">{tr('Choisir un projet')}</option>
                {projects.map((x) => <option key={x.id} value={x.id}>{x.name}</option>)}
              </Select>
            )}
          </Field>
          <p className="m-0 text-[length:var(--sl-text-small)] text-muted">
            {tr('Le projet devient un sous-projet du programme, dans son portefeuille. Son planning, son budget et son équipe ne changent pas. Les personnes qui ont accès au programme auront accès au projet.')}
          </p>
        </>
        )}
      </QueryState>
    </FormShell>
  )
}
