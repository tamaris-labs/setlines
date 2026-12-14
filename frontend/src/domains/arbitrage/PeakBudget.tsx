/**
 * Besoin par exercice de la vue Arbitrage : le reste à engager réparti au prorata de la charge,
 * plan validé, aujourd'hui, scénario. En 0.5.1 (P14, maquette validée le 28/11, vue 8) : le budget
 * des demandes simulées compte dans le scénario, isolé dans la colonne « dont demandes simulées »,
 * et se modifie ici ; sans montant, une demande pèse sur la charge seule.
 */
import { type PeakExtra, type PeakView } from '../../api'
import { Card, CardHeader } from '../../components/ui/Card'
import { DataTable, type Column } from '../../components/ui/DataTable'
import { Input } from '../../components/ui/Field'
import { cn } from '../../lib/cn'
import { euros } from '../../lib/format'
import { tr } from '../../lib/i18n'

export function PeakBudget({
  current,
  now: nowRows,
  open,
  extras,
  onBudget,
}: {
  current: PeakView
  /** Le besoin d'aujourd'hui, sans scénario */
  now: PeakView['budget'] | undefined
  /** Un scénario est ouvert */
  open: boolean
  extras: PeakExtra[]
  onBudget: (key: string, budget: number | null) => void
}) {
  return (
    <Card className="overflow-hidden">
      <CardHeader title={tr('Besoin par exercice')} subtitle={tr('Reste à engager, réparti au prorata de la charge ; les crédits saisis projet par projet sont au Plan pluriannuel')} />
      {current.budget === null ? (
        <p className="m-0 border-t border-line px-5 py-3 text-muted">{tr('Montants réservés aux personnes qui les voient tous.')}</p>
      ) : (
        <Table current={current} nowRows={nowRows} open={open} extras={extras} onBudget={onBudget} />
      )}
    </Card>
  )
}

function Table({ current, nowRows, open, extras, onBudget }: { current: PeakView; nowRows: PeakView['budget'] | undefined; open: boolean; extras: PeakExtra[]; onBudget: (key: string, budget: number | null) => void }) {
  // N8 (0.1.17) : ce qui a changé depuis le plan validé (projets ajoutés, montants revus,
  // dépenses faites) et ce que déplace le scénario ne se mélangent plus
  const now = new Map((nowRows ?? []).map((b) => [b.year, b.scenario]))
  const simulated = open && extras.length > 0
  const gap = (d: number) => (Math.abs(d) < 1000 ? '—' : `${d > 0 ? '+' : '−'}${euros(Math.abs(d))}`)
  const tone = (d: number) => Math.abs(d) >= 1000 && (d > 0 ? 'text-swell' : 'text-calm')
  type Row = NonNullable<PeakView['budget']>[number]
  const todayOf = (b: Row) => now.get(b.year) ?? (open ? 0 : b.scenario)
  const gapCell = (d: number) => <span className={cn('font-data', tone(d))}>{gap(d)}</span>
  const columns: Column<Row>[] = [
    { key: 'year', header: tr('Exercice'), primary: true, cell: (b) => <span className="font-data">{b.year}</span> },
    { key: 'baseline', header: tr('Plan validé'), align: 'end', secondary: true, cell: (b) => <span className="font-data">{euros(b.baseline)}</span> },
    { key: 'today', header: tr('Aujourd’hui'), align: 'end', cell: (b) => <span className="font-data">{euros(todayOf(b))}</span> },
    { key: 'since', header: tr('Depuis la validation'), align: 'end', cell: (b) => gapCell(todayOf(b) - b.baseline) },
    ...(open ? [{ key: 'scenario', header: tr('Scénario'), align: 'end' as const, cell: (b: Row) => <span className="font-data">{euros(b.scenario)}</span> }] : []),
    ...(simulated
      ? [{ key: 'extras', header: tr('dont demandes simulées'), align: 'end' as const, secondary: true, cell: (b: Row) => <span className="font-data">{b.extras ? euros(b.extras) : '—'}</span> }]
      : []),
    ...(open ? [{ key: 'moved', header: tr('Déplacé par le scénario'), align: 'end' as const, cell: (b: Row) => gapCell(b.scenario - todayOf(b)) }] : []),
  ]
  const without = extras.filter((e) => !e.budget)
  return (
    <>
      <div className="border-t border-line">
        <DataTable
          caption={tr('Besoin par exercice')}
          phone="cards" // une suite de chiffres : chacun garde son libellé au téléphone
          captionHidden
          columns={columns}
          rows={current.budget ?? []}
          rowKey={(b) => String(b.year)}
          empty={tr('Aucun exercice.')}
        />
      </div>
      {simulated && (
        <div className="flex flex-col gap-2 border-t border-line px-5 py-3">
          <h3 className="m-0 text-[length:var(--sl-text-small)] font-semibold">{tr('Budget des demandes simulées')}</h3>
          {extras.map((e) => (
            <label key={e.key} className="flex flex-wrap items-center gap-2">
              <span className="min-w-0 flex-1 truncate" title={e.name}>{e.name}</span>
              <Input
                type="number"
                min={0}
                step="1000"
                className="w-36"
                aria-label={tr('Budget estimé de {name}', { name: e.name })}
                placeholder="€"
                value={e.budget ?? ''}
                onChange={(ev) => onBudget(e.key, ev.target.value === '' ? null : Math.max(0, Number(ev.target.value)))}
              />
            </label>
          ))}
          {without.map((e) => (
            <p key={e.key} className="m-0 text-[length:var(--sl-text-small)] text-muted">
              {tr('{name} n’a pas de budget estimé : elle pèse sur la charge seule.', { name: e.name })}
            </p>
          ))}
          <p className="m-0 text-[length:var(--sl-text-min)] text-muted">{tr('Réparti au prorata de la charge de la demande, comme le reste à engager des projets.')}</p>
        </div>
      )}
    </>
  )
}
