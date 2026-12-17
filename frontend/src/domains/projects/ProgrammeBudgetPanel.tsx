/**
 * Onglet Budget d'un programme (0.5.0, lot 5) : le cumul de ses sous-projets, en lecture. Le budget
 * se saisit sur les sous-projets ; un sous-projet confidentiel est compté sans être nommé, un
 * sous-projet que la personne ne lit pas reste hors du cumul et l'écran le dit. En 0.5.1 : l'AP du
 * programme (public) ou son enveloppe pluriannuelle (privé) au-dessus, et l'import d'un fichier
 * dont chaque ligne vise un sous-projet.
 */
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'

import { api, type Budget } from '../../api'
import { Card } from '../../components/ui/Card'
import { ScreenActions } from '../../components/ui/PageActions'
import { byYear, SPENT_HINT } from '../../lib/budget'
import { euros } from '../../lib/format'
import { tr } from '../../lib/i18n'
import { projectPath } from '../../lib/router'
import { ApCp, apAction, opensAp, showsAp } from './BudgetAp'
import { ImportDialog, importActions } from './BudgetImport'
import { CodeMark } from '../../components/ui/CodeMark'

export function ProgrammeBudgetPanel({ projectId, projectName = '' }: { projectId: string; projectName?: string }) {
  const qc = useQueryClient()
  const query = useQuery({ queryKey: ['budget', 'programme', projectId], queryFn: () => api.budget.programme(projectId) })
  // AP ou enveloppe du programme, et droit d'importer : le budget du programme lui-même
  const own = useQuery({ queryKey: ['budget', projectId], queryFn: () => api.budget.get(projectId) })
  const [importing, setImporting] = useState(false)
  // Mêmes règles que le budget d'un projet (P8, 0.6.5) : l'AP ou l'enveloppe ne paraît qu'une fois
  // ouverte, depuis le menu d'actions
  const [creatingAp, setCreatingAp] = useState(false)
  const b = query.data
  if (!b) return null
  const setOwn = (x: Budget) => {
    qc.setQueryData(['budget', projectId], x)
    qc.invalidateQueries({ queryKey: ['project', projectId] })
  }
  const cell = 'px-2 py-1.5 text-right'
  return (
    <Card className="flex flex-col">
      <div className="flex flex-col gap-1 border-b border-line px-5 py-3">
        <div className="flex items-center justify-between gap-3">
          <h2 className="m-0 text-[length:var(--sl-panel-title)] font-display-style">{tr('Budget du programme')}</h2>
          <ScreenActions
            secondary={[
              ...(own.data?.can_import ? importActions(projectId, projectName, () => setImporting(true)) : []),
              ...(own.data && opensAp(own.data) && !creatingAp ? [{ label: apAction(own.data), group: 'setting' as const, onSelect: () => setCreatingAp(true) }] : []),
            ]}
          />
          {own.data?.can_import && <ImportDialog projectId={projectId} open={importing} onOpenChange={setImporting} />}
        </div>
        <p className="m-0 text-muted">
          {tr('Cumul de ses sous-projets, en lecture : le budget se saisit sur chacun d’eux.')} {tr('Règle du programme : tout le programme, sous-projets terminés compris, brouillons exclus ; avancement pondéré par la charge.')}
        </p>
        {!!b.drafts && (
          <p className="m-0 text-muted">
            {b.drafts > 1 ? tr('{count} sous-projets en brouillon ne sont pas comptés.', { count: b.drafts }) : tr('Un sous-projet en brouillon n’est pas compté.')}
          </p>
        )}
        {b.unread > 0 && (
          <p role="status" className="m-0 text-swell">
            {b.unread > 1 ? tr('Cumul partiel : {count} sous-projets que vous ne lisez pas n’y figurent pas.', { count: b.unread }) : tr('Cumul partiel : un sous-projet que vous ne lisez pas n’y figure pas.')}
          </p>
        )}
      </div>
      {own.data && (showsAp(own.data) || creatingAp) && (
        <section aria-label={own.data.sector === 'public' ? tr('Autorisation de programme') : tr('Enveloppe pluriannuelle')} className="border-b border-line">
          <ApCp
            b={own.data}
            projectId={projectId}
            programme
            creating={creatingAp && !own.data.authorisation}
            onChange={(x) => {
              setOwn(x)
              setCreatingAp(false)
            }}
            onClose={() => setCreatingAp(false)}
          />
        </section>
      )}
      <div role="region" tabIndex={0} aria-label={tr('Budget des sous-projets, tableau défilant')} className="overflow-x-auto">
        <table className="sl-table w-full border-collapse text-left">
          <caption className="sr-only">{tr('Budget des sous-projets')}</caption>
          <thead>
            <tr className="text-[length:var(--sl-text-min)] text-muted">
              <th className="px-5 py-2 font-medium">{tr('Sous-projet')}</th>
              <th className="px-2 py-2 text-right font-medium">{tr('Prévu')}</th>
              <th className="px-2 py-2 text-right font-medium">{tr('Engagé')}</th>
              <th className="px-2 py-2 text-right font-medium" title={SPENT_HINT}>{tr('Réalisé (facturé)')}</th>
              <th className="px-5 py-2 text-right font-medium">{own.data && own.data.sector !== 'public' ? tr('Payé') : tr('Mandaté')}</th>
            </tr>
          </thead>
          <tbody className="font-data">
            {b.projects.map((p) => (
              <tr key={p.id} className="border-t border-line">
                <td className="px-5 py-1.5 font-body">
                  <a href={`${projectPath(p.id)}?onglet=budget`}><CodeMark code={p.code} />{p.name}</a>
                </td>
                <td className={cell}>{euros(p.planned)}</td>
                <td className={cell}>{euros(p.committed)}</td>
                <td className={cell}>{euros(p.spent)}</td>
                <td className="px-5 py-1.5 text-right">{euros(p.paid)}</td>
              </tr>
            ))}
            {b.confidential && (
              <tr className="border-t border-line text-muted">
                <td className="px-5 py-1.5 font-body">{b.confidential.count > 1 ? tr('{count} sous-projets confidentiels', { count: b.confidential.count }) : tr('Un sous-projet confidentiel')}</td>
                <td className={cell}>{euros(b.confidential.planned)}</td>
                <td className={cell}>{euros(b.confidential.committed)}</td>
                <td className={cell}>{euros(b.confidential.spent)}</td>
                <td className="px-5 py-1.5 text-right">—</td>
              </tr>
            )}
            <tr className="border-t border-line font-semibold">
              <td className="px-5 py-2 font-body">{tr('Total du programme')}</td>
              <td className={cell}>{euros(b.planned)}</td>
              <td className={cell}>{euros(b.committed)}</td>
              <td className={cell}>{euros(b.spent)}</td>
              <td className="px-5 py-2 text-right">{euros(b.paid)}</td>
            </tr>
          </tbody>
        </table>
      </div>
      {b.rows.length > 0 && (
        <div className="border-t border-line px-5 py-3">
          <h3 className="m-0 mb-2 text-[length:var(--sl-text-small)] font-semibold">{tr('Par exercice (sous-projets nommés)')}</h3>
          <ul className="m-0 flex list-none flex-col gap-1 p-0 font-data">
            {byYear(b.rows).map((y) => (
              <li key={y.year}>
                {tr('{year} : {planned} prévus, {committed} engagés, {spent} facturés, {paid} mandatés', {
                  year: y.year,
                  planned: euros(y.total.planned),
                  committed: euros(y.total.committed),
                  spent: euros(y.total.spent),
                  paid: euros(y.total.paid),
                })}
              </li>
            ))}
          </ul>
        </div>
      )}
    </Card>
  )
}
