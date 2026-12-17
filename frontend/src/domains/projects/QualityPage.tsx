import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'

import { api } from '../../api'
import { Badge } from '../../components/ui/Badge'
import { Card } from '../../components/ui/Card'
import { EmptyState } from '../../components/ui/EmptyState'
import { Segmented } from '../../components/ui/Tabs'
import { levelLabel, levelTone, scoreTone } from '../../lib/assistant'
import { planPath, projectPath } from '../../lib/router'
import { shownLink, useHidden } from '../../lib/modules'
import { useMe } from '../../lib/session'
import { QueryState } from '../../components/ui/QueryState'
import { ScreenHeader } from '../../components/ui/ScreenHeader'
import { Metric, Metrics } from '../../components/ui/Metrics'
import { labelColon, tr } from '../../lib/i18n'
import { qualityCounts } from '../../lib/quality'
import { CodeMark } from '../../components/ui/CodeMark'

/** Qualité des données : ce qui manque ou se contredit, et où le corriger. Aucun calcul par IA. */
export function QualityPage() {
  const [scope, setScope] = useState<'mine' | 'all'>('mine')
  const hidden = useHidden(useMe().data)
  const query = useQuery({ queryKey: ['quality', scope], queryFn: () => api.quality(scope === 'mine') })
  const data = query.data
  // Chaque projet compté une fois : à corriger, sinon à vérifier, sinon sans remarque (rejeu du 18/11)
  const counts = qualityCounts(data?.projects ?? [])
  const clean = counts.clean

  return (
    <div className="flex flex-col gap-5">
      <ScreenHeader title={tr('Qualité des données')} note={tr('Des données justes rendent les alertes justes : projets en tunnel, dates qui glissent, budgets qui dérivent.')}>
        <div>
          <Segmented
            label={tr('Périmètre')}
            value={scope}
            onChange={setScope}
            options={[
              ['mine', tr('Les projets que je modifie')],
              ['all', tr('Tous ceux que je vois')],
            ]}
          />
        </div>
      </ScreenHeader>

      <QueryState
        query={query}
        shape="block"
        fallback={tr('La vérification n’a pas pu se faire.')}
        isEmpty={(d) => d.projects.length === 0}
        empty={
          <EmptyState>
            {scope === 'mine' ? tr('Vous ne modifiez aucun projet en cours.') : tr('Aucun projet en cours à vérifier.')}
          </EmptyState>
        }
      >
        {(data) => (
          <>
            <Metrics label={tr('Résumé')}>
              <Metric value={data.projects.length} label={tr('Projets vérifiés, programmes et projets en préparation compris')} short={tr('Vérifiés')} />
              <Metric value={counts.toFix} label={tr('À corriger')} tone={counts.toFix ? 'rough' : 'calm'} />
              <Metric value={counts.toCheck} label={tr('À vérifier')} tone={counts.toCheck ? 'swell' : 'calm'} />
              <Metric value={clean} label={tr('Sans remarque')} tone="calm" />
            </Metrics>

          <div className="flex flex-col gap-3">
            {data.projects
              .filter((p) => p.findings.length > 0)
              .map((p) => (
                <Card key={p.id}>
                  <div className="flex flex-wrap items-center justify-between gap-2 border-b border-line px-5 py-3">
                    <a href={projectPath(p.id)} className="font-semibold text-ink">
                      <CodeMark code={p.code} />{p.name}
                    </a>
                    <Badge tone={scoreTone(p.score)}>{p.score} / 100</Badge>
                  </div>
                  <ul className="m-0 flex list-none flex-col p-0">
                    {p.findings.map((f) => (
                      <li key={f.code + f.message} className="flex flex-wrap items-center gap-3 border-b border-line px-5 py-2.5 last:border-b-0">
                        <Badge tone={levelTone[f.level]} className="shrink-0">
                          {levelLabel[f.level]}
                        </Badge>
                        {/* Au téléphone : état et action sur une ligne, l'anomalie en pleine largeur dessous (parcours 0.9.2, C13) */}
                        <span className="min-w-0 flex-1 max-lg:order-last max-lg:basis-full">{f.message}</span>
                        {p.can_edit && (
                          <a href={f.fix === 'planning' ? (shownLink(planPath(p.id), hidden) ?? projectPath(p.id)) : projectPath(p.id)} className="shrink-0 text-[length:var(--sl-text-small)] max-lg:ml-auto">{tr('Corriger ({fix})', { fix: f.fix })}
                            {/* Nom distinct pour chaque lien (RGAA 6.1, 0.9.2) : le projet et l'anomalie suivent le libellé visible */}
                            <span className="sr-only">{`, ${labelColon(p.name)}${f.message}`}</span>
                          </a>
                        )}
                      </li>
                    ))}
                  </ul>
                </Card>
              ))}
          </div>
            {clean > 0 && data.projects.length > clean && (
              <p className="m-0 text-muted">{tr(clean > 1 ? '{clean} projets sans remarque ne sont pas affichés.' : '{clean} projet sans remarque n’est pas affiché.', { clean })}</p>
            )}
          </>
        )}
      </QueryState>
    </div>
  )
}



