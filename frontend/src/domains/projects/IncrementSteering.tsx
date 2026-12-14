/**
 * « Dépendances et risques » d'un incrément (0.6.8, maquette validée § 12.39) : dépendances entre
 * équipes (offre Pro, `pro.FeatureDependenciesPanel`), priorité des features à venir (offre Pro :
 * la route répond « introuvable » sans licence et la section disparaît), puis les risques du
 * programme et des équipes visibles, classés par traitement d'après l'état, la stratégie et le
 * porteur déjà saisis. Au téléphone : des listes.
 */
import { useQuery } from '@tanstack/react-query'
import { Suspense } from 'react'

import type { ProjectDetail } from '../../api'
import { agileApi, type PriorityRowOut, type RiskClassOut } from '../../api/agile'
import { Loading } from '../../components/ui/Skeleton'
import { pro } from '../../lib/extensions'
import { tr } from '../../lib/i18n'
import { priorityLabel } from '../../lib/increment'
import { projectPath } from '../../lib/router'

export function IncrementSteering({ project: p, incrementId, mobile }: { project: ProjectDetail; incrementId: string; mobile: boolean }) {
  return (
    <div className="flex flex-col gap-6">
      {pro.FeatureDependenciesPanel && (
        <Suspense fallback={null}>
          <pro.FeatureDependenciesPanel programmeId={p.id} incrementId={incrementId} mobile={mobile} />
        </Suspense>
      )}
      <Priority project={p} incrementId={incrementId} mobile={mobile} />
      <Risks project={p} mobile={mobile} />
    </div>
  )
}

const NOTES: { key: keyof Pick<PriorityRowOut, 'value' | 'urgency' | 'risk_reduction' | 'size'>; label: string }[] = [
  { key: 'value', label: 'Valeur' },
  { key: 'urgency', label: 'Urgence' },
  { key: 'risk_reduction', label: 'Réduction du risque' },
  { key: 'size', label: 'Taille' },
]

const note = (n: number | null) => (n === null ? '—' : String(n))

function Priority({ project: p, incrementId, mobile }: { project: ProjectDetail; incrementId: string; mobile: boolean }) {
  const q = useQuery({ queryKey: ['scale-priority', p.id, incrementId], queryFn: () => agileApi.scale.priority(p.id, incrementId), retry: false })
  if (!q.data) return null
  const rows = q.data.features
  return (
    <section aria-labelledby="inc-wsjf" className="flex flex-col gap-2.5 border-t border-line pt-3">
      <div className="flex flex-wrap items-baseline gap-x-2">
        <h3 id="inc-wsjf" className="m-0 text-[length:var(--sl-panel-title)] font-semibold">{tr('Priorité des features à venir')}</h3>
        <span className="text-[length:var(--sl-text-small)] text-muted">{tr('offre Pro')}</span>
      </div>
      {rows.length === 0 ? (
        <p className="m-0 text-muted">{tr('Aucune feature à venir dans cet incrément.')}</p>
      ) : mobile ? (
        <ol className="m-0 flex list-none flex-col p-0">
          {rows.map((r) => (
            <li key={r.id} className="flex justify-between gap-2 border-b border-line py-2">
              <span className="min-w-0">
                {r.name}
                <span className="block text-[length:var(--sl-text-small)] text-muted">{NOTES.map((n) => `${tr(n.label)} ${note(r[n.key])}`).join(' · ')}</span>
              </span>
              <span className="shrink-0 whitespace-nowrap font-semibold">{tr('Priorité {p}', { p: priorityLabel(r.priority) })}</span>
            </li>
          ))}
        </ol>
      ) : (
        <div role="region" tabIndex={0} aria-label={tr('Priorité des features, tableau défilant')} className="overflow-x-auto">
          <table className="w-full border-collapse">
            <caption className="sr-only">{tr('Features classées par priorité')}</caption>
            <thead>
              <tr className="border-b border-line-strong text-left">
                <th scope="col" className="py-1.5 pr-3 font-semibold">{tr('Feature')}</th>
                {NOTES.map((n) => (
                  <th key={n.key} scope="col" className="px-3 py-1.5 text-right font-semibold">{tr(n.label)}</th>
                ))}
                <th scope="col" aria-sort="descending" className="px-3 py-1.5 text-right font-semibold">
                  {tr('Priorité')} <span aria-hidden="true">↓</span>
                </th>
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.id} className="border-b border-line">
                  <td className="py-1.5 pr-3">{r.name}</td>
                  {NOTES.map((n) => (
                    <td key={n.key} className="px-3 py-1.5 text-right font-data">{note(r[n.key])}</td>
                  ))}
                  <td className="px-3 py-1.5 text-right font-data font-semibold">{priorityLabel(r.priority)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <p className="m-0 text-[length:var(--sl-text-small)] text-muted">
        {tr('Priorité = (valeur + urgence + réduction du risque) ÷ taille, notes de 1 à 10 saisies dans la feature.')} {tr('Sans note, pas de classement.')} {tr('Rien n’est réordonné tout seul.')}
      </p>
    </section>
  )
}

function Risks({ project: p, mobile }: { project: ProjectDetail; mobile: boolean }) {
  const q = useQuery({ queryKey: ['scale-risks', p.id], queryFn: () => agileApi.scale.risks(p.id) })
  if (q.isPending) return <Loading text={tr('Chargement des risques…')} />
  if (q.isError) return <p role="alert" className="m-0 text-danger">{q.error.message}</p>
  const classes = q.data.classes
  return (
    <section aria-labelledby="inc-roam" className="flex flex-col gap-2.5 border-t border-line pt-3">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h3 id="inc-roam" className="m-0 text-[length:var(--sl-panel-title)] font-semibold">{tr('Risques du programme et des équipes, par traitement')}</h3>
        <a href={`${projectPath(p.id)}?onglet=gouvernance`} className="sl-link inline-flex min-h-[var(--sl-target-min)] items-center">
          {tr('Ouvrir le registre des risques')}
        </a>
      </div>
      <div className={mobile ? 'flex flex-col gap-4' : 'grid grid-cols-[repeat(auto-fit,minmax(12rem,1fr))] gap-4'}>
        {classes.map((c) => (
          <RiskClass key={c.key} c={c} />
        ))}
      </div>
      <p className="m-0 text-[length:var(--sl-text-small)] text-muted">
        {tr('Classement déduit de l’état, de la stratégie et du porteur déjà saisis, sans champ nouveau ; risques du programme et des projets que vous voyez.')} {tr('Un risque survenu le reste affiché.')}
      </p>
    </section>
  )
}

function RiskClass({ c }: { c: RiskClassOut }) {
  const id = `roam-${c.key}`
  return (
    <div className="flex flex-col gap-1.5 border-t-2 border-ink pt-2.5">
      <h4 id={id} className="m-0 font-semibold">{tr('{label} · {n}', { label: tr(c.label), n: c.items.length })}</h4>
      <span className="text-[length:var(--sl-text-small)] text-muted">{tr(c.rule)}</span>
      {c.items.length > 0 && (
        <ul aria-labelledby={id} className="m-0 flex list-none flex-col p-0">
          {c.items.map((r) => (
            <li key={r.id}>
              <a href={`${projectPath(r.project_id)}?onglet=gouvernance`} className="flex min-h-[var(--sl-target-min)] flex-col justify-center border-b border-line py-1.5 text-ink underline">
                <span>
                  {r.label}
                  {r.occurred && <strong className="font-semibold"> {tr('survenu')}</strong>}
                </span>
                <span className="text-[length:var(--sl-text-small)] text-muted">{[r.project, r.owner].filter(Boolean).join(' · ')}</span>
              </a>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}
