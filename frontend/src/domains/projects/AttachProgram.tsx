/**
 * Rattacher un projet existant à un programme (0.6.9, decoupage-0.6.md § 12.44) : ouvert depuis
 * le menu « … » du projet. Le serveur propose les programmes que la personne lit et qui peuvent
 * l'accueillir, puis les projets qu'elle modifie et qui deviendraient programme (0.8.2) : un
 * avertissement le dit avant de confirmer. Il redit le motif d'un refus.
 */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'

import { api, type ProjectDetail } from '../../api'
import { ErrorNotice } from '../../components/ui/ErrorNotice'
import { Field, Select } from '../../components/ui/Field'
import { FormShell } from '../../components/ui/FormShell'
import { toast } from '../../components/ui/toast'
import { tr } from '../../lib/i18n'

export function AttachProgram({ project: p, open, onOpenChange }: { project: ProjectDetail; open: boolean; onOpenChange: (open: boolean) => void }) {
  const qc = useQueryClient()
  const options = useQuery({ queryKey: ['attach-options', p.id], queryFn: () => api.project.attachOptions(p.id) })
  const [target, setTarget] = useState('')
  // Rien de présélectionné : un rattachement se choisit (vérification par profils, 0.6.9)
  const chosen = target
  const attach = useMutation({
    mutationFn: () => api.project.attach(p.id, chosen),
    onSuccess: (out) => {
      qc.setQueryData(['project', p.id], out)
      void qc.invalidateQueries()
      toast.success(becomes ? tr('Projet rattaché : « {name} » est devenu un programme', { name: becomes.name }) : tr('Projet rattaché au programme'))
    },
  })
  const all = options.data ?? []
  const programmes = all.filter((x) => !x.becomes_programme)
  const projects = all.filter((x) => x.becomes_programme)
  const becomes = projects.find((x) => x.id === chosen)
  return (
    <FormShell
      variant="center"
      open={open}
      onClose={() => onOpenChange(false)}
      title={tr('Rattacher « {name} » à un programme', { name: p.name })}
      validate={() => (chosen ? [] : [{ field: 'program_id', text: tr('Choisissez un programme') }])}
      onSubmit={() => attach.mutateAsync()}
      submitLabel={all.length > 0 ? (becomes ? tr('Rattacher et en faire un programme') : tr('Rattacher au programme')) : undefined}
    >
      {options.isPending ? (
        <p className="m-0 text-muted">{tr('Chargement…')}</p>
      ) : options.isError ? (
        <ErrorNotice error={options.error} fallback={tr('La liste des programmes n’a pas pu être chargée.')} onRetry={() => void options.refetch()} />
      ) : all.length === 0 ? (
        <p role="status" className="m-0">{tr('Aucun programme ne peut accueillir ce projet parmi ceux que vous consultez.')}</p>
      ) : (
        <>
          <Field name="program_id" label={tr('Programme')}>
            {(id, d, invalid) => (
              <Select id={id} aria-describedby={d} aria-invalid={invalid} value={chosen} onChange={(e) => setTarget(e.target.value)}>
                <option value="">{tr('Choisir un programme')}</option>
                {programmes.length > 0 && (
                  <optgroup label={tr('Programmes')}>
                    {programmes.map((x) => <option key={x.id} value={x.id}>{x.name}</option>)}
                  </optgroup>
                )}
                {projects.length > 0 && (
                  <optgroup label={tr('Projets, qui deviendront programmes')}>
                    {projects.map((x) => <option key={x.id} value={x.id}>{x.name}</option>)}
                  </optgroup>
                )}
              </Select>
            )}
          </Field>
          {becomes && (
            <p role="status" className="m-0 rounded-ui-sm border border-swell/40 bg-swell/10 px-3 py-2">
              {tr('« {name} » deviendra un programme : sa synthèse, son avancement et ses montants viendront de ses sous-projets.', { name: becomes.name })}
            </p>
          )}
          <p className="m-0 text-[length:var(--sl-text-small)] text-muted">
            {p.rank !== null
              ? tr('Le projet devient un sous-projet du programme, dans son portefeuille, et quitte le classement des projets. Son planning, son budget et son équipe ne changent pas. Les personnes qui ont accès au programme auront accès au projet.')
              : tr('Le projet devient un sous-projet du programme, dans son portefeuille. Son planning, son budget et son équipe ne changent pas. Les personnes qui ont accès au programme auront accès au projet.')}
          </p>
        </>
      )}
    </FormShell>
  )
}
