/**
 * Programme à échéance et à bénéfices (0.6.6, avancés de la 0.6.8) : sur la synthèse du
 * programme, la date butoir et l'alerte quand un projet enfant finit après elle, puis la carte en
 * lecture des bénéfices consolidés (les siens et ceux de ses projets lisibles), s'il y en a.
 */
import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'

import type { ProjectDetail } from '../../api'
import { portfolioApi, type Benefit } from '../../api/portfolio'
import { Button } from '../../components/ui/Button'
import { Card } from '../../components/ui/Card'
import { CodeMark } from '../../components/ui/CodeMark'
import { day } from '../../lib/format'
import { tr } from '../../lib/i18n'
import { projectPath } from '../../lib/router'

/** Bénéfices montrés d'abord : les suivants se déplient (28 bénéfices repoussaient les sous-projets très bas). */
const BENEFITS_SHOWN = 5

export function ProgrammeOutlook({ project: p, benefits }: { project: ProjectDetail; benefits: boolean }) {
  const late = p.deadline_overrun ?? []
  return (
    <>
      {p.deadline && late.length > 0 && (
        <div role="alert" className="rounded-ui border border-danger/40 bg-danger-soft px-4 py-3">
          <strong className="font-semibold">{tr('Date butoir du programme dépassée : {date}.', { date: day(p.deadline) })}</strong>{' '}
          {late.length > 1
            ? tr('Ces projets finissent après elle : {names}.', { names: late.join(', ') })
            : tr('Ce projet finit après elle : {names}.', { names: late[0] })}
        </div>
      )}
      {p.deadline && late.length === 0 && (
        <p className="m-0 text-muted">{tr('Date butoir du programme : {date}. Tous ses projets finissent avant.', { date: day(p.deadline) })}</p>
      )}
      {benefits && <ProgrammeBenefitsCard project={p} />}
    </>
  )
}

const value = (b: Benefit) => {
  if (b.amounts_hidden) return '—'
  const unit = b.unit ? ` ${b.unit}` : ''
  if (b.actual !== null) return b.target !== null ? tr('{actual}{unit} sur {target}{unit}', { actual: b.actual, target: b.target, unit }) : `${b.actual}${unit}`
  return b.target !== null ? tr('cible {target}{unit}', { target: b.target, unit }) : tr('non mesuré')
}

function ProgrammeBenefitsCard({ project: p }: { project: ProjectDetail }) {
  const q = useQuery({ queryKey: ['benefits-programme', p.id], queryFn: () => portfolioApi.benefits.ofProgramme(p.id) })
  const [all, setAll] = useState(false)
  const rows = q.data?.rows ?? []
  const shown = all ? rows : rows.slice(0, BENEFITS_SHOWN)
  // Sans bénéfice d'un projet du programme, la carte redirait ceux du programme, déjà montrés
  if (!rows.some((r) => r.project.id !== p.id)) return null
  return (
    <Card className="flex flex-col">
      <div className="flex flex-wrap items-baseline justify-between gap-3 border-b border-line px-5 py-3">
        <h2 className="m-0 text-[length:var(--sl-panel-title)] font-display-style">{tr('Bénéfices du programme')}</h2>
        <span className="text-[length:var(--sl-text-small)] text-muted">
          {tr(rows.length > 1 ? '{n} bénéfices · {measured} mesurés · {reached} atteints' : '{n} bénéfice · {measured} mesuré · {reached} atteint', { n: rows.length, measured: q.data?.measured ?? 0, reached: q.data?.reached ?? 0 })}
        </span>
      </div>
      <ul className="m-0 flex list-none flex-col p-0">
        {shown.map((r) => (
          <li key={r.benefit.id} className="grid grid-cols-[minmax(0,1fr)_auto] gap-x-3 border-t border-line px-5 py-2.5 first:border-t-0">
            <span className="min-w-0">
              <span className="block"><CodeMark code={r.benefit.code} />{r.benefit.label}</span>
              <span className="block text-[length:var(--sl-text-small)] text-muted">
                {r.project.id === p.id ? tr('Programme') : <a href={projectPath(r.project.id)} className="sl-link"><CodeMark code={r.project.code} />{r.project.name}</a>}
              </span>
            </span>
            <span className="text-right">
              <span className="block font-data">{value(r.benefit)}</span>
              {r.benefit.reached !== null && <span className="block text-[length:var(--sl-text-small)] text-muted">{r.benefit.reached ? tr('atteint') : tr('non atteint')}</span>}
            </span>
          </li>
        ))}
      </ul>
      {rows.length > BENEFITS_SHOWN && (
        <div className="border-t border-line px-5 py-2">
          <Button size="sm" variant="ghost" aria-expanded={all} onClick={() => setAll(!all)}>
            {all ? tr('Réduire la liste') : tr('Voir les {n} autres', { n: rows.length - BENEFITS_SHOWN })}
          </Button>
        </div>
      )}
      <p className="m-0 border-t border-line px-5 py-2.5 text-[length:var(--sl-text-small)] text-muted">{tr('En lecture : chaque bénéfice se met à jour dans la fiche de son projet.')}</p>
    </Card>
  )
}
