/**
 * Panneau d'une équipe du programme (0.6.6) : charge prévue et capacité par itération (en gras
 * au-dessus), recalage proposé des sprints prévus, lien vers son projet, et « Retirer de la
 * cadence… » avec confirmation. Ce que la personne ne lit pas, le serveur ne l'envoie pas.
 */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import type { ProjectDetail } from '../../api'
import { agileApi, type TeamOut } from '../../api/agile'
import { Button } from '../../components/ui/Button'
import { DataTable } from '../../components/ui/DataTable'
import { askConfirm } from '../../components/ui/confirm'
import { Dialog, DialogContent, DialogFooter } from '../../components/ui/Dialog'
import { toast } from '../../components/ui/toast'
import { cn } from '../../lib/cn'
import { day } from '../../lib/format'
import { tr } from '../../lib/i18n'
import { projectPath } from '../../lib/router'
import { teamMethod } from '../../lib/scale'
import { scaleKey } from './ScaleSettings'

const points = (n: number | null) => (n === null ? '—' : tr('{n} pts', { n }))

export function ScaleTeamPanel({
  programme: p,
  team,
  incrementId,
  canEditProgramme,
  onClose,
}: {
  programme: ProjectDetail
  team: TeamOut
  incrementId: string
  canEditProgramme: boolean
  onClose: () => void
}) {
  const qc = useQueryClient()
  const key = ['scale-team', p.id, team.id, incrementId]
  const q = useQuery({ queryKey: key, queryFn: () => agileApi.scale.team(p.id, team.id, incrementId), enabled: team.method === 'scrum' })
  const realign = useMutation({
    mutationFn: (ids: string[]) => agileApi.scale.realign(p.id, team.id, ids, incrementId),
    onSuccess: (out) => {
      qc.setQueryData(key, out)
      qc.invalidateQueries({ queryKey: ['scale', p.id] })
      toast.success(tr('Sprints recalés sur les itérations'))
    },
    onError: (e: Error) => toast.error(e.message),
  })
  const remove = useMutation({
    mutationFn: () => agileApi.scale.setCadence(p.id, team.id, true),
    onSuccess: (out) => {
      qc.setQueryData(scaleKey(p.id, incrementId), out)
      qc.invalidateQueries({ queryKey: ['scale', p.id] })
      toast.success(tr('{name} retiré de la cadence', { name: team.name }))
      onClose()
      // Son bouton quitte le tableau : le focus va au bloc « Hors cadence » où il apparaît
      setTimeout(() => document.getElementById('scale-off-cadence')?.focus(), 0)
    },
    onError: (e: Error) => toast.error(e.message),
  })
  const load = q.data
  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent side title={team.name} description={tr('Projet {method} du programme{manager}', { method: teamMethod(team.method), manager: team.manager ? ` · ${team.manager}` : '' })}>
        <div className="flex flex-col gap-4">
          {team.method === 'kanban' ? (
            <p className="m-0">{tr('Flux continu, sans sprint : {done} éléments terminés depuis le début de l’incrément, {doing} en cours.', { done: team.flow_done ?? 0, doing: team.flow_doing ?? 0 })}</p>
          ) : q.isPending ? (
            <p className="m-0 text-muted">{tr('Chargement…')}</p>
          ) : q.isError ? (
            <p role="alert" className="m-0 text-danger">{q.error.message}</p>
          ) : (
            load && (
              <>
                <DataTable
                  caption={tr('Charge prévue et capacité')}
                  phone="cards" // une suite de chiffres : chacun garde son libellé au téléphone
                  density="compact"
                  columns={[
                    { key: 'iteration', header: tr('Itération'), primary: true, cell: (r: (typeof load.rows)[number]) => tr('Itération {n}', { n: r.iteration }) },
                    {
                      key: 'planned',
                      header: tr('Prévu'),
                      align: 'end',
                      cell: (r) => (
                        <span className={cn('font-data', r.over ? 'font-semibold' : '')}>
                          {points(r.planned)}
                          {r.over && <span className="block text-[length:var(--sl-text-min)] font-normal text-muted">{tr('au-dessus de la capacité')}</span>}
                        </span>
                      ),
                    },
                    {
                      key: 'capacity',
                      header: tr('Capacité'),
                      align: 'end',
                      cell: (r) => <span className="font-data">{r.capacity_points !== null ? points(r.capacity_points) : tr('{n} j', { n: r.capacity_days })}</span>,
                    },
                  ]}
                  rows={load.rows}
                  rowKey={(r) => String(r.iteration)}
                  empty={tr('Aucune itération.')}
                />
                <p className="m-0 text-[length:var(--sl-text-small)] text-muted">
                  {load.velocity !== null
                    ? tr('Capacité tirée des disponibilités de l’équipe, absences retranchées ; une itération au-dessus de sa capacité apparaît en gras.')
                    : tr('Sans vélocité mesurée, la capacité se lit en jours-personne disponibles, absences retranchées.')}
                </p>
                {load.proposals.length > 0 && (
                  <section className="flex flex-col gap-2">
                    <h3 className="m-0 text-[length:var(--sl-text-small)] font-semibold">{tr('Recalage proposé')}</h3>
                    <ul className="m-0 flex list-none flex-col gap-1 p-0">
                      {load.proposals.map((x) => (
                        <li key={x.sprint_id}>
                          {tr('{name} : du {from} au {to}, sur l’itération {n}', { name: x.name, from: day(x.to_start, false), to: day(x.to_end, false), n: x.iteration })}
                        </li>
                      ))}
                    </ul>
                    {load.can_edit_team ? (
                      <Button variant="primary" className="self-start" disabled={realign.isPending} onClick={() => realign.mutate(load.proposals.map((x) => x.sprint_id))}>
                        {tr('Recaler ces sprints')}
                      </Button>
                    ) : (
                      <p className="m-0 text-[length:var(--sl-text-small)] text-muted">{tr('Le responsable de l’équipe recale ses sprints.')}</p>
                    )}
                    <p className="m-0 text-[length:var(--sl-text-small)] text-muted">{tr('Seuls les sprints prévus, pas encore commencés, se recalent ; les autres ne bougent jamais.')}</p>
                  </section>
                )}
              </>
            )
          )}
          <a href={projectPath(team.id)} className="sl-link inline-flex min-h-[var(--sl-target-min)] items-center font-semibold">{tr('Ouvrir le projet de l’équipe')}</a>
        </div>
        {canEditProgramme && (
          <DialogFooter className="flex flex-col items-start gap-1.5">
            <Button
              variant="danger"
              disabled={remove.isPending}
              onClick={async () => {
                if (await askConfirm(tr('Retirer {name} de la cadence ?', { name: team.name }), tr('Le projet reste dans le programme, hors cadence ; ses sprints et ses stories ne bougent pas.'), tr('Retirer'))) remove.mutate()
              }}
            >
              {tr('Retirer de la cadence…')}
            </Button>
          </DialogFooter>
        )}
      </DialogContent>
    </Dialog>
  )
}
