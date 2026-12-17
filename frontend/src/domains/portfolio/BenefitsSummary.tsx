import { useQuery } from '@tanstack/react-query'

import { api } from '../../api'
import { paybackText, summarySentence } from '../../lib/benefits'
import { cn } from '../../lib/cn'
import { euros } from '../../lib/format'
import { tr } from '../../lib/i18n'
import { projectPath } from '../../lib/router'
import { Card, CardHeader } from '../../components/ui/Card'
import { FoldList } from '../../components/ui/Fold'
import { CodedName } from '../../components/ui/CodeMark'

// Cartes du tableau de bord sur les bénéfices, sorties de `components/BenefitsPanel` (0.7.4, A3.5)
const small = 'text-[length:var(--sl-text-small)]'

/** Tableau de bord : le retour des projets lisibles, classés par délai de retour (lot RB). */
export function RoiSummaryCard() {
  const q = useQuery({ queryKey: ['benefits', 'roi'], queryFn: api.benefits.roiSummary, retry: false })
  const s = q.data
  if (!s || (s.projects.length === 0 && s.non_financial_only === 0)) return null
  const subtitle = s.non_financial_only
    ? tr('{n} projet{v} aux seuls bénéfices non financiers.', { n: s.non_financial_only, v: s.non_financial_only > 1 ? 's' : '' })
    : tr('Coût prévu en face du gain des bénéfices financiers.')
  return (
    <Card>
      <CardHeader title={tr('Retour sur investissement')} subtitle={subtitle} mobileSubtitle />
      {s.projects.length > 0 ? (
        <FoldList
          items={s.projects}
          row={(p) => (
            <li key={p.id} className="border-b border-line last:border-0">
              <a href={projectPath(p.id)} className="flex min-h-row flex-wrap items-center justify-between gap-x-3 px-5 py-2 text-ink no-underline hover:bg-sunken">
                <CodedName code={p.code} name={p.name} />
                <span className={cn(small, 'font-data text-muted')}>
                  {p.payback_years_planned != null || p.cost_planned > 0 ? paybackText(p.payback_years_planned) : tr('{amount} par an', { amount: euros(p.annual_gain) })}
                </span>
              </a>
            </li>
          )}
        />
      ) : (
        <p className="m-0 px-5 py-3 text-muted">{tr('Aucun gain financier déclaré : le retour en euros apparaît quand un bénéfice financier a son gain par an.')}</p>
      )}
    </Card>
  )
}

/**
 * Tableau de bord : un indicateur sobre sur les projets clos que la personne lit (bénéfices
 * mesurés, puis atteints) et les projets clos encore à mesurer. Rien tant qu'aucun projet n'est clos.
 */
export function BenefitsSummaryCard() {
  const q = useQuery({ queryKey: ['benefits', 'summary'], queryFn: api.benefits.summary, retry: false })
  const s = q.data
  if (!s || s.closed === 0) return null
  return (
    <Card>
      <CardHeader title={tr('Bénéfices des projets clos')} subtitle={summarySentence(s)} mobileSubtitle />
      {s.to_measure.length > 0 ? (
        <>
          <p className={cn(small, 'm-0 px-5 pt-3 font-semibold text-muted')}>{tr('À mesurer')}</p>
          <FoldList
            items={s.to_measure}
            row={(p) => (
              <li key={p.id} className="border-b border-line last:border-0">
                <a href={projectPath(p.id)} className="flex min-h-row items-center px-5 py-2 text-ink no-underline hover:bg-sunken">
                  <CodedName code={p.code} name={p.name} />
                </a>
              </li>
            )}
          />
        </>
      ) : (
        <p className="m-0 px-5 py-3 text-muted">{s.with_benefits ? tr('Tous les bénéfices déclarés sont mesurés.') : tr('Déclarez les bénéfices attendus dès la demande : ils se mesurent à la clôture.')}</p>
      )}
    </Card>
  )
}
