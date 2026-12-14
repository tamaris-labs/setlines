/**
 * Les trois chiffres de charge par équipe (P9, 0.4.2), le mois en cours : demandé, après
 * arbitrage, affecté, face à la capacité. Définis partout pareil (`lib/weekLoad.ts`). Montrés quand
 * l'Arbitrage est actif (taille Portefeuille) ; jamais par personne, et le chiffre affecté n'est
 * pas donné sous trois membres.
 */
import { useQuery } from '@tanstack/react-query'

import { api } from '../../api'
import { Card, CardHeader } from '../../components/ui/Card'
import { ErrorNotice } from '../../components/ui/ErrorNotice'
import { tr } from '../../lib/i18n'
import { FIGURES, days } from '../../lib/weekLoad'

export function TeamFigures() {
  const figures = useQuery({ queryKey: ['load-teams'], queryFn: api.load.teams })
  if (figures.isError)
    return (
      <Card>
        <CardHeader title={tr('Trois chiffres de charge')} />
        <div className="border-t border-line px-3 py-3 sm:px-5">
          <ErrorNotice error={new Error(tr('Les chiffres de charge ne se sont pas chargés.'))} onRetry={() => void figures.refetch()} />
        </div>
      </Card>
    )
  const rows = figures.data ?? []
  if (!rows.length) return null
  const defs = FIGURES()
  const cell = 'px-1 py-1.5 text-right font-data whitespace-nowrap sm:px-2'
  const head = 'px-1 py-1.5 text-right align-bottom font-normal sm:px-2'
  return (
    <Card>
      <CardHeader title={tr('Trois chiffres de charge')} subtitle={tr('Le mois en cours, en jours/homme.')} mobileSubtitle />
      <div className="overflow-x-auto border-t border-line px-3 py-3 sm:px-5" role="region" tabIndex={0} aria-label={tr('Trois chiffres de charge')}>
        <table className="w-full border-collapse text-left">
          <caption className="sr-only">{tr('Charge demandée, après arbitrage et affectée, par équipe, le mois en cours')}</caption>
          <thead>
            <tr className="text-[length:var(--sl-text-small)] text-muted">
              <th scope="col" className="py-1.5 pr-2 align-bottom font-normal">{tr('Équipe')}</th>
              <th scope="col" className={head} title={defs.requested}>{tr('Demandé')}</th>
              <th scope="col" className={head} title={defs.arbitrated}>{tr('Après arbitrage')}</th>
              <th scope="col" className={head} title={defs.assigned}>{tr('Affecté')}</th>
              <th scope="col" className={head}>{tr('Capacité')}</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((t) => {
              const m = t.months[0]
              return (
                <tr key={t.id} className="border-t border-line">
                  <th scope="row" className="py-1.5 pr-2 font-normal">{t.name}</th>
                  <td className={cell}>{days(m.requested)}</td>
                  <td className={cell}>{days(m.arbitrated)}</td>
                  <td className={cell}>{m.assigned === null ? <span className="text-muted" title={tr('Non donné sous trois membres : il reconnaîtrait la personne.')}>—</span> : days(m.assigned)}</td>
                  <td className={cell}>{days(m.capacity)}</td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
      <p className="m-0 border-t border-line px-3 pt-3 text-[length:var(--sl-text-small)] sm:px-5">{tr('Un chiffre au-dessus de la capacité dit une équipe trop sollicitée ; l’écart entre demandé et après arbitrage est ce que l’arbitrage a reporté.')}</p>
      <ul className="m-0 flex list-none flex-col gap-1 px-3 py-3 text-[length:var(--sl-text-small)] text-muted sm:px-5">
        {[defs.requested, defs.arbitrated, defs.assigned].map((d) => (
          <li key={d}>{d}</li>
        ))}
      </ul>
    </Card>
  )
}
