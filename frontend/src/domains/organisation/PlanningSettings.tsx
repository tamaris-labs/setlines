import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useState, type FormEvent } from 'react'

import { api, type WorkCalendarOut } from '../../api'
import { Button } from '../../components/ui/Button'
import { Card, CardHeader } from '../../components/ui/Card'
import { askConfirm } from '../../components/ui/confirm'
import { Field, Input, Select } from '../../components/ui/Field'
import { toast } from '../../components/ui/toast'
import { day } from '../../lib/format'
import { tr } from '../../lib/i18n'

/**
 * Calendrier ouvré du planning (0.3.1, P15) : un seul pour l'organisation. Les durées du Gantt se
 * comptent en jours ouvrés, hors week-ends, jours fériés de la région et jours non travaillés
 * ci-dessous. Les tâches déjà posées ne bougent pas : le calendrier joue aux déplacements suivants.
 */
export function WorkCalendarCard() {
  const qc = useQueryClient()
  const query = useQuery({ queryKey: ['work-calendar'], queryFn: api.workCalendar.get })
  const [region, setRegion] = useState<WorkCalendarOut['region']>('metropole')
  const [off, setOff] = useState<string[]>([])
  const [next, setNext] = useState('')
  useEffect(() => {
    if (!query.data) return
    setRegion(query.data.region)
    setOff(query.data.days_off)
  }, [query.data])
  const save = useMutation({
    mutationFn: api.workCalendar.set,
    onSuccess: (saved) => {
      qc.setQueryData(['work-calendar'], saved)
      toast.success(tr('Calendrier enregistré'))
    },
    onError: (e: Error) => toast.error(e.message),
  })
  if (!query.data) return null
  const dirty = region !== query.data.region || off.join() !== query.data.days_off.join()
  const add = (e: FormEvent) => {
    e.preventDefault()
    if (next && !off.includes(next)) setOff([...off, next].sort())
    setNext('')
  }
  return (
    <Card className="lg:col-span-2">
      <CardHeader
        title={tr('Calendrier ouvré')}
        subtitle={tr('Les durées du planning se comptent en jours ouvrés : sans week-end, sans jour férié, sans les jours non travaillés ci-dessous. Un seul calendrier pour toute l’organisation.')}
      />
      <div className="flex flex-col gap-4 px-5 pb-5">
        <Field label={tr('Jours fériés')}>
          {(id) => (
            <Select id={id} value={region} className="w-72" onChange={(e) => setRegion(e.target.value as WorkCalendarOut['region'])}>
              <option value="metropole">{tr('France métropolitaine')}</option>
              <option value="alsace-moselle">{tr('Alsace-Moselle (Vendredi saint et 26 décembre en plus)')}</option>
            </Select>
          )}
        </Field>
        <div className="flex flex-col gap-2">
          <span className="font-medium">{tr('Jours non travaillés')}</span>
          <form className="flex flex-wrap items-end gap-2" onSubmit={add}>
            <Input type="date" value={next} onChange={(e) => setNext(e.target.value)} aria-label={tr('Jour non travaillé à ajouter')} className="w-44" />
            <Button type="submit" variant="secondary" disabled={!next}>{tr('Ajouter')}</Button>
          </form>
          {off.length > 0 ? (
            <ul className="m-0 flex list-none flex-wrap gap-2 p-0">
              {off.map((d) => (
                <li key={d} className="flex items-center gap-1 rounded-full border border-line px-3 py-1">
                  <span>{day(d)}</span>
                  <button type="button" className="px-1 text-muted hover:text-ink" aria-label={tr('Retirer le {day}', { day: day(d) })} onClick={() => setOff(off.filter((x) => x !== d))}>×</button>
                </li>
              ))}
            </ul>
          ) : (
            <p className="m-0 text-muted">{tr('Aucun : seuls les week-ends et les jours fériés sont exclus. Ajoutez un pont ou une fermeture.')}</p>
          )}
        </div>
        {dirty && (
          <div>
            <Button size="sm" disabled={save.isPending} onClick={() => save.mutate({ region, days_off: off })}>{tr('Enregistrer')}</Button>
          </div>
        )}
      </div>
    </Card>
  )
}

/** Modèles de planning de l'organisation (0.3.1, A3) : ceux qu'on a enregistrés depuis un projet. */
export function PlanTemplatesCard() {
  const qc = useQueryClient()
  const query = useQuery({ queryKey: ['plan-templates'], queryFn: api.planTemplates.list })
  const remove = useMutation({
    mutationFn: api.planTemplates.remove,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['plan-templates'] })
      qc.invalidateQueries({ queryKey: ['templates'] })
      toast.success(tr('Modèle supprimé'))
    },
    onError: (e: Error) => toast.error(e.message),
  })
  const rows = query.data ?? []
  return (
    <Card className="lg:col-span-2">
      <CardHeader
        title={tr('Modèles de planning de l’organisation')}
        subtitle={tr('Dans l’onglet Planning d’un projet, « Enregistrer comme modèle » en ajoute un ici ; il se propose ensuite à la création d’un projet.')}
      />
      <div className="px-5 pb-5">
        {rows.length === 0 ? (
          <p className="m-0 text-muted">{tr('Aucun modèle enregistré.')}</p>
        ) : (
          <ul className="m-0 flex list-none flex-col gap-2 p-0">
            {rows.map((m) => (
              <li key={m.id} className="flex flex-wrap items-center gap-3">
                <span className="font-medium">{m.name}</span>
                <span className="text-muted">{tr('{tasks} tâches, {milestones} jalons, environ {weeks} semaines', { tasks: m.tasks, milestones: m.milestones, weeks: m.weeks })}</span>
                {m.can_delete && (
                  <Button
                    size="sm"
                    variant="ghost"
                    className="ml-auto"
                    disabled={remove.isPending}
                    onClick={async () => {
                      if (await askConfirm(tr('Supprimer le modèle'), tr('« {name} » ne sera plus proposé. Les projets déjà créés avec lui ne changent pas.', { name: m.name }))) remove.mutate(m.id)
                    }}
                  >
                    {tr('Supprimer')}
                  </Button>
                )}
              </li>
            ))}
          </ul>
        )}
      </div>
    </Card>
  )
}
