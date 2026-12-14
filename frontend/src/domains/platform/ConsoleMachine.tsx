import { useQuery } from '@tanstack/react-query'
import { useState, type KeyboardEvent } from 'react'

import { api, type MachineContainer, type MachineNetwork, type PlatformMachine } from '../../api'
import { usePhone } from '../../lib/breakpoint'
import { cn } from '../../lib/cn'
import {
  bytes,
  duration,
  HEALTH_LABEL,
  instanceLabel,
  INTERRUPTION_LABEL,
  layout,
  LEVEL_LABEL,
  overall,
  serviceLabel,
  sortInterruptions,
  sparkPath,
  STATE_LABEL,
  tiles,
  type Level,
} from '../../lib/machine'
import { Badge } from '../../components/ui/Badge'
import { Card, CardHeader } from '../../components/ui/Card'
import { tr, locale } from '../../lib/i18n'

const TONE: Record<Level, 'calm' | 'swell' | 'rough' | 'neutral'> = { ok: 'calm', warn: 'swell', bad: 'rough', off: 'neutral' }
const STROKE: Record<Level, string> = { ok: 'var(--sl-calm)', warn: 'var(--sl-swell)', bad: 'var(--sl-rough)', off: 'var(--sl-line-strong)' }
const TEXT: Record<Level, string> = { ok: 'text-calm', warn: 'text-swell', bad: 'text-rough', off: 'text-muted' }

const when = (iso: string) => new Date(iso).toLocaleString(locale(), { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })

type Selected = { kind: 'container'; instance: string; c: MachineContainer } | { kind: 'network'; n: MachineNetwork } | null

/**
 * Machine (lot RG, rc.18) : l'état du serveur relevé chaque minute (releve-machine.sh), son
 * architecture (frontal, instances, conteneurs, sorties) et ses interruptions récentes.
 */
export function ConsoleMachine() {
  const q = useQuery({ queryKey: ['platform', 'machine'], queryFn: api.platform.machine, refetchInterval: 60_000 })
  const m = q.data
  if (!m) return null
  const level = overall(m)
  return (
    <Card>
      <CardHeader
        title={tr('Machine')}
        subtitle={
          m.status === 'absent'
            ? undefined
            : tr('État du serveur relevé chaque minute : ressources, conteneurs de chaque instance, accès aux services extérieurs et interruptions.')
        }
        actions={
          m.status !== 'absent' && (
            <Badge tone={TONE[level]}>
              {LEVEL_LABEL[level]}
              {m.date && <span className="font-normal text-muted"> · {m.age_s != null && m.age_s < 120 ? tr('à l’instant') : tr('relevé il y a {duration}', { duration: duration(m.age_s ?? 0) })}</span>}
            </Badge>
          )
        }
      />
      {m.status === 'absent' ? (
        <p className="m-0 px-5 py-4 text-muted">
          {m.unreadable ? tr('Le relevé de la machine est illisible : il sera remplacé à la prochaine minute. S’il le reste, voir le journal du minuteur setline-releve-machine.') : tr('Relevé non installé sur ce serveur : relancer installer.sh pour activer le minuteur setline-releve-machine.')}
        </p>
      ) : (
        <MachineBody m={m} />
      )}
    </Card>
  )
}

function MachineBody({ m }: { m: PlatformMachine }) {
  const [selected, setSelected] = useState<Selected>(null)
  const list = sortInterruptions(m.interruptions)
  const [all, setAll] = useState(false)
  const shown = all ? list : list.slice(0, 8)
  return (
    <div className="flex flex-col gap-4 p-4">
      {m.status === 'late' && (
        <p className="m-0 rounded-ui-sm bg-swell/12 px-3 py-2 text-swell">
          <strong>{tr('Relevé en retard')}</strong>{' '}{tr(': le dernier date du {v}. Le minuteur ou la machine ne répond plus ; ce qui suit est le dernier état connu.', { v: m.date ? when(m.date) : '—' })}</p>
      )}
      {m.host && !m.host.docker_ok && <p className="m-0 rounded-ui-sm bg-rough/12 px-3 py-2 text-rough">{tr('Docker ne répond pas : l’état des conteneurs n’a pas pu être relevé.')}</p>}
      <div className="grid grid-cols-2 gap-2 lg:grid-cols-4">
        {tiles(m).map((t) => (
          <div key={t.key} className="flex min-w-0 flex-col rounded-ui-sm bg-sunken px-3 py-2">
            <span className="flex items-center gap-1.5 text-[length:var(--sl-text-min)] text-muted">
              <Dot level={t.level} />
              {t.label}
            </span>
            <span className={cn('font-data text-[length:var(--sl-card-title)] font-semibold leading-tight', t.level !== 'ok' && TEXT[t.level])}>{t.value}</span>
            <span className="text-[length:var(--sl-text-min)] text-muted">{t.hint}</span>
          </div>
        ))}
      </div>
      {m.history.length > 1 && <History history={m.history} />}
      <section className="flex flex-col gap-2">
        <h3 className="m-0 text-[length:var(--sl-text-small)] font-semibold">{tr('Architecture')}</h3>
        <Architecture m={m} selected={selected} onSelect={setSelected} />
        <Details selected={selected} />
      </section>
      <section className="flex flex-col gap-2">
        <h3 className="m-0 text-[length:var(--sl-text-small)] font-semibold">{tr('Interruptions récentes')}</h3>
        {list.length === 0 ? (
          <p className="m-0 text-muted">{tr('Aucune interruption relevée depuis 30 jours.')}</p>
        ) : (
          <ul className="m-0 flex list-none flex-col p-0">
            {shown.map((i, k) => (
              <li key={`${i.kind}-${i.subject}-${i.started_at}-${k}`} className="flex flex-wrap items-baseline gap-x-3 gap-y-0.5 border-t border-line py-2 first:border-t-0">
                <Dot level={i.ended_at ? (i.kind === 'restart' || i.kind === 'reboot' ? 'warn' : 'ok') : 'bad'} />
                <span className="font-medium">{INTERRUPTION_LABEL[i.kind]}</span>
                <span>{i.subject}</span>
                {i.detail && <span className="text-muted">{i.detail}</span>}
                <span className="ml-auto font-data text-[length:var(--sl-text-small)] text-muted">
                  {when(i.started_at)}
                  {i.ended_at ? (i.duration_s > 0 ? ` · ${duration(i.duration_s)}` : '') : <span className="font-semibold text-rough">{tr('· en cours depuis {duration}', { duration: duration(i.duration_s) })}</span>}
                </span>
              </li>
            ))}
          </ul>
        )}
        {list.length > 8 && (
          <button type="button" className="self-start text-accent underline-offset-2 hover:underline" onClick={() => setAll((v) => !v)}>
            {all ? tr('Moins') : tr('Toutes ({length})', { length: list.length })}
          </button>
        )}
      </section>
    </div>
  )
}

function Dot({ level }: { level: Level }) {
  return (
    <svg width="10" height="10" viewBox="0 0 10 10" aria-label={LEVEL_LABEL[level]} role="img" className="shrink-0">
      <circle cx="5" cy="5" r="4" fill={STROKE[level]} />
    </svg>
  )
}

/** Mémoire et disque sur 24 heures, un point toutes les 5 minutes. */
function History({ history }: { history: PlatformMachine['history'] }) {
  const W = 300
  const H = 48
  const first = history[0].t
  const last = history[history.length - 1]
  const series = [
    { key: 'mem', label: tr('Mémoire'), color: 'var(--sl-accent)', values: history.map((p) => p.mem), now: last.mem },
    { key: 'disk', label: tr('Disque'), color: 'var(--sl-swell)', values: history.map((p) => p.disk), now: last.disk },
  ]
  return (
    <div className="grid gap-2 sm:grid-cols-2">
      {series.map((s) => (
        <figure key={s.key} className="m-0 flex flex-col gap-1 rounded-ui-sm border border-line px-3 py-2">
          <figcaption className="flex justify-between text-[length:var(--sl-text-min)] text-muted">
            <span>{tr('{label}, depuis le {when}', { label: s.label, when: when(first) })}</span>
            <span className="font-data text-ink">{s.now.toLocaleString(locale(), { maximumFractionDigits: 1 })} %</span>
          </figcaption>
          <svg viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="none" className="h-12 w-full" role="img" aria-label={tr('{label} : de {min} à {max} %', { label: s.label, min: Math.min(...s.values), max: Math.max(...s.values) })}>
            <line x1="0" x2={W} y1={H / 2} y2={H / 2} stroke="var(--sl-line)" strokeDasharray="3 3" vectorEffect="non-scaling-stroke" />
            <path d={sparkPath(s.values, W, H)} fill="none" stroke={s.color} strokeWidth="1.5" vectorEffect="non-scaling-stroke" />
          </svg>
        </figure>
      ))}
    </div>
  )
}

function Architecture({ m, selected, onSelect }: { m: PlatformMachine; selected: Selected; onSelect: (s: Selected) => void }) {
  const phone = usePhone()
  const d = layout(m, phone ? 1 : 3)
  const isSel = (name: string) => selected?.kind === 'container' && selected.c.name === name
  const act = (s: Selected) => ({
    role: 'button',
    tabIndex: 0,
    onClick: () => onSelect(s),
    onMouseEnter: () => !phone && onSelect(s),
    onFocus: () => onSelect(s),
    onKeyDown: (e: KeyboardEvent) => {
      if (e.key === 'Enter' || e.key === ' ') {
        e.preventDefault()
        onSelect(s)
      }
    },
    className: 'cursor-pointer outline-none [&:focus-visible>rect]:stroke-[var(--sl-focus)]',
  })
  const label = (x: number, y: number, text: string, opts: { muted?: boolean; bold?: boolean; anchor?: 'start' | 'middle' } = {}) => (
    <text x={x} y={y} fontSize={12} fontWeight={opts.bold ? 600 : 400} fill={opts.muted ? 'var(--sl-muted)' : 'var(--sl-ink)'} textAnchor={opts.anchor ?? 'start'} dominantBaseline="middle">
      {text}
    </text>
  )
  const containerBox = (b: (typeof d.instances)[number]['containers'][number], instance: string) => (
    <g key={b.c.name} {...act({ kind: 'container', instance, c: b.c })} aria-label={`${serviceLabel(b.c.service)} : ${STATE_LABEL[b.c.state] ?? b.c.state}`}>
      <rect x={b.x} y={b.y} width={b.w} height={b.h} rx="3" fill="var(--sl-surface)" stroke={isSel(b.c.name) ? 'var(--sl-ink)' : 'var(--sl-line)'} strokeWidth={isSel(b.c.name) ? 1.5 : 1} />
      <circle cx={b.x + 10} cy={b.y + b.h / 2} r="4" fill={STROKE[b.level]} />
      {label(b.x + 20, b.y + b.h / 2, serviceLabel(b.c.service))}
      {b.c.mem_bytes != null && (
        <text x={b.x + b.w - 8} y={b.y + b.h / 2} fontSize="11" fill="var(--sl-muted)" textAnchor="end" dominantBaseline="middle">
          {bytes(b.c.mem_bytes)}
        </text>
      )}
      {b.c.restarts > 0 && b.c.mem_bytes == null && (
        <text x={b.x + b.w - 8} y={b.y + b.h / 2} fontSize="11" fill="var(--sl-swell)" textAnchor="end" dominantBaseline="middle">
          ↻ {b.c.restarts}
        </text>
      )}
    </g>
  )
  return (
    <div className="overflow-hidden rounded-ui-sm border border-line bg-sunken">
      <svg viewBox={`0 0 ${d.width} ${d.height}`} className="block h-auto w-full" role="group" aria-label={tr('Schéma de la machine : frontal, instances, conteneurs et sorties vers l’extérieur')} style={{ fontFamily: 'var(--sl-font-body)' }}>
        {d.links.map((l, i) => (
          <line key={i} x1={l.from[0]} y1={l.from[1]} x2={l.to[0]} y2={l.to[1]} stroke={STROKE[l.level]} strokeWidth="1.5" strokeDasharray={l.dashed ? '4 4' : undefined} opacity="0.7" />
        ))}
        <g>
          <rect x={d.internet.x} y={d.internet.y} width={d.internet.w} height={d.internet.h} rx="15" fill="var(--sl-surface)" stroke="var(--sl-line-strong)" />
          {label(d.internet.x + d.internet.w / 2, d.internet.y + d.internet.h / 2, tr('Internet · HTTPS'), { anchor: 'middle', muted: true })}
        </g>
        {d.frontal && (
          <g>
            <rect x={d.frontal.x} y={d.frontal.y} width={d.frontal.w} height={d.frontal.h} rx="4" fill="var(--sl-surface)" stroke={STROKE[d.frontal.level]} strokeWidth="2" />
            {label(d.frontal.x + 10, d.frontal.y + 14, tr('Frontal'), { bold: true })}
            <text x={d.frontal.x + 10} y={d.frontal.y + 29} fontSize="11" fill="var(--sl-muted)" dominantBaseline="middle">
              {d.frontal.instance ? tr('certificats, débit limité, aiguillage') : tr('non relevé')}
            </text>
            {d.frontal.containers.map((b) => containerBox(b, 'frontal'))}
          </g>
        )}
        {d.instances.map((b) => (
          <g key={b.instance.name}>
            <rect x={b.x} y={b.y} width={b.w} height={b.h} rx="4" fill="var(--sl-surface)" stroke={STROKE[b.level]} strokeWidth="2" />
            {label(b.x + 10, b.y + 14, instanceLabel(b.instance.name), { bold: true })}
            <text x={b.x + 10} y={b.y + 29} fontSize="11" fill="var(--sl-muted)" dominantBaseline="middle">
              {b.instance.domain ?? (b.instance.containers.length ? `${b.instance.containers.length} conteneurs` : tr('aucun conteneur'))}
            </text>
            {b.containers.map((c) => containerBox(c, b.instance.name))}
          </g>
        ))}
        {d.externals.map((e) => (
          <g key={e.n.id} {...act({ kind: 'network', n: e.n })} aria-label={`${e.n.label} : ${e.n.ok ? 'joignable' : 'injoignable'}`}>
            <rect
              x={e.x}
              y={e.y}
              width={e.w}
              height={e.h}
              rx="20"
              fill="var(--sl-surface)"
              stroke={selected?.kind === 'network' && selected.n.id === e.n.id ? 'var(--sl-ink)' : STROKE[e.level]}
              strokeWidth="1.5"
              strokeDasharray="5 3"
            />
            <circle cx={e.x + 16} cy={e.y + e.h / 2} r="4" fill={STROKE[e.level]} />
            <text x={e.x + 26} y={e.y + e.h / 2} fontSize="12" fill="var(--sl-ink)" dominantBaseline="middle">
              {shorten(e.n.label, Math.floor((e.w - 34) / 6.5))}
            </text>
          </g>
        ))}
      </svg>
    </div>
  )
}

function shorten(text: string, max: number): string {
  return text.length > max ? `${text.slice(0, Math.max(1, max - 1))}…` : text
}

function Details({ selected }: { selected: Selected }) {
  if (!selected) return <p className="m-0 text-[length:var(--sl-text-small)] text-muted">{tr('Touchez ou survolez une boîte pour ses informations.')}</p>
  const row = (k: string, v: string | null | undefined) =>
    v ? (
      <div className="flex min-w-0 gap-2">
        <dt className="shrink-0 text-muted">{k}</dt>
        <dd className="m-0 min-w-0 break-words">{v}</dd>
      </div>
    ) : null
  if (selected.kind === 'network') {
    const n = selected.n
    return (
      <dl className="m-0 grid gap-1 rounded-ui-sm border border-line px-3 py-2 sm:grid-cols-2">
        {row(tr('Sortie'), n.label)}
        {row(tr('État'), n.ok ? `joignable${n.ms != null ? tr(' en {ms} ms', { ms: n.ms }) : ''}` : tr('injoignable au dernier relevé'))}
        {row(tr('Utilisée par'), n.used_by.map(instanceLabel).join(', ') || '—')}
      </dl>
    )
  }
  const c = selected.c
  return (
    <dl className="m-0 grid gap-1 rounded-ui-sm border border-line px-3 py-2 sm:grid-cols-2">
      {row(tr('Conteneur'), `${instanceLabel(selected.instance)} · ${serviceLabel(c.service)}`)}
      {row(tr('État'), [STATE_LABEL[c.state] ?? c.state, c.health ? HEALTH_LABEL[c.health] ?? c.health : null].filter(Boolean).join(', '))}
      {row(tr('Image'), c.image)}
      {row(tr('Démarré'), c.started_at ? `le ${when(c.started_at)}` : null)}
      {row(tr('Redémarrages'), String(c.restarts))}
      {row(tr('Mémoire'), c.mem_bytes != null ? `${bytes(c.mem_bytes)}${c.mem_limit ? ` sur ${bytes(c.mem_limit)}` : ''}` : null)}
      {row(tr('Processeur'), c.cpu_percent != null ? `${c.cpu_percent.toLocaleString(locale(), { maximumFractionDigits: 1 })} %` : null)}
    </dl>
  )
}
