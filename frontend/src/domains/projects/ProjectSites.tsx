import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'

import { api } from '../../api'
import { EntityIcon } from '../../components/Marks'
import { Button } from '../../components/ui/Button'
import { Dialog, DialogClose, DialogContent } from '../../components/ui/Dialog'
import { toast } from '../../components/ui/toast'
import { tr } from '../../lib/i18n'

/** Sites d'un projet (lot CO) : cocher les lieux qu'il touche, pour la carte des sites. */
export function ProjectSites({ projectId, name, edit }: { projectId: string; name: string; edit: boolean }) {
  const qc = useQueryClient()
  const linked = useQuery({ queryKey: ['project-sites', projectId], queryFn: () => api.sites.ofProject(projectId) })
  const sites = useQuery({ queryKey: ['sites'], queryFn: api.sites.list, enabled: edit })
  const [open, setOpen] = useState(false)
  const [chosen, setChosen] = useState<string[]>([])
  const save = useMutation({
    mutationFn: () => api.sites.setForProject(projectId, chosen),
    onSuccess: (ids) => {
      qc.setQueryData(['project-sites', projectId], ids)
      qc.invalidateQueries({ queryKey: ['sites'] })
      toast.success(ids.length ? tr('{length} site{v} relié{v2}', { length: ids.length, v: ids.length > 1 ? 's' : '', v2: ids.length > 1 ? 's' : '' }) : tr('Plus aucun site'))
      setOpen(false)
    },
    onError: (e: Error) => toast.error(e.message),
  })
  if (!edit) return null
  const n = linked.data?.length ?? 0
  return (
    <>
      <Button
        size="sm"
        variant="ghost"
        onClick={() => {
          setChosen(linked.data ?? [])
          setOpen(true)
        }}
      >{tr('Sites ({n})', { n })}</Button>
      {open && (
        <Dialog open onOpenChange={setOpen}>
          <DialogContent title={tr('Sites du projet')} description={tr('Les lieux que touche « {name} » : il apparaît sur la carte des sites (Panorama › Sites).', { name })}>
            <div className="flex flex-col gap-3">
              {sites.data?.sites.length === 0 && <p className="m-0 text-muted">{tr('Aucun site : un responsable les ajoute depuis la carte des sites.')}</p>}
              <ul className="m-0 flex max-h-[50vh] list-none flex-col overflow-y-auto p-0">
                {sites.data?.sites.map((s) => (
                  <li key={s.id}>
                    <label className="flex items-center gap-2 rounded-ui-sm px-2 py-1.5 hover:bg-sunken">
                      <input type="checkbox" checked={chosen.includes(s.id)} onChange={(e) => setChosen((c) => (e.target.checked ? [...c, s.id] : c.filter((x) => x !== s.id)))} />
                      <EntityIcon name={s.icon} className="text-muted" />
                      <span className="min-w-0 flex-1 truncate" title={s.name}>{s.name}</span>
                      {s.address && <span className="truncate text-[length:var(--sl-text-small)] text-muted" title={s.address}>{s.address}</span>}
                    </label>
                  </li>
                ))}
              </ul>
              <div className="flex justify-end gap-2">
                <DialogClose asChild>
                  <Button variant="ghost">{tr('Annuler')}</Button>
                </DialogClose>
                <Button disabled={save.isPending} onClick={() => save.mutate()}>{tr('Enregistrer')}</Button>
              </div>
            </div>
          </DialogContent>
        </Dialog>
      )}
    </>
  )
}
