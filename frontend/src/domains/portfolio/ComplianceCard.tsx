import { useQuery } from '@tanstack/react-query'

import { CompliancePill } from '../../components/CompliancePill'
import { Card } from '../../components/ui/Card'
import { portfolioComplianceQuery } from '../../lib/complianceAccess'
import { portfolioGapSentence } from '../../lib/complianceGaps'
import { tr } from '../../lib/i18n'
import { useHidden } from '../../lib/modules'
import { projectPath } from '../../lib/router'
import { useMe } from '../../lib/session'
import { CodeMark } from '../../components/ui/CodeMark'


/**
 * Panorama : conformité du portefeuille (0.5.3, L12, vue 7), au niveau affiché. Seulement les
 * projets que la personne lit : un projet invisible n'est ni nommé ni compté (plan § 6). Sans
 * check-list active, ou module coupé, le bloc n'apparaît pas.
 */
export function ComplianceCard({ ids, whole }: { ids: string[]; whole: boolean }) {
  const me = useMe().data
  const hidden = useHidden(me)
  const shown = Boolean(me?.is_member) && !hidden.has('compliance')
  const q = useQuery({ ...portfolioComplianceQuery, enabled: shown, retry: false })
  const c = q.data
  if (!shown || !c?.enabled || !c.active) return null
  const here = new Set(ids)
  const rows = c.projects.filter((r) => here.has(r.id))
  const gate = (g: string | null) => (g === 'closeout' ? tr('clôture') : tr('lancement'))
  return (
    <Card className="p-4">
      <h2 className="m-0 flex items-baseline gap-2 text-[length:var(--sl-panel-title)] font-display-style">
        {tr('Conformité du portefeuille')} <span className="font-data text-[length:var(--sl-text-min)] font-normal text-muted">{rows.length}</span>
      </h2>
      {/* Tous les manques hors de la carte : la phrase du bas les dit, sans « Aucun manque » au-dessus */}
      {rows.length === 0 ? (
        !(whole && c.projects.length > 0) && <p className="m-0 mt-2 text-[length:var(--sl-text-small)] text-muted">{tr('Aucun manque sur les projets suivis à ce niveau.')}</p>
      ) : (
        <ul className="m-0 mt-2 list-none p-0">
          {rows.slice(0, 6).map((r) => (
            <li key={r.id} className="flex items-baseline justify-between gap-2 border-t border-line py-2 first:border-t-0">
              <span className="flex min-w-0 flex-col">
                <a href={projectPath(r.id)} className="min-w-0 text-ink no-underline hover:underline"><CodeMark code={r.code} />{r.name}</a>
                <span className="text-[length:var(--sl-text-small)] text-muted">{r.templates.join(', ')} · {tr('porte : {gate}', { gate: gate(r.gate) })}</span>
              </span>
              <CompliancePill health={r.health}>
                {r.health === 'blocked' ? tr('{gate} bloquée', { gate: gate(r.gate) }) : r.missing === 1 ? tr('1 manquant') : tr('{n} manquants', { n: r.missing })}
              </CompliancePill>
            </li>
          ))}
        </ul>
      )}
      {rows.length > 6 && <p className="m-0 mt-1 text-[length:var(--sl-text-small)] text-muted">{tr('et {n} autres', { n: rows.length - 6 })}</p>}
      {whole && <p className="m-0 mt-2 text-[length:var(--sl-text-small)] text-muted">{portfolioGapSentence(c.projects.length, rows.length, c.followed)}</p>}
    </Card>
  )
}
