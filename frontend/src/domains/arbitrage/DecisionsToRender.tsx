import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'

import { api, type ArbitrationItem } from '../../api'
import { decisionsDueLabel } from '../../lib/decisionsDue'
import { tr } from '../../lib/i18n'
import { plainText } from '../../lib/richText'
import { projectPath } from '../../lib/router'
import { useMe } from '../../lib/session'
import { AnswerDialog } from '../../components/ArbitrationsPanel'
import { Badge } from '../../components/ui/Badge'
import { cardBox } from '../../components/ui/Card'
import { CodeMark } from '../../components/ui/CodeMark'

/**
 * En tête de l'écran Arbitrage : les décisions qu'on attend de la personne, ouvrables d'un clic
 * (le menu, puis la décision). Les mêmes données que le tableau de bord : `/me/arbitrations`,
 * déjà limitées aux projets lisibles et aux décisions adressées à la personne.
 */
export function DecisionsToRender() {
  const me = useMe().data
  const due = useQuery({ queryKey: ['me', 'arbitrations'], queryFn: api.arbitrations.mine, enabled: Boolean(me?.is_member) })
  const [answering, setAnswering] = useState<ArbitrationItem | null>(null)
  const rows = due.data ?? []
  if (!rows.length) return null
  return (
    <section aria-label={decisionsDueLabel(rows.length)} className={`flex flex-col gap-2 ${cardBox} px-4 py-3`}>
      <h2 className="m-0 flex items-center gap-2 border-b border-line pb-2 text-[length:var(--sl-card-title)] font-display-style">
        {decisionsDueLabel(rows.length)}
        {rows.some((r) => r.late) && <Badge tone="rough">{tr('En retard')}</Badge>}
      </h2>
      <ul className="m-0 flex list-none flex-col p-0">
        {rows.map((r) => (
          <li key={r.id} className="flex items-center justify-between gap-3 border-t border-line first:border-t-0 max-lg:min-h-[var(--sl-row-touch)] max-lg:flex-col max-lg:items-start max-lg:justify-center max-lg:gap-0 max-lg:py-2">
            <button type="button" onClick={() => setAnswering(r)} className="min-w-0 flex-1 bg-transparent py-2 text-left font-semibold text-ink hover:bg-sunken lg:truncate max-lg:w-full max-lg:py-0">
              <CodeMark code={r.code} />{plainText(r.question)}
            </button>
            {/* Le projet s'ouvre à part (audit des liens 0.1.9) */}
            <a href={`${projectPath(r.project_id)}?onglet=arbitrages&arbitrage=${r.id}`} className="shrink-0 text-muted">
              <CodeMark code={r.project_code} />{r.project}
            </a>
          </li>
        ))}
      </ul>
      {answering && <AnswerDialog r={answering} onClose={() => setAnswering(null)} />}
    </section>
  )
}
