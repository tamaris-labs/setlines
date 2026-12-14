import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useId, useState } from 'react'

import { api, type ProjectDetail } from '../../api'
import { Button } from '../../components/ui/Button'
import { Select } from '../../components/ui/Field'
import { toast } from '../../components/ui/toast'
import { day } from '../../lib/format'
import { tr } from '../../lib/i18n'
import { useHidden } from '../../lib/modules'
import { scoreRows, trendText } from '../../lib/projectScore'
import { useMe } from '../../lib/session'

/** Bloc « Notation » de la fiche d'un projet (0.5.2, P27) : notes par critère, score, date et
 * auteur de la dernière notation ; « Noter » à qui pilote le projet. Mêmes critères que les
 * demandes ; jamais pour un prestataire ni un invité, ni sans le module de notation. */
export function ProjectScoring({ project: p }: { project: ProjectDetail }) {
  const me = useMe().data
  const hidden = useHidden(me)
  const shown = Boolean(me?.is_member) && !p.access.vendor_view && !hidden.has('scoring') && p.status !== 'draft' && p.kind !== 'program'
  const scores = useQuery({ queryKey: ['project-scores', p.id], queryFn: () => api.scores.get(p.id), enabled: shown, retry: false })
  // Une case vide (NaN) tant que la note n'est pas choisie : un premier passage ne s'enregistre pas à 0 partout
  const [draft, setDraft] = useState<Record<string, number> | null>(null)
  const client = useQueryClient()
  const titleId = useId()
  const save = useMutation({
    mutationFn: (values: Record<string, number>) => api.scores.rate(p.id, values),
    onSuccess: (next) => {
      client.setQueryData(['project-scores', p.id], next)
      void client.invalidateQueries({ queryKey: ['projects'] })
      setDraft(null)
      toast.success(tr('Notation enregistrée'))
    },
    onError: (e: Error) => toast.error(e.message),
  })
  const s = scores.data
  if (!shown || !s?.notations || (!s.notations.length && !(s.can_rate && s.criteria.length))) return null
  const last = s.notations[0]
  const rows = scoreRows(s.notations)
  const trend = trendText(s.score, s.previous, s.previous_on)

  const start = () => {
    const values: Record<string, number> = {}
    for (const c of s.criteria) values[c.id] = last?.items.find((i) => i.criterion_id === c.id)?.value ?? NaN
    setDraft(values)
  }

  return (
    <section aria-labelledby={titleId} className="flex min-w-0 flex-col gap-3">
      <h2 id={titleId} className="m-0 border-b border-line pb-2 text-[length:var(--sl-card-title)] font-display-style">{tr('Notation')}</h2>
      <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
        {s.score !== null ? (
          <>
            <strong className="font-data text-[length:var(--sl-card-title)] font-semibold">{s.score}</strong>
            <span className="flex min-w-0 grow flex-col">
              <span className="font-semibold">{tr('sur 100')}</span>
              <span className="sl-row-sub">
                {[trend, last && (last.author ? tr('noté le {on} par {name}', { on: day(last.scored_on), name: last.author }) : tr('noté le {on}', { on: day(last.scored_on) }))].filter(Boolean).join(' · ')}
              </span>
            </span>
          </>
        ) : (
          <span className="grow text-muted">{tr('Ce projet n’est pas encore noté.')}</span>
        )}
        {s.can_rate && !draft && s.criteria.length > 0 && (
          <Button size="sm" variant="secondary" onClick={start}>
            {tr('Noter')}
          </Button>
        )}
      </div>

      {draft ? (
        <form
          className="flex flex-col gap-3"
          onSubmit={(e) => {
            e.preventDefault()
            save.mutate(draft)
          }}
        >
          <table className="sl-table w-full border-collapse text-[length:var(--sl-text-small)]">
            <caption className="sr-only">{tr('Une note de 0 à 5 par critère')}</caption>
            <thead>
              <tr>
                <th scope="col" className="text-left">{tr('Critère')}</th>
                <th scope="col" className="text-right">{tr('Poids')}</th>
                <th scope="col" className="text-right">{tr('Note (0 à 5)')}</th>
              </tr>
            </thead>
            <tbody>
              {s.criteria.map((c) => (
                <tr key={c.id}>
                  <th scope="row" className="text-left font-normal">
                    {c.name}
                    {c.description && <span className="block sl-row-sub">{c.description}</span>}
                  </th>
                  <td className="text-right font-data">{c.weight}</td>
                  <td className="text-right">
                    <Select
                      aria-label={tr('Note {name}', { name: c.name })}
                      autoFocus={c.id === s.criteria[0]?.id}
                      required
                      value={Number.isNaN(draft[c.id]) ? '' : String(draft[c.id])}
                      onChange={(e) => setDraft({ ...draft, [c.id]: e.target.value === '' ? NaN : Number(e.target.value) })}
                      className="w-auto font-data"
                    >
                      <option value="">—</option>
                      {[0, 1, 2, 3, 4, 5].map((v) => (
                        <option key={v} value={v}>{v}</option>
                      ))}
                    </Select>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="m-0 sl-row-sub">{tr('La note garde le poids du jour où elle est donnée ; une nouvelle notation ne remplace pas les précédentes.')}</p>
          <div className="flex flex-wrap gap-2">
            <Button type="submit" variant="primary" disabled={save.isPending}>
              {tr('Enregistrer la notation')}
            </Button>
            <Button onClick={() => setDraft(null)} disabled={save.isPending}>
              {tr('Annuler')}
            </Button>
          </div>
        </form>
      ) : (
        rows.length > 0 && (
          <table className="sl-table w-full border-collapse text-[length:var(--sl-text-small)]">
            <caption className="sr-only">{tr('Notes par critère, dernière notation et précédente')}</caption>
            <thead>
              <tr>
                <th scope="col" className="text-left">{tr('Critère')}</th>
                <th scope="col" className="text-right">{tr('Poids')}</th>
                {s.notations.slice(0, 2).map((n, i) => (
                  <th key={i} scope="col" className="text-right">{day(n.scored_on, false)}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.key}>
                  <th scope="row" className="text-left font-normal">{r.name}</th>
                  <td className="text-right font-data">{r.weight}</td>
                  {r.values.map((v, i) => (
                    <td key={i} className="text-right font-data">{v ?? '—'}</td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        )
      )}
    </section>
  )
}
