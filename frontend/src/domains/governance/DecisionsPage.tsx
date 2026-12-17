import { useQuery } from '@tanstack/react-query'

import { api, type Replay, type ReplayRow } from '../../api'
import { Badge } from '../../components/ui/Badge'
import { Card } from '../../components/ui/Card'
import { DataTable } from '../../components/ui/DataTable'
import { QueryState } from '../../components/ui/QueryState'
import { ScreenHeader } from '../../components/ui/ScreenHeader'
import { cn } from '../../lib/cn'
import { dateTime, day, pct } from '../../lib/format'
import { hashParam, projectPath } from '../../lib/router'
import { tr, locale } from '../../lib/i18n'
import { CodeMark } from '../../components/ui/CodeMark'

const verdictLabel: Record<ReplayRow['verdict'], string> = {
  held: tr('tenu'),
  slipped: tr('glissé'),
  ahead: tr('en avance'),
  stopped: tr('arrêté'),
  suspended: tr('suspendu'),
  done: tr('terminé'),
  new: tr('nouveau'),
  hidden: '—',
  unknown: '—',
}
const verdictTone: Partial<Record<ReplayRow['verdict'], string>> = {
  held: 'text-calm',
  ahead: 'text-calm',
  slipped: 'font-semibold text-rough',
  stopped: 'text-muted',
  suspended: 'text-swell',
}

/**
 * Décision rejouable (ambition de design, étape 4) : la liste des arbitrages validés, et pour
 * l'un d'eux ce qui était connu ce jour-là face au calcul d'aujourd'hui. Rien n'est réécrit.
 */
export function DecisionsPage() {
  const list = useQuery({ queryKey: ['peak', 'decisions'], queryFn: api.peak.decisions, retry: false })
  const wanted = hashParam('id')
  const decisions = list.data ?? []
  const current = decisions.find((d) => d.id === wanted) ?? decisions.find((d) => d.replayable) ?? decisions[0]
  const replay = useQuery({
    queryKey: ['peak', 'replay', current?.id],
    queryFn: () => api.peak.replay(current!.id),
    enabled: Boolean(current),
  })
  if (!list.data)
    return (
      <QueryState query={list} fallback={tr('Les décisions ne se sont pas chargées.')}>
        {() => null}
      </QueryState>
    )

  return (
    <div className="flex flex-col gap-5">
      {/* « Arbitrage › Historique des arbitrages » dans la barre (0.7.2, option A), déduit de la route */}
      <ScreenHeader title={tr('Historique des arbitrages')} />
      <div className="grid gap-5 lg:grid-cols-[260px_minmax(0,1fr)]">
        <Card className="flex flex-col self-start">
          <span className="border-b border-line px-4 py-2.5 text-[length:var(--sl-text-min)] tracking-wide text-muted uppercase">{tr('Arbitrages validés')}</span>
          <ul className="m-0 flex list-none flex-col p-0">
            {decisions.map((d) => (
              <li key={d.id}>
                <a
                  href={`#/decisions?id=${d.id}`}
                  aria-current={d.id === current?.id ? 'page' : undefined}
                  className={cn('flex flex-col gap-0.5 border-b border-line px-4 py-2.5 text-ink no-underline last:border-b-0 hover:bg-sunken', d.id === current?.id && 'bg-sunken')}
                >
                  <span className="font-medium">{d.name ?? d.reason ?? tr('Arbitrage validé')}</span>
                  <span className="text-[length:var(--sl-text-small)] text-muted">
                    {dateTime(d.created_at)}
                    {d.author ? ` · ${d.author}` : ''}
                  </span>
                </a>
              </li>
            ))}
          </ul>
        </Card>
        <QueryState query={replay} shape="block" fallback={tr('La relecture ne s’est pas chargée.')}>
          {(r) => <ReplayView r={r} />}
        </QueryState>
      </div>
    </div>
  )
}

function Tile({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex flex-col rounded-ui-sm bg-sunken px-3 py-2">
      <span className="text-[length:var(--sl-text-min)] text-muted">{label}</span>
      <span className="font-data text-[length:var(--sl-card-title)] font-semibold leading-tight">{value}</span>
    </div>
  )
}

function ReplayView({ r }: { r: Replay }) {
  const d = r.decision
  return (
    <div className="flex min-w-0 flex-col gap-4">
      <header className="flex flex-col gap-1.5">
        <span className="text-[length:var(--sl-text-min)] tracking-wide text-accent uppercase">{tr('Décision du {dateTime}{v}', { dateTime: dateTime(d.created_at), v: d.author ? ` · ${d.author}` : '' })}</span>
        <h2 className="m-0 text-[length:var(--sl-page-title)] leading-tight font-display-style">{d.name ? `« ${d.name} »` : (d.reason ?? tr('Arbitrage validé'))}</h2>
        <p className="m-0 max-w-4xl text-[length:var(--sl-text)] leading-relaxed">{r.sentence}</p>
        {!r.then.complete && (
          <p className="m-0 text-[length:var(--sl-text-small)] text-swell">{tr('Décision antérieure à l’instantané complet : seules les dates d’alors sont connues, ni hypothèses ni options.')}</p>
        )}
      </header>
      <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_minmax(0,1.3fr)]">
        <div className="flex min-w-0 flex-col gap-4">
        <Card className="flex flex-col gap-3 p-4">
          <span className="text-[length:var(--sl-text-min)] tracking-wide text-muted uppercase">{tr('Ce qui était connu · {toLocaleDateString}', { toLocaleDateString: new Date(r.then.date).toLocaleDateString(locale(), { day: 'numeric', month: 'short', year: 'numeric' }) })}</span>
          <div className="grid grid-cols-3 gap-2">
            <Tile label={tr('Conflits')} value={String(r.then.conflicts)} />
            <Tile label={tr('Renfort')} value={r.then.boost_days ? tr('{n} jours', { n: r.then.boost_days }) : '—'} />
            <Tile label={tr('Couverture')} value={r.then.coverage ? pct(r.then.coverage.share) : '—'} />
          </div>
          {r.then.options.length > 0 && (
            <div className="flex flex-col gap-1.5">
              <span className="text-[length:var(--sl-text-min)] tracking-wide text-muted uppercase">{tr('Options comparées')}</span>
              {r.then.options.map((o) => (
                <div key={o.name} className={cn('rounded-ui-sm border p-2.5', o.chosen ? 'border-2 border-accent' : 'border-line')}>
                  <span className="font-semibold">
                    {o.chosen ? tr('Retenue') : tr('Écartée')} : {o.name}
                  </span>
                  {o.text && <span className="block text-[length:var(--sl-text-small)] text-muted">{o.text}</span>}
                </div>
              ))}
            </div>
          )}
          {r.then.hypotheses.length > 0 && (
            <div className="flex flex-col gap-1">
              <span className="text-[length:var(--sl-text-min)] tracking-wide text-muted uppercase">{tr('Hypothèses du calcul, alors')}</span>
              <ul className="m-0 flex flex-col gap-1 pl-4 text-[length:var(--sl-text-small)] text-muted">
                {r.then.hypotheses.map((h) => (
                  <li key={h.key}>{h.text}</li>
                ))}
              </ul>
            </div>
          )}
          {d.reason && (
            <div className="flex flex-col gap-1">
              <span className="text-[length:var(--sl-text-min)] tracking-wide text-muted uppercase">{tr('Justification')}</span>
              <p className="m-0 border-l-0 text-[length:var(--sl-text-small)] leading-relaxed">{d.reason}</p>
            </div>
          )}
        </Card>
        <Card className="flex flex-col gap-3 p-4">
          <span className="text-[length:var(--sl-text-min)] tracking-wide text-muted uppercase">{tr('Ce qui a changé depuis')}</span>
          {r.changes.length === 0 && <p className="m-0 text-muted">{tr('Rien de notable : hypothèses, projets et décisions inchangés.')}</p>}
          <ul className="m-0 flex list-none flex-col gap-2 p-0">
            {r.changes.map((c, i) => (
              <li key={i} className="flex flex-col gap-0.5 border-b border-line pb-2 last:border-b-0">
                <Badge className="self-start">{c.tag}</Badge>
                <span className="leading-relaxed">{c.text}</span>
              </li>
            ))}
          </ul>
          <p className="m-0 mt-auto rounded-ui-sm bg-accent-soft px-3 py-2 text-[length:var(--sl-text-small)]">{tr('Rien n’est réécrit : la décision reste telle qu’elle a été prise. On la relit, on mesure l’écart, et l’on décide à nouveau si besoin.')}</p>
        </Card>
        </div>
        <Card className="flex min-w-0 flex-col gap-2 p-4">
          <span className="text-[length:var(--sl-text-min)] tracking-wide text-muted uppercase">{tr('Aujourd’hui · {day}', { day: day(r.now.date) })}</span>
          <DataTable
            caption={tr('Projet par projet')}
            phone="cards" // prévu, aujourd'hui, écart : chacun garde son libellé au téléphone
            captionHidden
            density="compact"
            columns={[
              {
                key: 'name',
                header: tr('Projet'),
                primary: true,
                cell: (row: ReplayRow) => <span className={cn(row.verdict === 'hidden' && 'text-muted')}>{row.id ? <a href={projectPath(row.id)}><CodeMark code={row.code} />{row.name}</a> : row.name}</span>,
              },
              { key: 'then', header: tr('Prévu alors'), align: 'end', cell: (row) => <span className="font-data text-muted">{row.then_end ? day(row.then_end) : '—'}</span> },
              { key: 'now', header: tr('Aujourd’hui'), align: 'end', cell: (row) => <span className="font-data">{row.now_end ? day(row.now_end) : '—'}</span> },
              {
                key: 'gap',
                header: tr('Écart'),
                align: 'end',
                cell: (row) => (
                  <span className={cn(verdictTone[row.verdict])}>
                    {row.verdict === 'slipped' || row.verdict === 'ahead' ? `${row.gap_weeks && row.gap_weeks > 0 ? '+' : '−'}${Math.abs(row.gap_weeks ?? 0)} sem.` : verdictLabel[row.verdict]}
                  </span>
                ),
              },
            ]}
            rows={r.rows.filter((row) => row.verdict !== 'held')}
            rowKey={(row) => row.id ?? `h${r.rows.indexOf(row)}`}
            empty={tr('Aucun projet ne bouge.')}
          />
          {r.rows.some((row) => row.verdict === 'held') && (
            <details>
              <summary className="cursor-pointer text-muted">{tr('{length} projets tiennent la date prévue', { length: r.rows.filter((row) => row.verdict === 'held').length })}</summary>
              <ul className="m-0 mt-1 flex list-none flex-wrap gap-x-3 gap-y-1 p-0 text-[length:var(--sl-text-small)]">
                {r.rows
                  .filter((row) => row.verdict === 'held')
                  .map((row) => (
                    <li key={row.id ?? row.name}>
                      {row.id ? <a href={projectPath(row.id)}><CodeMark code={row.code} />{row.name}</a> : row.name} <span className="text-muted">{row.now_end ? day(row.now_end) : ''}</span>
                    </li>
                  ))}
              </ul>
            </details>
          )}
          <p className="m-0 mt-auto rounded-ui-sm bg-sunken px-3 py-2 text-[length:var(--sl-text-small)] text-muted">{tr('Les dates d’alors viennent de l’instantané ; les noms, de vos droits d’aujourd’hui : un projet devenu invisible pour vous reste « non visible », sans date.')}</p>
        </Card>
      </div>
    </div>
  )
}
