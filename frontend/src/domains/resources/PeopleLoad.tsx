import { useMutation, useQueryClient } from '@tanstack/react-query'

import { api, type TeamDetail } from '../../api'
import { LoadCells } from '../../components/PersonLoad'
import { Card, CardHeader } from '../../components/ui/Card'
import { toast } from '../../components/ui/toast'
import { tr } from '../../lib/i18n'

/** Plan de charge des personnes d'une équipe, sorti de `components/PersonLoad` (0.7.4, A3.5). */

// Sous 50 % (E11) : une personne partagée entre équipes ou en temps partiel thérapeutique ;
// par pas de 5 % (N23) : 15, 25, 35 %
const ALLOCATIONS = Array.from({ length: 20 }, (_, i) => 100 - i * 5)

/** Fiche d'équipe : une ligne par personne visible. */
export function PeopleLoad({ team }: { team: TeamDetail }) {
  const qc = useQueryClient()
  const set = useMutation({
    mutationFn: ({ userId, pct }: { userId: string; pct: number }) => api.teams.setAllocation(team.id, userId, pct),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['team', team.id] })
      qc.invalidateQueries({ queryKey: ['my-load'] })
      toast.success(tr('Quotité enregistrée'))
    },
    onError: (e: Error) => toast.error(e.message),
  })
  if (team.people.length === 0) return null
  const field = 'min-h-[var(--sl-control-h)] rounded-ui-sm border border-line bg-surface px-2 text-ink'
  // Sans aucune tâche nommée, six cases à 0 % se liraient « personne n'a rien à faire » :
  // l'équipe travaille alors sur des tâches confiées à l'équipe, en Scrum ou en suivi global
  // (audit 0.1.9, responsable d'équipe)
  const empty = team.people.every((p) => p.tasks === 0)
  const unassigned = team.tasks.filter((t) => t.to_team && t.progress < 100).length
  return (
    <Card>
      <CardHeader
        title={team.people.length > 1 ? tr('Plan de charge par personne') : tr('Mon plan de charge')}
        subtitle={tr('Reste à faire des tâches de chacun, étalé jusqu’à l’échéance, face à sa capacité : jours ouvrés × quotité, absences et réserve déduites. Visible du responsable de l’équipe et de la personne seule.')}
        mobileSubtitle
      />
      {empty ? (
        <p className="m-0 border-t border-line px-5 py-3 text-muted">
          {/* Retour du 12 novembre : vu par un membre, le plan ne montre que lui ; « dans cette équipe » trompait */}
          {team.people.length === 1
            ? tr('Aucune tâche ne vous est affectée nommément : la charge de l’équipe, en haut de la fiche, vient des tâches confiées à l’équipe, des sprints et des projets suivis en global.')
            : tr('Aucune tâche n’est encore affectée nommément dans cette équipe : sa charge, en haut de la fiche, vient des tâches confiées à l’équipe, des sprints et des projets suivis en global. Affectez une tâche à une personne pour voir sa charge ici.')}
        </p>
      ) : (
        // D'où vient chaque chiffre (D2, audit responsable d'équipe) : l'équipe suit le plan
        // d'arbitrage, la personne ses tâches ; le travail confié à l'équipe sans personne se dit
        <p className="m-0 border-t border-line px-5 py-3 text-muted">
          {tr('La charge de l’équipe, en haut de la fiche, vient du plan d’arbitrage (charge estimée des projets) ; ici, les tâches affectées à chacun.')}
          {unassigned > 0 && ' '}
          {unassigned > 0 && (unassigned > 1 ? tr('{n} tâches confiées à l’équipe n’ont encore personne : elles ne comptent chez aucun membre.', { n: unassigned }) : tr('{n} tâche confiée à l’équipe n’a encore personne : elle ne compte chez aucun membre.', { n: unassigned }))}
        </p>
      )}
      <ul className="m-0 list-none p-0">
        {team.people.map((p) => (
          <li key={p.user_id} className="flex flex-col gap-2 border-t border-line px-5 py-3 first:border-t-0">
            <span className="flex flex-wrap items-center justify-between gap-2">
              <span>
                <span className="font-medium">{p.name}</span>
                <span className="text-muted">
                  {' · '}
                  {p.tasks > 1 ? tr('{n} tâches ouvertes', { n: p.tasks }) : tr('{n} tâche ouverte', { n: p.tasks })}
                </span>
              </span>
              {team.can_set_allocation ? (
                <label className="flex items-center gap-2 text-muted">
                  {tr('Quotité')}
                  <select className={field} value={p.allocation_pct} disabled={set.isPending} onChange={(e) => set.mutate({ userId: p.user_id, pct: Number(e.target.value) })}>
                    {[...new Set([...ALLOCATIONS, p.allocation_pct])].sort((a, b) => b - a).map((v) => (
                      <option key={v} value={v}>
                        {v} %
                      </option>
                    ))}
                  </select>
                </label>
              ) : (
                p.allocation_pct < 100 && <span className="text-muted">{tr('Quotité {n} %', { n: p.allocation_pct })}</span>
              )}
            </span>
            {!empty && <LoadCells months={p.months} label={tr('Charge de {name} sur six mois', { name: p.name })} />}
          </li>
        ))}
        {team.pool?.length ? (
          // Le travail confié à l'équipe sans personne (D5) : à répartir, en jours, sans quotité
          <li className="flex flex-col gap-2 border-t border-line px-5 py-3">
            <span>
              <span className="font-medium">{tr('À répartir dans l’équipe')}</span>
              <span className="text-muted">
                {' · '}
                {tr('tâches confiées à l’équipe, sans personne')}
              </span>
            </span>
            <LoadCells days months={team.pool} label={tr('Charge à répartir sur six mois')} />
          </li>
        ) : null}
        {team.pool_stories?.length ? (
          // Stories des sprints sans porteur (N19) : à répartir, comme les tâches confiées à l'équipe
          <li className="flex flex-col gap-2 border-t border-line px-5 py-3">
            <span>
              <span className="font-medium">{tr('Stories sans porteur')}</span>
              <span className="text-muted">
                {' · '}
                {tr('sprints en cours ou prévus, à répartir dans l’équipe')}
              </span>
            </span>
            <LoadCells days months={team.pool_stories} label={tr('Stories sans porteur sur six mois')} />
          </li>
        ) : null}
      </ul>
    </Card>
  )
}
