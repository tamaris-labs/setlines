import { useMutation } from '@tanstack/react-query'

import { api, type SavedScenario } from '../../api'
import { Button } from '../../components/ui/Button'
import { Card } from '../../components/ui/Card'
import { DataTable } from '../../components/ui/DataTable'
import { CoverageNote } from './CoverageNote'
import { download } from '../../lib/download'
import { fileName, stem } from '../../lib/exports'
import { localToday } from '../../lib/format'
import { Select } from '../../components/ui/Field'
import { cn } from '../../lib/cn'
import { day } from '../../lib/format'
import { tr } from '../../lib/i18n'
import { compareRows } from '../../lib/optionCompare'
import { weeks } from '../../lib/peak'
import type { OptionFacts } from '../../lib/workshop'

/** « A · nom », sans doubler la lettre quand le nom du scénario la porte déjà (« A · … », notes 0.3.1) */
const lettered = (letter: 'A' | 'B', name: string) => (/^[AB]\s*[·:.-]/.test(name) && name.startsWith(letter) ? name : `${letter} · ${name}`)

type Row = ReturnType<typeof compareRows>[number]

/** Choix d'un scénario pour l'option A ou B */
function Picker({ slot, list, value, onPick }: { slot: number; list: SavedScenario[]; value: string; onPick: (id: string) => void }) {
  const letter = slot === 0 ? 'A' : 'B'
  return (
    <label className="flex min-w-0 flex-col gap-1">
      <span className="text-[length:var(--sl-text-min)] tracking-wide text-muted uppercase">{tr('Option {letter}', { letter })}</span>
      <Select value={value} onChange={(e) => onPick(e.target.value)} aria-label={tr('Scénario de l’option {letter}', { letter })}>
        <option value="">{tr('Choisir un scénario…')}</option>
        {list.map((s) => (
          <option key={s.id} value={s.id}>
            {s.name}
          </option>
        ))}
      </Select>
    </label>
  )
}

/** Effet d'une option sur les projets dont la fin ou l'état change */
function Effects({ f }: { f: OptionFacts }) {
  return (
    <div className="flex min-w-0 flex-col gap-1">
      <span className="text-[length:var(--sl-text-min)] tracking-wide text-muted uppercase">{tr('Effet par projet')} · {f.name}</span>
      {f.changed.length === 0 && <span className="text-muted">{tr('Aucun projet ne change de fin.')}</span>}
      <ul className="m-0 flex list-none flex-col gap-1 p-0 text-[length:var(--sl-text-small)]">
        {f.changed.slice(0, 8).map((c) => (
          <li key={c.id} className="flex flex-wrap justify-between gap-x-3">
            <span className="min-w-0 truncate" title={c.name}>{c.name}</span>
            <span className="font-data text-muted">
              {c.state === 'stopped' ? tr('arrêté') : c.state === 'suspended' ? 'suspendu' : c.state === 'unplannable' ? tr('non planifiable') : (
                <>
                  {c.base ? day(c.base) : '—'} → <span className="text-ink">{c.option ? day(c.option) : '—'}</span>
                  {c.base && c.option ? ` (${weeks(Math.round((new Date(c.option).getTime() - new Date(c.base).getTime()) / 604_800_000))})` : ''}
                </>
              )}
            </span>
          </li>
        ))}
      </ul>
    </div>
  )
}

/** Les deux options en Excel, à côté du plan validé (lot EF), avec leur couverture (0.5.2). */
function ExportOptions({ ids }: { ids: string[] }) {
  const run = useMutation({
    mutationFn: () => api.peak.xlsx(ids),
    onSuccess: (blob) => download(blob, `${fileName(stem('arbitrage'), stem('scenarios'), localToday())}.xlsx`),
  })
  return (
    <div className="flex flex-col items-end gap-1">
      <Button variant="secondary" disabled={run.isPending} onClick={() => run.mutate()}>
        {run.isPending ? tr('Export…') : tr('Exporter les deux options (Excel)')}
      </Button>
      {run.isError && (
        <p role="alert" className="m-0 text-[length:var(--sl-text-small)] text-danger">
          {tr('Export impossible : {message}', { message: (run.error as Error).message })}
        </p>
      )}
    </div>
  )
}

/**
 * Les deux options côte à côte (0.3.1, lot 3) : un critère par ligne, A et B alignés, la meilleure
 * valeur en gras ; l'effet par projet vient dessous. Remplace deux cartes qu'il fallait lire à tour de rôle.
 */
export function OptionCompare({
  list,
  picked,
  onPick,
  options,
  loading,
}: {
  list: SavedScenario[]
  picked: string[]
  onPick: (slot: number, id: string) => void
  /** Les deux options calculées, ou vide tant qu'elles ne le sont pas */
  options: OptionFacts[]
  loading: boolean
}) {
  const rows = options.length === 2 ? compareRows(options[0], options[1]) : []
  return (
    <Card className="flex flex-col gap-4 p-5">
      <div className="grid gap-3 sm:grid-cols-2">
        {[0, 1].map((slot) => (
          <Picker key={slot} slot={slot} list={list} value={picked[slot] ?? ''} onPick={(id) => onPick(slot, id)} />
        ))}
      </div>
      {loading && <p className="m-0 text-muted">{tr('Calcul…')}</p>}
      {rows.length > 0 && (
        <>
          <DataTable
            caption={tr('Comparaison des options')}
            captionHidden
            phone="scroll"
            columns={[
              { key: 'label', header: tr('Critère'), primary: true, cell: (r: Row) => <span className="text-muted">{r.label}</span> },
              ...(['a', 'b'] as const).map((side, i) => ({
                key: side,
                header: lettered(i === 0 ? 'A' : 'B', options[i].name),
                align: 'end' as const,
                cell: (r: Row) => (
                  <span className={cn('font-data', r.best === side ? 'font-bold text-ink' : 'font-normal', r.bad && r.best !== side && 'text-rough')}>{r[side]}</span>
                ),
              })),
            ]}
            rows={rows}
            rowKey={(r) => r.key}
            empty={tr('Aucun critère.')}
          />
          <div className="grid gap-4 sm:grid-cols-2">
            <Effects f={options[0]} />
            <Effects f={options[1]} />
          </div>
          {/* Sur quoi reposent les chiffres de chaque option (0.5.2) */}
          <div className="grid gap-4 sm:grid-cols-2">
            {options.map((o) => (
              <div key={o.name} className="flex min-w-0 flex-col gap-1">
                <span className="text-[length:var(--sl-text-min)] tracking-wide text-muted uppercase">{o.name}</span>
                <CoverageNote coverage={o.coverage} />
              </div>
            ))}
          </div>
          <ExportOptions ids={picked.filter(Boolean)} />
        </>
      )}
    </Card>
  )
}
