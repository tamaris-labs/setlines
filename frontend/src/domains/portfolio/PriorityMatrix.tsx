import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'

import { api, type PriorityItem } from '../../api'
import { cn } from '../../lib/cn'
import { euros } from '../../lib/format'
import { axisLabel, itemFacts, itemHref, itemRef, matrix, missingLabel, QUADRANTS, quadrantInfo, RISK_CUT, VALUE_CUT, type Axis, type QuadrantKey } from '../../lib/priorities'
import { hashParam } from '../../lib/router'
import { Badge } from '../../components/ui/Badge'
import { Card, CardHeader, itemBox } from '../../components/ui/Card'
import { FoldList } from '../../components/ui/Fold'
import { Segmented } from '../../components/ui/Tabs'
import { WeatherIcon } from '../../components/WeatherIcon'
import { tr } from '../../lib/i18n'

/** Teinte de chaque quadrant (jetons seulement) : vert à engager, rouge à éviter */
const tone: Record<QuadrantKey, string> = {
  quick: 'border-t-calm',
  major: 'border-t-accent',
  question: 'border-t-line',
  avoid: 'border-t-rough',
}

function Row({ item }: { item: PriorityItem }) {
  const ref = itemRef(item)
  return (
    <li className="border-b border-line last:border-0">
      <a href={itemHref(item)} className="flex items-start gap-3 px-4 py-2.5 text-ink no-underline hover:bg-sunken">
        {item.weather ? <WeatherIcon weather={item.weather} size={16} /> : <span className="w-4 shrink-0" aria-hidden="true" />}
        <span className="flex min-w-0 flex-1 flex-col">
          <span className="flex flex-wrap items-baseline gap-x-2 font-semibold">
            {item.name}
            {ref && <Badge tone="neutral">{tr('Demande {ref}', { ref })}</Badge>}
          </span>
          <span className="text-[length:var(--sl-text-small)] text-muted">
            {itemFacts(item) || tr('Rien de noté')}
            {item.budget !== null && item.budget > 0 && ` · ${euros(item.budget)}`}
          </span>
        </span>
      </a>
    </li>
  )
}

function Group({ title, hint, items, className, empty = tr('Aucun') }: { title: string; hint?: string; items: PriorityItem[]; className?: string; empty?: string }) {
  return (
    <section aria-label={title} className={cn(`flex min-w-0 flex-col ${itemBox}`, className)}>
      <header className="flex flex-col gap-0.5 border-b border-line px-4 py-2.5">
        <h3 className="m-0 flex items-baseline gap-2 text-[length:var(--sl-text)] font-semibold">
          {title}
          <span className="font-data text-[length:var(--sl-text-min)] font-normal text-muted">{items.length}</span>
        </h3>
        {hint && <p className="m-0 text-[length:var(--sl-text-small)] text-muted max-lg:hidden">{hint}</p>}
      </header>
      {items.length ? <FoldList items={items} limit={4} desktopLimit={8} row={(i) => <Row key={`${i.kind}-${i.id}`} item={i} />} /> : <p className="m-0 px-4 py-3 text-muted">{empty}</p>}
    </section>
  )
}

/**
 * Priorisation · Portefeuille (lot EB, rc.12) : valeur × effort ou valeur × risque.
 * Une liste par quadrant, en grille 2 × 2 à l'écran, empilées au téléphone (jamais un nuage de
 * points) ; la valeur non notée à part ; le confidentiel compté, jamais nommé.
 */
export function PriorityMatrix() {
  const query = useQuery({ queryKey: ['portfolio', 'priorities'], queryFn: api.priorities })
  const [axis, setAxis] = useState<Axis>(() => (hashParam('axe') === 'risque' ? 'risk' : 'effort'))
  const pick = (a: Axis) => {
    setAxis(a)
    window.history.replaceState(null, '', a === 'risk' ? '#/?vue=priorisation&axe=risque' : '#/?vue=priorisation')
  }
  const data = query.data
  const m = data ? matrix(data.items, axis) : null
  const info = quadrantInfo[axis]
  const second = axis === 'effort' ? [tr('Effort contenu'), tr('Effort important')] : [tr('Risque maîtrisé'), tr('Risque fort')]
  const rule =
    axis === 'effort'
      ? m?.cut !== null && m?.cut !== undefined
        ? tr('effort restant au-dessus de {round} jours, la médiane du périmètre', { round: Math.round(m.cut) })
        : tr('effort restant comparé à la médiane du périmètre')
      : tr('pire risque ouvert de criticité {RISK_CUT} ou plus', { RISK_CUT })

  return (
    <Card className="overflow-hidden">
      <CardHeader
        title={tr('Priorisation')}
        count={data?.items.length}
        subtitle={tr('Chaque projet et chaque demande notée, selon sa valeur et son effort ou son risque.')}
        actions={
          <Segmented
            label={tr('Axe de la matrice')}
            value={axis}
            options={[
              ['effort', axisLabel.effort],
              ['risk', axisLabel.risk],
            ]}
            onChange={pick}
          />
        }
      />
      {query.isPending && <p className="m-0 px-5 py-4 text-muted">{tr('Chargement…')}</p>}
      {query.isError && <p className="m-0 px-5 py-4 text-muted">{tr('La matrice n\'a pas pu être chargée.')}</p>}
      {m && data && (
        <div className="flex flex-col gap-4 p-5 max-lg:p-3">
          <div className="grid gap-3 lg:grid-cols-[auto_minmax(0,1fr)_minmax(0,1fr)]">
            {/* Repères d'axes : à l'écran seulement, la liste du téléphone porte ses titres */}
            <span aria-hidden="true" className="max-lg:hidden" />
            <span className="text-center text-[length:var(--sl-text-min)] tracking-wide text-muted uppercase max-lg:hidden">{second[0]}</span>
            <span className="text-center text-[length:var(--sl-text-min)] tracking-wide text-muted uppercase max-lg:hidden">{second[1]}</span>
            {QUADRANTS.map((k, index) => (
              <div key={k} className="contents">
                {index % 2 === 0 && (
                  <span className="self-center text-[length:var(--sl-text-min)] tracking-wide text-muted uppercase [writing-mode:vertical-rl] rotate-180 max-lg:hidden">
                    {index === 0 ? tr('Valeur haute') : tr('Valeur faible')}
                  </span>
                )}
                <Group title={info[k].title} hint={info[k].hint} items={m.quadrants[k]} className={cn('border-t-4', tone[k])} />
              </div>
            ))}
          </div>
          {m.missing.length > 0 && <Group title={missingLabel[axis]} hint={tr('Valeur notée, mais rien pour la placer sur cet axe.')} items={m.missing} />}
          {m.unrated.length > 0 && (
            <Group
              title={tr('Valeur non notée')}
              hint={tr('Projets sans demande d\'origine notée dans Demandes : listés ici, jamais placés au hasard.')}
              items={m.unrated}
            />
          )}
          <p className="m-0 text-[length:var(--sl-text-small)] text-muted">{tr('Valeur : score de la notation des demandes, haute à partir de {VALUE_CUT} sur 100. Second axe : {rule}.', { VALUE_CUT, rule })}{data.masked > 0 && tr(' {masked} projet{v} confidentiel{v2} compté{v3}, ni nommé{v4} ni placé{v5}.', { masked: data.masked, v: data.masked > 1 ? 's' : '', v2: data.masked > 1 ? 's' : '', v3: data.masked > 1 ? 's' : '', v4: data.masked > 1 ? 's' : '', v5: data.masked > 1 ? 's' : '' })}
          </p>
        </div>
      )}
    </Card>
  )
}
