import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { api, type ProjectDetail } from '../../api'
import { tr } from '../../lib/i18n'
import { EditableSelect } from '../../components/ui/Editable'
import { toast } from '../../components/ui/toast'

/**
 * Commanditaire du projet (0.1.2, #164) : la personne qui a demandé le projet et en répond. Si
 * l'organisation l'a activé, un écart à la référence au-delà du seuil lui ouvre une demande
 * d'accord. Choisi parmi les membres de l'organisation, par qui modifie le projet ; désigné, il
 * le lit (D9).
 */
export function SponsorControl({ project, edit }: { project: ProjectDetail; edit: boolean }) {
  const qc = useQueryClient()
  const people = useQuery({
    queryKey: ['directory'],
    select: (d) => d.people,
    queryFn: api.directory,
    enabled: edit,
  })
  const save = useMutation({
    mutationFn: (userId: string) => api.sponsor.set(project.id, userId || null),
    onSuccess: (out) => {
      qc.invalidateQueries({ queryKey: ['project', project.id] })
      toast.success(out.sponsor_name ? tr('Commanditaire : {name}', { name: out.sponsor_name }) : tr('Commanditaire retiré'))
    },
    onError: (e: Error) => toast.error(e.message),
  })
  const current = project.sponsor_id ?? ''
  if (!edit) {
    return (
      <span className="flex items-center gap-1 text-muted">
        {tr('Commanditaire :')}
        <span className="text-ink">{project.sponsor_name ?? tr('À désigner')}</span>
      </span>
    )
  }
  const list = people.data ?? []
  const options: [string, string][] = [['', tr('À désigner')], ...list.map((p) => [p.id, p.name] as [string, string])]
  // Commanditaire hors de la liste (compte désactivé depuis) : il reste affiché
  if (current && !list.some((p) => p.id === current)) options.push([current, project.sponsor_name ?? '…'])
  return (
    <span className="flex items-center gap-1 text-muted">
      {tr('Commanditaire :')}
      <EditableSelect label={tr('Commanditaire du projet')} value={current} options={options} disabled={save.isPending} onSave={(v) => save.mutate(v)} />
    </span>
  )
}
