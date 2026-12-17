import { useQuery } from '@tanstack/react-query'

import { api } from '../../api'
import { linePath, stackedAreas } from '../../lib/agile'
import { day } from '../../lib/format'
import { forecastBasis } from '../../lib/projection'
import { Chart, FRAME, short } from '../agile/AgilePage'
import { Card } from '../../components/ui/Card'
import { locale, tr } from '../../lib/i18n'
import { CodedName, CodeMark } from '../../components/ui/CodeMark'

const flowColors = { todo: 'var(--sl-line-strong)', doing: 'var(--sl-swell)', done: 'var(--sl-calm)' }

function Stat({ label, value, hint }: { label: string; value: string; hint?: string }) {
  return (
    <div className="flex flex-col rounded-ui-sm bg-sunken px-3 py-2">
      <span className="text-[length:var(--sl-text-min)] text-muted">{label}</span>
      <span className="font-data text-[length:var(--sl-card-title)] font-semibold leading-tight">{value}</span>
      {hint && <span className="text-[length:var(--sl-text-min)] text-muted">{hint}</span>}
    </div>
  )
}

/** Analyse d'un Kanban (lot CG) : flux cumulé, débit, délais, âge des cartes, prévision. */
export function KanbanAnalysis({ projectId }: { projectId: string }) {
  const q = useQuery({ queryKey: ['flow', projectId], queryFn: () => api.analysis.flow(projectId) })
  if (!q.data) return <p className="text-muted">{q.isError ? (q.error as Error).message : tr('Calcul de l’analyse…')}</p>
  const f = q.data
  const cfd = f.cumulative_flow
  const max = Math.max(1, ...cfd.map((r) => r.todo + r.doing + r.done))
  const areas = stackedAreas(cfd, FRAME)
  const tmax = Math.max(1, ...f.throughput.map((w) => w.done))
  const bw = (FRAME.width - FRAME.pad.left - FRAME.pad.right) / f.throughput.length
  const days = (v: number | null) => (v === null ? '—' : `${v.toLocaleString(locale())} j`)
  const basis = forecastBasis(f.forecast)
  return (
    <div className="grid gap-4 lg:grid-cols-2 [&>*]:min-w-0">
      <Card className="flex flex-col gap-3 p-5 lg:col-span-2">
        <div className="grid gap-2 sm:grid-cols-4">
          <Stat label={tr('Délai de traversée')} value={days(f.flow_times.lead.average)} hint={tr('85 % en {days}', { days: days(f.flow_times.lead.p85) })} />
          <Stat label={tr('Temps de cycle')} value={days(f.flow_times.cycle.average)} hint={tr('85 % en {days}', { days: days(f.flow_times.cycle.p85) })} />
          <Stat label={tr('Cartes restantes')} value={String(f.forecast.remaining)} />
          <Stat
            label={tr('Tout fini, au rythme actuel')}
            value={f.forecast.p85 ? day(f.forecast.p85) : '—'}
            hint={f.forecast.status === 'done' ? tr('Aucune carte restante') : f.forecast.p50 ? tr('85 % de chances ; 50 % : {day}', { day: day(f.forecast.p50) }) : tr('Prévision suspendue')}
          />
        </div>
        {/* Ce qui fonde la date, à côté d'elle (audit du 30 octobre, A11) */}
        <div className="flex flex-col gap-1 text-[length:var(--sl-text-small)]">
          {basis.reserve && <p className="m-0 font-semibold text-swell">{basis.reserve}</p>}
          <p className="m-0 text-muted">{basis.basis}</p>
        </div>
      </Card>
      <Card className="flex flex-col gap-3 p-5">
        <h2 className="m-0 text-[length:var(--sl-panel-title)] font-display-style">{tr('Flux cumulé')}</h2>
        <Chart title={tr('Flux cumulé')} values={{ columns: [tr('Date'), tr('À faire'), tr('En cours'), tr('Terminé')], rows: cfd.map((r) => [short(r.date), r.todo, r.doing, r.done]), keys: cfd.map((r) => r.date) }} max={max} labels={cfd.map((r) => short(r.date))} legend={[[flowColors.todo, tr('À faire')], [flowColors.doing, tr('En cours')], [flowColors.done, tr('Terminé')]]}>
          <path d={areas.done} fill={flowColors.done} opacity="0.75" />
          <path d={areas.doing} fill={flowColors.doing} opacity="0.75" />
          <path d={areas.todo} fill={flowColors.todo} opacity="0.75" />
        </Chart>
        <p className="m-0 text-[length:var(--sl-text-small)] text-muted">{tr('Une bande « en cours » qui s’élargit signale un flux qui s’engorge.')}</p>
      </Card>
      <Card className="flex flex-col gap-3 p-5">
        <h2 className="m-0 text-[length:var(--sl-panel-title)] font-display-style">{tr('Débit par semaine')}</h2>
        <Chart title={tr('Débit par semaine')} values={{ columns: [tr('Semaine'), tr('Cartes terminées')], rows: f.throughput.map((w) => [short(w.week), w.done]), keys: f.throughput.map((w) => w.week) }} max={tmax} labels={f.throughput.map((w) => short(w.week))} legend={[['var(--sl-accent)', tr('Cartes terminées')]]}>
          {f.throughput.map((w, i) => {
            const h = ((FRAME.height - FRAME.pad.top - FRAME.pad.bottom) * w.done) / tmax
            return <rect key={w.week} x={FRAME.pad.left + i * bw + bw * 0.2} y={FRAME.height - FRAME.pad.bottom - h} width={bw * 0.6} height={h} rx="3" fill="var(--sl-accent)" />
          })}
        </Chart>
      </Card>
      <Card className="flex flex-col gap-2 p-5 lg:col-span-2">
        <h2 className="m-0 text-[length:var(--sl-panel-title)] font-display-style">{tr('Âge des cartes en cours')}</h2>
        {!f.aging.length && <p className="m-0 text-muted">{tr('Aucune carte en cours.')}</p>}
        {f.aging.map((a) => (
          <div key={a.id} className="flex items-center gap-3">
            <CodedName code={a.code} name={a.name} className="w-64" />
            <span className="h-2 flex-1 overflow-hidden rounded-full bg-sunken">
              <span className={a.days > (f.flow_times.cycle.p85 ?? 30) ? 'block h-full bg-rough' : 'block h-full bg-swell'} style={{ width: `${Math.min(100, (100 * a.days) / Math.max(30, f.aging[0].days))}%` }} />
            </span>
            <span className="w-14 text-right font-data">{a.days} j</span>
          </div>
        ))}
        <p className="m-0 text-[length:var(--sl-text-small)] text-muted">{tr('En rouge : plus âgée que 85 % des cartes finies. À débloquer en priorité.')}</p>
      </Card>
    </div>
  )
}

/** Analyse d'un projet en cycle en V (lot CG) : courbe en S, tendance des jalons, charge. */
export function VAnalysis({ projectId }: { projectId: string }) {
  const q = useQuery({ queryKey: ['v-metrics', projectId], queryFn: () => api.analysis.v(projectId) })
  if (!q.data) return <p className="text-muted">{q.isError ? (q.error as Error).message : tr('Calcul de l’analyse…')}</p>
  const v = q.data
  const c = v.s_curve
  const plot = FRAME.width - FRAME.pad.left - FRAME.pad.right
  const tall = FRAME.height - FRAME.pad.top - FRAME.pad.bottom
  // Tendance des jalons : abscisse = date du relevé, ordonnée = date prévue alors
  const all = v.milestones.flatMap((m) => m.points)
  const t0 = Math.min(...all.map((p) => Date.parse(p.at)))
  const t1 = Math.max(...all.map((p) => Date.parse(p.at)), t0 + 1)
  const p0 = Math.min(...all.map((p) => Date.parse(p.planned)))
  const p1 = Math.max(...all.map((p) => Date.parse(p.planned)), p0 + 1)
  const mx = (iso: string) => FRAME.pad.left + (plot * (Date.parse(iso) - t0)) / (t1 - t0)
  const my = (iso: string) => FRAME.height - FRAME.pad.bottom - (tall * (Date.parse(iso) - p0)) / (p1 - p0)
  const colors = ['var(--sl-accent)', 'var(--sl-swell)', 'var(--sl-calm)', 'var(--sl-rough)', 'var(--sl-muted)']
  const ch = v.charge
  return (
    <div className="grid gap-4 lg:grid-cols-2 [&>*]:min-w-0">
      <Card className="flex flex-col gap-3 p-5">
        <h2 className="m-0 text-[length:var(--sl-panel-title)] font-display-style">{tr('Courbe en S')}</h2>
        <Chart title={tr('Courbe en S')} values={{ columns: [tr('Date'), tr('Prévu par le planning'), tr('Réalisé')], rows: c.map((r) => [short(r.date), `${r.planned} %`, r.actual === null ? null : `${r.actual} %`]), keys: c.map((r) => r.date) }} max={100} labels={c.map((r) => short(r.date))} legend={[['var(--sl-line-strong)', tr('Prévu par le planning')], ['var(--sl-accent)', tr('Réalisé')]]}>
          <path d={linePath(c.map((r) => r.planned), FRAME, 100)} fill="none" stroke="var(--sl-line-strong)" strokeWidth="2" strokeDasharray="5 4" />
          <path d={linePath(c.map((r) => r.actual), FRAME, 100)} fill="none" stroke="var(--sl-accent)" strokeWidth="2.5" />
        </Chart>
        <p className="m-0 text-[length:var(--sl-text-small)] text-muted">{tr('Avancement en % pondéré par la durée des tâches. Un réalisé sous le prévu : le projet prend du retard.')}</p>
      </Card>
      <Card className="flex flex-col gap-3 p-5">
        <h2 className="m-0 text-[length:var(--sl-panel-title)] font-display-style">{tr('Tendance des jalons')}</h2>
        {v.milestones.length ? (
          <figure className="m-0 flex flex-col gap-2">
            <svg viewBox={`0 0 ${FRAME.width} ${FRAME.height}`} className="w-full" role="img" aria-label={tr('Date prévue de chaque jalon au fil des relevés')}>
              <line x1={FRAME.pad.left} x2={FRAME.width - FRAME.pad.right} y1={FRAME.height - FRAME.pad.bottom} y2={FRAME.height - FRAME.pad.bottom} stroke="var(--sl-line)" />
              {v.milestones.map((m, i) => (
                <g key={m.id}>
                  <polyline points={m.points.map((p) => `${mx(p.at)},${my(p.planned)}`).join(' ')} fill="none" stroke={colors[i % colors.length]} strokeWidth="2" />
                  {m.points.map((p) => (
                    <circle key={p.at} cx={mx(p.at)} cy={my(p.planned)} r="3" fill={colors[i % colors.length]} />
                  ))}
                </g>
              ))}
            </svg>
            <figcaption className="flex flex-wrap gap-4 text-[length:var(--sl-text-small)] text-muted">
              {v.milestones.map((m, i) => (
                <span key={m.id} className="flex items-center gap-1.5">
                  <span className="inline-block h-2.5 w-2.5 rounded-sm" style={{ background: colors[i % colors.length] }} />
                  {/* Premier et dernier relevé en texte (RGAA 1.6, 0.9.1) : le glissement se lit sans le tracé */}
                  <CodeMark code={m.code} />{m.name} · {m.points[0].planned !== m.points[m.points.length - 1].planned ? `${day(m.points[0].planned)} → ` : ''}{day(m.points[m.points.length - 1].planned)}
                </span>
              ))}
            </figcaption>
          </figure>
        ) : (
          <p className="m-0 text-muted">{tr('Pas encore de relevé des jalons.')}</p>
        )}
        <p className="m-0 text-[length:var(--sl-text-small)] text-muted">{tr('Une ligne qui monte : le jalon glisse à chaque relevé. Plate : il tient.')}</p>
      </Card>
      {ch && (
        <Card className="flex flex-col gap-3 p-5 lg:col-span-2">
          <h2 className="m-0 text-[length:var(--sl-panel-title)] font-display-style">{tr('Charge')}</h2>
          <div className="grid gap-2 sm:grid-cols-3">
            <Stat label={tr('Charge prévue')} value={`${ch.planned_days.toLocaleString(locale())} jours`} hint={tr('jours : jours de travail d’une personne')} />
            <Stat label={tr('Charge acquise')} value={`${ch.earned_days.toLocaleString(locale())} jours`} hint={tr('prévu × avancement')} />
            <Stat
              label={tr('Temps passés saisis')}
              value={`${ch.consumed_days.toLocaleString(locale())} jours`}
              hint={ch.consumed_days > ch.earned_days * 1.15 && ch.earned_days > 0 ? tr('Plus consommé qu’acquis : à surveiller') : undefined}
            />
          </div>
        </Card>
      )}
    </div>
  )
}
