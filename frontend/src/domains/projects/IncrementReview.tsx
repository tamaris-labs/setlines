/**
 * Bilan d'un incrément clos (0.6.8, maquette validée § 12.39) : résultat de chaque équipe figé à
 * la clôture (équipes que la personne voit, sans moyenne ni total), features reportées, risques et
 * dépendances à la clôture, rétrospective du programme (garder, arrêter, commencer) et conclusion.
 * « Imprimer le bilan » imprime la page : les commandes et le cadre portent `print:hidden`. Au
 * téléphone : des listes.
 */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useRef, useState, type FormEvent } from 'react'

import type { ProjectDetail } from '../../api'
import { agileApi, type RetroColumn, type ReviewOut } from '../../api/agile'
import { Button } from '../../components/ui/Button'
import { askConfirm } from '../../components/ui/confirm'
import { Field, Input, Select, Textarea } from '../../components/ui/Field'
import { Loading } from '../../components/ui/Skeleton'
import { toast } from '../../components/ui/toast'
import { day } from '../../lib/format'
import { tr } from '../../lib/i18n'
import { dependencyCountsLabel, objectiveValueLabel, predictabilityLabel, riskCountsLabel } from '../../lib/increment'

const COLUMNS: { key: RetroColumn; label: string }[] = [
  { key: 'keep', label: 'Garder' },
  { key: 'stop', label: 'Arrêter' },
  { key: 'start', label: 'Commencer' },
]


const reviewKey = (projectId: string, incrementId: string) => ['scale-review', projectId, incrementId]

export function IncrementReview({ project: p, incrementId, mobile }: { project: ProjectDetail; incrementId: string; mobile: boolean }) {
  const qc = useQueryClient()
  const key = reviewKey(p.id, incrementId)
  const q = useQuery({ queryKey: key, queryFn: () => agileApi.scale.review(p.id, incrementId) })
  const store = (out: ReviewOut) => qc.setQueryData(key, out)
  if (q.isPending) return <Loading text={tr('Chargement du bilan…')} />
  if (q.isError) return <p role="alert" className="m-0 text-danger">{q.error.message}</p>
  const r = q.data
  const head = [
    tr('Clos le {date}', { date: day(r.closed_at, false) }) + (r.closed_by ? ` ${tr('par {name}', { name: r.closed_by })}` : ''),
    r.demo_day ? tr('démonstration tenue le {date}', { date: day(r.demo_day, false) }) : null,
  ]
    .filter(Boolean)
    .join(' · ')
  return (
    <article aria-labelledby="inc-review" className="flex flex-col gap-5">
      <div className="flex flex-col gap-1">
        <h3 id="inc-review" className="m-0 text-[length:var(--sl-panel-title)] font-semibold">{tr('Bilan de l’incrément {name}', { name: r.increment })}</h3>
        <span className="text-[length:var(--sl-text-small)] text-muted">{head}</span>
        {!r.frozen && <span className="text-[length:var(--sl-text-small)] text-muted">{tr('Incrément clos avant la version 0.6.8 : bilan calculé à partir des données du jour.')}</span>}
      </div>

      <section aria-labelledby="review-teams" className="flex flex-col gap-2.5">
        <h4 id="review-teams" className="m-0 font-semibold">{tr('Résultat, par équipe')}</h4>
        {r.teams.length === 0 ? (
          <p className="m-0 text-muted">{tr('Aucune équipe visible ne suivait la cadence.')}</p>
        ) : mobile ? (
          <ul className="m-0 flex list-none flex-col p-0">
            {r.teams.map((t) => (
              <li key={t.id} className="flex flex-col gap-0.5 border-b border-line py-2">
                <span className="font-semibold">{t.name}</span>
                <span className="text-[length:var(--sl-text-small)]">
                  {tr('Engagés atteints : {met} sur {total}', { met: t.committed_met, total: t.committed_total })} · {tr('prévisibilité {p}', { p: predictabilityLabel(t.predictability) })}
                </span>
                <span className="text-[length:var(--sl-text-small)] text-muted">
                  {tr('Valeur : {v}', { v: objectiveValueLabel({ planned_value: t.planned, actual_value: t.actual }) })} · {tr('features terminées : {done} sur {total}', { done: t.features_done, total: t.features_total })}
                </span>
              </li>
            ))}
          </ul>
        ) : (
          <div role="region" tabIndex={0} aria-label={tr('Résultat par équipe, défilant')} className="overflow-x-auto">
            <table className="w-full border-collapse">
              <caption className="sr-only">{tr('Résultat de l’incrément par équipe')}</caption>
              <thead>
                <tr className="border-b border-line-strong text-left">
                  <th scope="col" className="py-1.5 pr-3 font-semibold">{tr('Équipe')}</th>
                  <th scope="col" className="px-3 py-1.5 text-right font-semibold">{tr('Engagés atteints')}</th>
                  <th scope="col" className="px-3 py-1.5 text-right font-semibold">{tr('Valeur prévue / obtenue')}</th>
                  <th scope="col" className="px-3 py-1.5 text-right font-semibold">{tr('Prévisibilité')}</th>
                  <th scope="col" className="px-3 py-1.5 text-right font-semibold">{tr('Features terminées')}</th>
                </tr>
              </thead>
              <tbody>
                {r.teams.map((t) => (
                  <tr key={t.id} className="border-b border-line">
                    <th scope="row" className="py-1.5 pr-3 text-left font-semibold">{t.name}</th>
                    <td className="px-3 py-1.5 text-right font-data">{tr('{met} sur {total}', { met: t.committed_met, total: t.committed_total })}</td>
                    <td className="px-3 py-1.5 text-right font-data">{`${t.planned ?? '—'} / ${t.actual ?? '—'}`}</td>
                    <td className="px-3 py-1.5 text-right font-data font-semibold">{predictabilityLabel(t.predictability)}</td>
                    <td className="px-3 py-1.5 text-right font-data">{tr('{done} sur {total}', { done: t.features_done, total: t.features_total })}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <p className="m-0 text-[length:var(--sl-text-small)] text-muted">
          {tr('Figé à la clôture, équipes que vous voyez, sans moyenne.')} {tr('Valeur prévue : objectifs engagés ; obtenue : tous les objectifs, d’où une prévisibilité qui peut dépasser 100 %.')}{' '}
          {r.carried.length > 0
            ? tr('Reportées à l’incrément suivant : {n} ({names}).', { n: r.carried.length, names: r.carried.map((c) => c.name).join(', ') })
            : tr('Aucune feature reportée.')}
        </p>
      </section>

      <section aria-labelledby="review-risks" className="flex flex-col gap-1.5 border-t border-line pt-3">
        <h4 id="review-risks" className="m-0 font-semibold">{tr('Risques à la clôture')}</h4>
        <p className="m-0">{riskCountsLabel(r.risks)}</p>
        {r.dependencies !== null && <p className="m-0">{tr('Dépendances : {text}.', { text: dependencyCountsLabel(r.dependencies) })}</p>}
      </section>

      <Retro project={p} review={r} mobile={mobile} onSaved={store} />
      <Conclusion project={p} review={r} onSaved={store} />

      <div className="print:hidden flex justify-end border-t border-line pt-2">
        <Button onClick={() => window.print()}>{tr('Imprimer le bilan')}</Button>
      </div>
    </article>
  )
}

function Retro({ project: p, review: r, mobile, onSaved }: { project: ProjectDetail; review: ReviewOut; mobile: boolean; onSaved: (out: ReviewOut) => void }) {
  const [adding, setAdding] = useState(false)
  // Le formulaire fermé, le focus revient au bouton qui l'a ouvert
  const trigger = useRef<HTMLButtonElement>(null)
  const wasAdding = useRef(adding)
  useEffect(() => {
    if (wasAdding.current && !adding) trigger.current?.focus()
    wasAdding.current = adding
  }, [adding])
  const [column, setColumn] = useState<RetroColumn>('keep')
  const [text, setText] = useState('')
  const add = useMutation({
    mutationFn: () => agileApi.scale.addRetro(p.id, r.increment_id, { column, text: text.trim() }),
    onSuccess: (out) => {
      onSaved(out)
      setText('')
      setAdding(false)
      toast.success(tr('Point ajouté'))
    },
    onError: (e: Error) => toast.error(e.message),
  })
  const remove = useMutation({ mutationFn: (id: string) => agileApi.scale.deleteRetro(id),
    onSuccess: (out: ReviewOut) => {
      onSaved(out)
      toast.success(tr('Point retiré'))
    }, onError: (e: Error) => toast.error(e.message) })
  const submit = (e: FormEvent) => {
    e.preventDefault()
    if (text.trim().length >= 2) add.mutate()
  }
  return (
    <section aria-labelledby="review-retro" className="flex flex-col gap-2.5 border-t border-line pt-3">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h4 id="review-retro" className="m-0 font-semibold">{tr('Rétrospective du programme')}</h4>
        {r.can_add_retro && !adding && (
          <Button ref={trigger} className="print:hidden" onClick={() => setAdding(true)}>
            {tr('Ajouter un point')}
          </Button>
        )}
      </div>
      {adding && (
        <form onSubmit={submit} className="print:hidden flex flex-wrap items-end gap-3">
          <Field label={tr('Colonne')}>
            {(id) => (
              <Select id={id} value={column} onChange={(e) => setColumn(e.target.value as RetroColumn)}>
                {COLUMNS.map((c) => (
                  <option key={c.key} value={c.key}>
                    {tr(c.label)}
                  </option>
                ))}
              </Select>
            )}
          </Field>
          <div className="min-w-64 flex-1">
            <Field label={tr('Point')}>{(id) => <Input id={id} autoFocus minLength={2} maxLength={500} value={text} onChange={(e) => setText(e.target.value)} />}</Field>
          </div>
          <Button type="submit" variant="primary" disabled={text.trim().length < 2 || add.isPending}>
            {tr('Ajouter le point')}
          </Button>
          <Button type="button" variant="ghost" onClick={() => setAdding(false)}>
            {tr('Annuler')}
          </Button>
        </form>
      )}
      <div className={mobile ? 'flex flex-col gap-4' : 'grid grid-cols-[repeat(auto-fit,minmax(14rem,1fr))] gap-4'}>
        {COLUMNS.map((c) => {
          const items = r.retro.filter((x) => x.column === c.key)
          return (
            <div key={c.key} className="flex flex-col gap-1.5 border-t-2 border-ink pt-2.5">
              <h5 className="m-0 font-semibold">{tr(c.label)}</h5>
              {items.length === 0 ? (
                <p className="m-0 text-[length:var(--sl-text-small)] text-muted">{tr('Aucun point')}</p>
              ) : (
                <ul className="m-0 flex list-none flex-col p-0">
                  {items.map((x) => (
                    <li key={x.id} className="flex items-start justify-between gap-2 border-b border-line py-1.5">
                      <span>
                        {x.text}
                        {x.author && <span className="block text-[length:var(--sl-text-min)] text-muted">{x.author}</span>}
                      </span>
                      {x.can_delete && (
                        <Button variant="ghost" size="sm" className="print:hidden" aria-label={tr('Retirer « {text} »', { text: x.text })} disabled={remove.isPending} onClick={async () => (await askConfirm(tr('Retirer ce point ?'), x.text, tr('Retirer'))) && remove.mutate(x.id)}>
                          {tr('Retirer')}
                        </Button>
                      )}
                    </li>
                  ))}
                </ul>
              )}
            </div>
          )
        })}
      </div>
      <p className="m-0 text-[length:var(--sl-text-small)] text-muted print:hidden">{tr('Mêmes colonnes que la rétrospective d’un sprint ; les points restent attachés à l’incrément.')}</p>
    </section>
  )
}

function Conclusion({ project: p, review: r, onSaved }: { project: ProjectDetail; review: ReviewOut; onSaved: (out: ReviewOut) => void }) {
  const [text, setText] = useState(r.conclusion ?? '')
  const save = useMutation({
    mutationFn: () => agileApi.scale.conclude(p.id, r.increment_id, text.trim() || null),
    onSuccess: (out) => {
      onSaved(out)
      toast.success(tr('Conclusion enregistrée'))
    },
    onError: (e: Error) => toast.error(e.message),
  })
  if (!r.can_edit)
    return r.conclusion ? (
      <section aria-labelledby="review-conclusion" className="flex flex-col gap-1.5 border-t border-line pt-3">
        <h4 id="review-conclusion" className="m-0 font-semibold">{tr('Conclusion')}</h4>
        <p className="m-0 whitespace-pre-line">{r.conclusion}</p>
      </section>
    ) : null
  return (
    <form
      className="flex flex-col gap-2 border-t border-line pt-3"
      onSubmit={(e) => {
        e.preventDefault()
        save.mutate()
      }}
    >
      <div className="print:hidden">
        <Field label={tr('Conclusion')}>{(id) => <Textarea id={id} rows={3} maxLength={5000} value={text} onChange={(e) => setText(e.target.value)} />}</Field>
      </div>
      {/* À l'impression, le texte entier plutôt qu'un champ coupé */}
      {text.trim() && (
        <div className="hidden print:block">
          <h4 className="m-0 font-semibold">{tr('Conclusion')}</h4>
          <p className="m-0 whitespace-pre-line">{text}</p>
        </div>
      )}
      <Button type="submit" className="print:hidden self-start" disabled={save.isPending || text === (r.conclusion ?? '')}>
        {tr('Enregistrer la conclusion')}
      </Button>
    </form>
  )
}
